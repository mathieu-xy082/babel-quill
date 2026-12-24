from collections import Counter

from babel_quill.models.document import (
    Bibliography,
    Book,
    Chapter,
    Normalized,
    Paragraph,
    Section,
    digest,
)


def segment(normalized: Normalized, metadata: Bibliography, previous: Book | None = None) -> Book:
    if normalized.pair != metadata.pair or (
        previous
        and previous.metadata.book_id == metadata.book_id
        and previous.metadata.pair != metadata.pair
    ):
        raise ValueError("Le couple de langues diffère de l’espace de travail")
    counts: Counter[tuple[str, str]] = Counter()
    old = (
        {p.paragraph_id: p for p in previous.paragraphs()}
        if previous and previous.metadata.book_id == metadata.book_id
        else {}
    )

    def identity(prefix: str, value: str) -> str:
        key = digest(metadata.book_id + "\0" + value)
        counts[prefix, key] += 1
        return f"{prefix}-{key[:24]}-{counts[prefix, key]}"

    repetitions = Counter((u.paragraph_type, u.source_text) for u in normalized.units)
    old_repetitions = Counter((p.paragraph_type, p.source_text) for p in old.values())
    chapters: list[Chapter] = []
    sections: list[Section] = []
    paragraphs: list[Paragraph] = []
    chapter_id = identity("ch", "")
    section_id = identity("sec", chapter_id)
    resource = None

    for index, unit in enumerate(normalized.units):
        location = unit.epub_location
        new_resource = location is not None and location.resource != resource
        if new_resource or (location is None and unit.paragraph_type == "chapter"):
            if paragraphs:
                sections.append(Section(section_id=section_id, paragraphs=paragraphs))
                paragraphs = []
            if sections:
                chapters.append(Chapter(chapter_id=chapter_id, sections=sections))
                sections = []
            chapter_id = identity("ch", location.resource if location else unit.source_text)
            section_id = identity("sec", chapter_id)
        if location:
            resource = location.resource
        if unit.paragraph_type == "section" and not new_resource:
            if paragraphs:
                sections.append(Section(section_id=section_id, paragraphs=paragraphs))
                paragraphs = []
            section_id = identity("sec", chapter_id + "\0" + unit.source_text)

        paragraph_id = identity("p", unit.paragraph_type + "\0" + unit.source_text)
        saved = old.get(paragraph_id)
        # Repeated identical paragraphs have no reliable update mapping across changed sources.
        key = unit.paragraph_type, unit.source_text
        if (
            previous
            and previous.source_id != normalized.source_id
            and (repetitions[key] > 1 or old_repetitions[key] > 1)
        ):
            saved = None
        paragraphs.append(
            Paragraph(
                **unit.model_dump(),
                book_id=metadata.book_id,
                chapter_id=chapter_id,
                section_id=section_id,
                paragraph_id=paragraph_id,
                sequence_index=index,
                source_hash=digest(unit.source_text),
                translation_revision=saved.translation_revision if saved else [],
                glossary_references=saved.glossary_references if saved else [],
                annotations=saved.annotations if saved else [],
            )
        )

    sections.append(Section(section_id=section_id, paragraphs=paragraphs))
    chapters.append(Chapter(chapter_id=chapter_id, sections=sections))
    return Book(
        schema_version=normalized.schema_version,
        metadata=metadata,
        source_id=normalized.source_id,
        chapters=chapters,
        issues=normalized.issues,
        epub_toc=normalized.epub_toc,
    )
