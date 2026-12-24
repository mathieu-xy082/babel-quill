from collections import defaultdict

from babel_quill.models.document import Book, Issue, Model, Normalized, Paragraph
from babel_quill.translation.jobs import replace_paragraphs


class Report(Model):
    issues: list[Issue]
    paragraphs: int
    untranslated: int

    @property
    def valid(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)


def same_units(book: Book, normalized: Normalized) -> bool:
    return (
        book.metadata.pair == normalized.pair
        and book.source_id == normalized.source_id
        and book.epub_toc == normalized.epub_toc
        and [
            (p.source_text, p.paragraph_type, p.source_locations, p.epub) for p in book.paragraphs()
        ]
        == [(u.source_text, u.paragraph_type, u.source_locations, u.epub) for u in normalized.units]
    )


def check(book: Book, normalized: Normalized, *, preview: bool = False) -> tuple[Book, Report]:
    all_issues = list(normalized.issues)
    if not same_units(book, normalized):
        all_issues.append(
            Issue(
                code="coverage",
                severity="error",
                message="Le document segmenté ne correspond pas au texte normalisé",
            )
        )
    translations: dict[str, set[str]] = defaultdict(set)
    for paragraph in book.paragraphs():
        if (
            paragraph.translation_text
            and paragraph.current
            and not paragraph.current.provider_metadata.synthetic
        ):
            translation = " ".join(paragraph.translation_text.casefold().split())
            translations[translation].add(paragraph.source_hash)
    updates: dict[str, Paragraph] = {}
    missing = 0
    for paragraph in book.paragraphs():
        current = paragraph.current
        problems = list(current.issues) if current else []
        if not current and paragraph.translatable:
            missing += 1
            problems.append(
                Issue(
                    code="missing_translation",
                    severity="warning" if preview else "error",
                    message=f"{paragraph.paragraph_id} : traduction manquante",
                )
            )
        elif current and current.provider_metadata.synthetic:
            problems.append(
                Issue(
                    code="synthetic",
                    severity="warning" if preview else "error",
                    message=f"{paragraph.paragraph_id} : résultat de test synthétique",
                )
            )
        elif current and len(translations[" ".join((current.text or "").casefold().split())]) > 1:
            problems.append(
                Issue(
                    code="suspected_duplicate",
                    message=(
                        f"{paragraph.paragraph_id} : "
                        "traduction partagée par des sources différentes"
                    ),
                )
            )
        if paragraph.translation_status == "failed":
            problems.append(
                Issue(
                    code="failed_translation",
                    severity="warning" if preview else "error",
                    message=f"{paragraph.paragraph_id} : dernière tentative en échec",
                )
            )
        status = (
            "invalid"
            if any(p.severity == "error" for p in problems)
            else ("warning" if problems else "valid")
        )
        updates[paragraph.paragraph_id] = paragraph.model_copy(
            update={
                "validation_status": status,
                "validation_issues": problems,
            }
        )
        all_issues.extend(problems)
    return replace_paragraphs(book, updates), Report(
        issues=all_issues,
        paragraphs=len(updates),
        untranslated=missing,
    )
