from collections import defaultdict
from collections.abc import Callable
from functools import partial
from pathlib import Path

from babel_quill.config import BlockAddress, Rules
from babel_quill.extraction.readers import extract, tesseract
from babel_quill.language_profiles import profile_for
from babel_quill.models.document import (
    LEGACY_PAIR,
    Bibliography,
    Book,
    Extracted,
    Issue,
    Location,
    Normalized,
    Paragraph,
    ProviderMetadata,
    Revision,
    digest,
    epub_targets,
)
from babel_quill.preprocessing.normalize import normalize
from babel_quill.segmentation.segment import segment
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import (
    Assembler,
    Batch,
    Job,
    Results,
    TranslationProvider,
    replace_paragraphs,
)
from babel_quill.translation.providers.openai import ProviderError
from babel_quill.validation.check import Report, check, same_units

EXTRACTED = "extracted.json"
NORMALIZED = "normalized.json"
BOOK = "book.json"


def import_source(
    work: Workspace, source: Path, rules: Rules, ocr: bool, metadata: Bibliography | None = None
) -> Extracted:
    previous = work.read(BOOK, Book) if work.path(BOOK).exists() else None
    extraction = (
        work.read(EXTRACTED, Extracted)
        if previous is None and work.path(EXTRACTED).exists()
        else None
    )
    pair = previous.metadata.pair if previous else (extraction.pair if extraction else LEGACY_PAIR)
    if source.suffix.lower() == ".epub":
        if ocr:
            raise ValueError("L’import EPUB utilise le texte XHTML : retirer --ocr")
        if not (metadata or previous or extraction):
            raise ValueError("Indiquer --metadata au premier import EPUB")
    if metadata:
        if previous and previous.metadata.book_id != metadata.book_id:
            raise ValueError("Utiliser un espace de travail distinct par ouvrage")
        if (previous or extraction) and metadata.pair != pair:
            raise ValueError(
                "Utiliser un espace de travail distinct pour un autre couple de langues"
            )
        pair = metadata.pair
    reader = partial(tesseract, profile=profile_for(pair.source_language)) if ocr else None
    result = extract(source, rules, ocr=reader, pair=pair)
    work.save(EXTRACTED, result)
    return result


def clean_source(work: Workspace, rules: Rules) -> Normalized:
    result = normalize(work.read(EXTRACTED, Extracted), rules)
    work.save(NORMALIZED, result)
    return result


def current_normalized(work: Workspace) -> Normalized:
    normalized = work.read(NORMALIZED, Normalized)
    extracted = work.read(EXTRACTED, Extracted)
    if normalized.pair != extracted.pair or normalized.extraction_hash != digest(
        extracted.model_dump_json()
    ):
        raise ValueError("Extraction modifiée : relancer normalize puis segment")
    return normalized


def current_book(work: Workspace) -> Book:
    book = work.read(BOOK, Book)
    normalized = current_normalized(work)
    if not same_units(book, normalized):
        raise ValueError("Le texte normalisé a changé : relancer segment")
    return book


def note_references(book: Book, rules: Rules) -> dict[str, list[str]]:
    if book.epub_toc is not None:
        if rules.note_links:
            raise ValueError("Les corrections par page ne s’appliquent pas à une source EPUB")
        targets = epub_targets(book.paragraphs())
        return {
            p.paragraph_id: list(
                dict.fromkeys(
                    targets[run.link].paragraph_id
                    for run in p.epub.runs
                    if run.noteref and run.link
                )
            )
            for p in book.paragraphs()
            if p.epub
        }
    addresses: dict[tuple[int, int], list[Paragraph]] = defaultdict(list)
    for paragraph in book.paragraphs():
        for key in {
            (loc.page, loc.order) for loc in paragraph.source_locations if isinstance(loc, Location)
        }:
            addresses[key].append(paragraph)

    def locate(location: BlockAddress) -> Paragraph:
        matches = addresses[location.page, location.order]
        if len(matches) != 1:
            raise ValueError(
                f"Adresse de note absente ou ambiguë : {location.page}/{location.order}"
            )
        return matches[0]

    references: dict[str, list[str]] = defaultdict(list)
    for relation in rules.note_links:
        ref, note = locate(relation.reference), locate(relation.note)
        references[ref.paragraph_id].append(note.paragraph_id)
    return references


def build_book(work: Workspace, metadata: Bibliography, rules: Rules) -> Book:
    previous = work.read(BOOK, Book) if work.path(BOOK).exists() else None
    if previous and previous.metadata.book_id != metadata.book_id:
        raise ValueError("Utiliser un espace de travail distinct par ouvrage")
    result = segment(current_normalized(work), metadata, previous)
    terms = [entry.russian for entry in rules.glossary]
    refs = note_references(result, rules)
    result = replace_paragraphs(
        result,
        {
            p.paragraph_id: p.model_copy(
                update={
                    "note_references": refs.get(p.paragraph_id, []),
                    "glossary_references": [
                        term for term in terms if term.casefold() in p.source_text.casefold()
                    ],
                }
            )
            for p in result.paragraphs()
        },
    )
    result = Book.model_validate(result.model_dump())
    if previous:
        new = {p.paragraph_id: p.translation_revision for p in result.paragraphs()}
        if any(
            p.translation_revision and new.get(p.paragraph_id) != p.translation_revision
            for p in previous.paragraphs()
        ):
            work.save(f"book-archive-{digest(previous.model_dump_json())}.json", previous)
    work.save(BOOK, result)
    return result


def validate(work: Workspace, *, preview: bool = False) -> tuple[Book, Report]:
    book, report = check(work.read(BOOK, Book), current_normalized(work), preview=preview)
    work.save(BOOK, book)
    work.save("validation.json", report)
    return book, report


def persist_failure(work: Workspace, book: Book, batch: Batch, error: ProviderError) -> None:
    failed = {item.paragraph_id for item in batch.items}
    revision = Revision(
        stage=batch.stage,
        status="failed",
        issues=[
            Issue(code="provider_failure", message=str(error), severity="error"),
        ],
        provider_metadata=ProviderMetadata(
            provider="openai",
            model="",
            prompt_version=batch.prompt_version,
            input_hash=batch.fingerprint(),
            ai_assisted=True,
        ),
    )
    work.save(
        BOOK,
        replace_paragraphs(
            book,
            {
                p.paragraph_id: p.model_copy(
                    update={
                        "translation_revision": [*p.translation_revision, revision],
                        "validation_status": "pending",
                        "validation_issues": [],
                    }
                )
                for p in book.paragraphs()
                if p.paragraph_id in failed
            },
        ),
    )


def translate(
    work: Workspace,
    book: Book,
    job: Job,
    provider: TranslationProvider,
    *,
    on_saved: Callable[[Book], None] | None = None,
) -> Book:
    if job.book_id != book.metadata.book_id or job.pair != book.metadata.pair:
        raise ValueError("Tâche destinée à un autre ouvrage ou couple de langues")
    assembler = Assembler()
    for batch in job.batches:
        try:
            results, meta = provider.translate(batch)
        except ProviderError as exc:
            persist_failure(work, book, batch, exc)
            raise
        book = assembler.apply(book, batch, results, meta)
        work.save(BOOK, book)
        if on_saved is not None:
            on_saved(book)
    if assembler.parts:
        raise ValueError("Sous-segments incomplets")
    return book


def import_results(
    work: Workspace,
    book: Book,
    job: Job,
    results: Results,
    *,
    label: str,
    assisted: bool,
) -> Book:
    from babel_quill.translation.jobs import match

    if job.book_id != book.metadata.book_id or job.pair != book.metadata.pair:
        raise ValueError("Tâche destinée à un autre ouvrage ou couple de langues")
    if len({batch.stage for batch in job.batches}) > 1:
        raise ValueError("Une tâche doit contenir une seule passe")
    all_results = match([item for batch in job.batches for item in batch.items], results)
    assembler = Assembler()
    for batch in job.batches:
        local = Results(results=[all_results[item.id] for item in batch.items])
        book = assembler.apply(
            book,
            batch,
            local,
            ProviderMetadata(
                provider="imported",
                model=label,
                ai_assisted=assisted,
                prompt_version=batch.prompt_version,
                input_hash=batch.fingerprint(),
            ),
        )
    if assembler.parts:
        raise ValueError("Sous-segments incomplets")
    work.save(BOOK, book)
    return book


def approve(work: Workspace, paragraph_id: str, text_path: Path) -> None:
    book = current_book(work)
    text = text_path.read_text(encoding="utf-8").strip()
    paragraph = next((p for p in book.paragraphs() if p.paragraph_id == paragraph_id), None)
    if paragraph is None:
        raise ValueError("Paragraphe inconnu")
    if not paragraph.translatable:
        raise ValueError("Ce bloc EPUB ne contient pas de texte à traduire")
    revision = Revision(
        stage="manual",
        status="approved",
        text=text,
        provider_metadata=ProviderMetadata(
            provider="human",
            model="manual",
            prompt_version="manual",
            input_hash=digest(paragraph.source_hash + ":" + text),
        ),
    )
    work.save(
        BOOK,
        replace_paragraphs(
            book,
            {
                paragraph_id: paragraph.model_copy(
                    update={
                        "translation_revision": [*paragraph.translation_revision, revision],
                        "validation_status": "pending",
                        "validation_issues": [],
                    }
                ),
            },
        ),
    )
