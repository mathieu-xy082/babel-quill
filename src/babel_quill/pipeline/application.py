"""Book workflows shared by the CLI and Python callers.

The caller holds the workspace lock during a workflow.
"""

import os
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter

from babel_quill.config import Rules, yaml_data
from babel_quill.export.cases import CaseAnnotations
from babel_quill.export.epub import export
from babel_quill.export.segments import ReadingAlignment
from babel_quill.models.document import LEGACY_PAIR, Bibliography, Book, Pass
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.budget import (
    BUDGET_FILE,
    USD,
    BookBudget,
    BudgetJournal,
    Rates,
    Volume,
    load_budget,
)
from babel_quill.translation.glossary_build import (
    GLOSSARY_FILE,
    GeneratedGlossary,
    build_glossary,
    with_generated_glossary,
)
from babel_quill.translation.jobs import plan
from babel_quill.translation.providers.hymt import HyMTProvider
from babel_quill.translation.providers.hymt_languages import hymt_languages
from babel_quill.translation.providers.llama_cpp import LlamaCppClient, LlamaSettings
from babel_quill.translation.providers.llama_hardware import detect_hardware
from babel_quill.translation.providers.llama_runtime import managed_client
from babel_quill.translation.providers.llama_selection import AutoSettings, select
from babel_quill.translation.providers.local import SyntheticProvider
from babel_quill.translation.providers.openai import Limits, OpenAIProvider, request_fingerprint
from babel_quill.translation.review import REVIEW_REPORT, ReviewReport, review_book
from babel_quill.translation.review_alerts import scan_book
from babel_quill.translation.review_config import ReviewSettings
from babel_quill.translation.review_model import review_client

type Progress = Callable[[str], None]
type LocalSettings = LlamaSettings | AutoSettings


def silent(_: str) -> None:
    pass


@dataclass(frozen=True)
class OpenAIOptions:
    limits: Limits
    model: str | None = None
    budget: str | None = None
    input_per_million: str | None = None
    output_per_million: str | None = None


def rates_for(
    previous: BookBudget | None,
    model: str,
    inbound: str | None,
    outbound: str | None,
) -> Rates | None:
    if inbound is not None or outbound is not None:
        if inbound is None or outbound is None:
            raise ValueError("Indiquer les deux tarifs en USD par million de tokens")
        return Rates.model_validate({"input_per_million": inbound, "output_per_million": outbound})
    return previous.rates if previous and previous.model == model else None


def translate_openai(
    work: Workspace,
    rules: Rules,
    options: OpenAIOptions,
    *,
    stage: Pass = "faithful",
    chapters: Sequence[str] = (),
    batch_size: int = 8,
    allow_network: bool = False,
    dry_run: bool = False,
    force: bool = False,
    progress: Progress = silent,
) -> None:
    limits = options.limits
    output_tokens = limits.output_tokens
    book = workflow.current_book(work)
    job = plan(
        book,
        rules,
        stage,
        limits.context_tokens - output_tokens,
        batch_size,
        force=force,
        chapters=set(chapters),
    )
    book_id = book.metadata.book_id
    previous = load_budget(work, book_id)
    default_model = (
        previous.model
        if previous
        else os.getenv("BABEL_QUILL_OPENAI_MODEL") or os.getenv("RUSLIT_OPENAI_MODEL")
    )
    selected_model = options.model or default_model or ""
    rates = rates_for(
        previous, selected_model, options.input_per_million, options.output_per_million
    )
    cap = (
        TypeAdapter(USD).validate_python(options.budget)
        if options.budget is not None
        else (previous.cap_usd if previous else None)
    )
    journal = None
    if cap is not None and rates is not None:
        journal = BudgetJournal(
            work,
            BookBudget(
                book_id=book_id,
                cap_usd=cap,
                model=selected_model,
                rates=rates,
                attempts=previous.attempts if previous else [],
            ),
        )
    pending = [
        batch
        for batch in job.batches
        if not journal
        or not journal.read_checkpoint(
            request_fingerprint(batch, selected_model, output_tokens),
        )
    ]
    volume = Volume(
        input_tokens=sum(batch.volume() for batch in pending),
        output_tokens=len(pending) * output_tokens,
    )
    progress(
        f"{len(pending)} requête(s) · estimation majorée "
        f"{volume.input_tokens} + {volume.output_tokens} tokens"
    )
    if cached := len(job.batches) - len(pending):
        progress(f"{cached} lot(s) reçus et disponibles pour la reprise locale")
    if rates is not None:
        progress(
            f"Estimation au tarif saisi : {rates.cost(volume):.6f} USD, hors nouvelles tentatives"
        )
    if cap is not None:
        spent = previous.accounted_usd if previous else 0
        progress(
            f"Budget de l’ouvrage : {spent:.6f} USD comptabilisés sur {cap:.6f} USD "
            f"· solde {cap - spent:.6f} USD"
        )
    if dry_run or not job.batches:
        return
    if not allow_network:
        raise ValueError("L’API nécessite une autorisation explicite (--allow-network)")
    if cap is None:
        raise ValueError("Indiquer --budget en USD pour la première exécution de cet ouvrage")
    if journal is None:
        raise ValueError("Indiquer les deux tarifs de ce modèle en USD par million de tokens")
    provider = OpenAIProvider(limits, journal, allow_network=allow_network)
    if journal.state != previous:
        journal.persist()
    try:
        workflow.translate(work, book, job, provider)
    finally:
        if work.path(BUDGET_FILE).exists():
            progress(
                f"Solde du budget : {journal.state.remaining_usd:.6f} USD "
                f"· {len(journal.state.attempts)} tentative(s) enregistrée(s)"
            )


def load_local_settings(path: Path) -> LocalSettings:
    data = yaml_data(path)
    if isinstance(data, dict) and data.get("mode") == "auto":
        return AutoSettings.model_validate(data)
    return LlamaSettings.model_validate(data)


def glossary_local(
    work: Workspace,
    rules: Rules,
    settings: ReviewSettings,
    limit: int,
    *,
    progress: Progress = silent,
) -> GeneratedGlossary:
    book = workflow.current_book(work)
    if book.metadata.pair != LEGACY_PAIR:
        raise ValueError("Le glossaire automatique est réservé au couple russe–français")
    with review_client(settings) as client:
        if client is None:
            raise ValueError("Indiquer un modèle local pour fabriquer le glossaire")
        generated = build_glossary(work, book, rules, client, limit)
    progress(f"{len(generated.entries)} terme(s) · {len(generated.unresolved)} incertain(s)")
    return generated


def translate_local(
    work: Workspace,
    rules: Rules,
    settings: LocalSettings,
    *,
    chapters: Sequence[str] = (),
    limit: int = 12_000,
    force: bool = False,
    dry_run: bool = False,
    progress: Progress = silent,
    on_saved: Callable[[Book], None] | None = None,
) -> None:
    if dry_run:
        if work.path(workflow.BOOK).exists():
            hymt_languages(work.read(workflow.BOOK, Book).metadata.pair)
        if isinstance(settings, AutoSettings):
            selection = select(settings, detect_hardware())
            for reason in selection.reasons:
                progress(reason)
            if not selection.candidates:
                raise ValueError(
                    "Aucun profil Hy‑MT3 utilisable avec les ressources et les poids locaux"
                )
            progress(f"Profil prévu · {selection.candidates[0].describe()}")
        else:
            progress(f"Profil configuré · {settings.model} · {settings.model_path}")
        return
    book = workflow.current_book(work)
    hymt_languages(book.metadata.pair)
    job = plan(
        book,
        with_generated_glossary(work, book, rules),
        "faithful",
        limit,
        1,
        force=force,
        chapters=set(chapters),
    )
    if on_saved is not None:
        on_saved(book)
    try:
        if job.batches:
            server = (
                managed_client(settings, progress)
                if isinstance(settings, AutoSettings)
                else nullcontext(LlamaCppClient(settings))
            )
            with server as client:
                workflow.translate(work, book, job, HyMTProvider(work, client), on_saved=on_saved)
    finally:
        current = workflow.current_book(work)
        report = scan_book(current, with_generated_glossary(work, current, rules), chapters)
        work.save("local-alerts.json", report)
    progress(f"{len(job.batches)} lot(s) de traduction locale traité(s)")


def review_local(
    work: Workspace,
    rules: Rules,
    settings: ReviewSettings,
    *,
    chapters: Sequence[str] = (),
    progress: Progress = silent,
) -> ReviewReport:
    before = workflow.current_book(work)
    book, report = review_book(work, before, rules, settings, chapters)
    work.save(REVIEW_REPORT, report)
    if book != before:
        work.save(workflow.BOOK, book)
    changed = sum(row.final != row.initial for row in report.passages)
    progress(f"{changed} passage(s) retouché(s) · {work.path(REVIEW_REPORT)}")
    return report


def export_book(
    work: Workspace,
    *,
    preview: bool = False,
    cover: Path | None = None,
    chapters: Sequence[str] = (),
    enrich: bool = False,
    check_preview: bool = False,
    modified: str = "2000-01-01T00:00:00Z",
    alignment: ReadingAlignment | None = None,
    cases: CaseAnnotations | None = None,
) -> Path:
    book, report = workflow.validate(work, preview=preview)
    return export(
        work,
        book,
        report,
        preview=preview,
        chapter_ids=set(chapters),
        enrich=enrich,
        cover=cover,
        modified=modified,
        alignment=alignment,
        cases=cases,
        check_preview=check_preview,
    )


def run_book(
    work: Workspace,
    rules: Rules,
    source: Path,
    metadata: Path | Bibliography,
    *,
    ocr: bool = False,
    preview: bool = False,
    synthetic: bool = False,
    chapters: Sequence[str] = (),
    check_preview: bool = False,
    remote: OpenAIOptions | None = None,
    allow_network: bool = False,
    local_config: Path | LocalSettings | None = None,
    local_review: Path | ReviewSettings | None = None,
    progress: Progress = silent,
    on_local_saved: Callable[[Book], None] | None = None,
) -> Path:
    if (remote and not allow_network) or (synthetic and allow_network):
        raise ValueError("L’API nécessite --allow-network sans mode synthétique")
    if synthetic and not preview:
        raise ValueError("--synthetic nécessite --preview")
    if local_config is not None and (synthetic or allow_network):
        raise ValueError("--local-config sélectionne à lui seul le fournisseur de traduction")
    if local_review is not None and local_config is None:
        raise ValueError("--local-review nécessite --local-config")
    bibliography = (
        Bibliography.model_validate(yaml_data(metadata)) if isinstance(metadata, Path) else metadata
    )
    if local_config is not None:
        hymt_languages(bibliography.pair)
    if local_review is not None and bibliography.pair != LEGACY_PAIR:
        raise ValueError("La relecture locale est réservée au couple russe–français")
    workflow.import_source(work, source, rules, ocr, bibliography)
    workflow.clean_source(work, rules)
    book = workflow.build_book(work, bibliography, rules)
    review = (
        ReviewSettings.model_validate(yaml_data(local_review))
        if isinstance(local_review, Path)
        else local_review
    )
    if (
        review
        and review.glossary_limit
        and (
            not work.path(GLOSSARY_FILE).exists()
            or work.read(GLOSSARY_FILE, GeneratedGlossary).source_id != book.source_id
        )
    ):
        glossary_local(work, rules, review, review.glossary_limit, progress=progress)
    if synthetic:
        job = plan(book, rules, "faithful", chapters=set(chapters), include_synthetic=True)
        workflow.translate(work, book, job, SyntheticProvider())
    if local_config is not None:
        settings = (
            load_local_settings(local_config) if isinstance(local_config, Path) else local_config
        )
        translate_local(
            work, rules, settings, chapters=chapters, progress=progress, on_saved=on_local_saved
        )
    if review is not None:
        review_local(work, rules, review, chapters=chapters, progress=progress)
    if allow_network:
        translate_openai(
            work,
            rules,
            remote if remote is not None else OpenAIOptions(Limits(requests=4)),
            allow_network=True,
            chapters=chapters,
            progress=progress,
        )
    return export_book(work, preview=preview, chapters=chapters, check_preview=check_preview)
