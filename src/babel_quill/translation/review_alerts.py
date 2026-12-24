import re
from collections import Counter
from collections.abc import Iterable
from fractions import Fraction
from typing import Literal

from babel_quill.config import Rules
from babel_quill.models.document import LEGACY_PAIR, Book, Hash, Identifier, Model, digest
from babel_quill.translation.glossary import select_terms
from babel_quill.translation.review_numbers import Kind, quantities


class Alert(Model):
    kind: Literal["generation", "number", "glossary", "omission", "structure", "negation", "roles"]
    russian: str
    french: str
    detail: str


class PassageAlerts(Model):
    id: Identifier
    revision_hash: Hash | None
    translation_model: str | None
    alerts: list[Alert]


class AlertReport(Model):
    book_id: Identifier
    passages: list[PassageAlerts]


def scan_book(book: Book, rules: Rules, chapters: Iterable[str] = ()) -> AlertReport:
    scope = set(chapters)
    if scope - {chapter.chapter_id for chapter in book.chapters}:
        raise ValueError("Chapitre inconnu")
    specialized = book.metadata.pair == LEGACY_PAIR
    passages = []
    for paragraph in book.paragraphs():
        if not paragraph.translatable or (scope and paragraph.chapter_id not in scope):
            continue
        current = paragraph.current
        russian = paragraph.source_text
        passages.append(
            PassageAlerts(
                id=paragraph.paragraph_id,
                revision_hash=digest(current.model_dump_json()) if current else None,
                translation_model=current.provider_metadata.model if current else None,
                alerts=alerts_for(
                    russian,
                    paragraph.translation_text,
                    select_terms(russian, rules.glossary) if specialized else {},
                    verse=paragraph.paragraph_type == "verse",
                    language_specific=specialized,
                ),
            )
        )
    return AlertReport(book_id=book.metadata.book_id, passages=passages)


def has_term(text: str, term: str) -> bool:
    suffix = r"\d*(?!\w)" if term.isupper() else r"(?!\w)"
    return bool(re.search(rf"(?<!\w){re.escape(term)}{suffix}", text, re.IGNORECASE))


def describe_quantities(values: Counter[tuple[Kind, Fraction]]) -> str:
    parts = []
    for (kind, value), count in values.items():
        display = str(value)
        if kind == "date":
            year, month_day = divmod(int(value), 10000)
            month, day = divmod(month_day, 100)
            display = f"{day:02}/{month:02}" + (f"/{year:04}" if year else "")
        parts.append(f"{count} × {display} ({kind})")
    return ", ".join(parts)


def alerts_for(
    russian: str,
    french: str | None,
    terms: dict[str, str],
    *,
    verse: bool = False,
    language_specific: bool = True,
) -> list[Alert]:
    if not french or not french.strip():
        return [Alert(kind="generation", russian="", french="", detail="Traduction indisponible")]
    if not language_specific:
        return []
    alerts = []
    expected, actual = quantities(russian, french=False), quantities(french, french=True)
    if expected != actual:
        missing = describe_quantities(expected - actual)
        extra = describe_quantities(actual - expected)
        alerts.append(
            Alert(
                kind="number",
                russian=missing,
                french=extra,
                detail=(
                    f"Quantités divergentes. Russe : {missing or '—'}. Français : {extra or '—'}"
                ),
            )
        )
    for form, preferred in terms.items():
        if not has_term(french, preferred):
            alerts.append(
                Alert(
                    kind="glossary",
                    russian=form,
                    french=preferred,
                    detail=f"Terme attendu pour {form} : {preferred}",
                )
            )
    source_words = len(russian.split())
    target_words = len(french.split())
    if source_words >= 18 and target_words * 5 < source_words * 3:
        alerts.append(
            Alert(
                kind="omission",
                russian="",
                french="",
                detail=(
                    f"Sortie courte : {target_words} mots français pour {source_words} mots russes"
                ),
            )
        )
    if verse and len(french.splitlines()) != len(russian.splitlines()):
        alerts.append(
            Alert(
                kind="structure",
                russian=str(len(russian.splitlines())),
                french=str(len(french.splitlines())),
                detail="Nombre de vers différent",
            )
        )
    if (
        source_words <= 20
        and re.search(r"(?<!\w)(?:не|нет|нельзя|никогда|никто|ничто)(?!\w)", russian, re.I)
        and not re.search(
            r"(?<!\w)(?:pas|non|jamais|sans|impossible|aucun[e]?|ni|interdit[e]?|"
            r"au plus|au maximum)(?!\w)",
            french,
            re.I,
        )
    ):
        alerts.append(
            Alert(
                kind="negation",
                russian="",
                french="",
                detail="Vérifier la négation du passage russe",
            )
        )
    names = [
        (form, value) for form, value in terms.items() if form[:1].isupper() and value[:1].isupper()
    ]
    if source_words <= 25 and len(names) == 2 and names[0][1] != names[1][1]:
        (left_ru, left_fr), (right_ru, right_fr) = names
        source = russian.casefold()
        target = french.casefold()
        left, right = left_ru.casefold(), right_ru.casefold()
        first, second = left_fr.casefold(), right_fr.casefold()
        if all(
            text.count(word) == 1
            for text, word in ((source, left), (source, right), (target, first), (target, second))
        ):
            if (source.index(left) < source.index(right)) != (
                target.index(first) < target.index(second)
            ):
                alerts.append(
                    Alert(
                        kind="roles",
                        russian=f"{left_ru}, {right_ru}",
                        french=f"{left_fr}, {right_fr}",
                        detail="L’ordre des deux noms change. Vérifier leurs rôles dans l’action.",
                    )
                )
    return alerts


def repair_percent(russian: str, french: str) -> str:
    # Only replace an isolated printed percentage when it is the entire quantity discrepancy.
    percentages = re.compile(r"(?<!\w)([0-9]+(?:[,.][0-9]+)?)(?=[ \u00a0\u202f]*%)")
    source, target = list(percentages.finditer(russian)), list(percentages.finditer(french))
    if len(source) != 1 or len(target) != 1:
        return french
    expected, actual = quantities(russian, french=False), quantities(french, french=True)
    diff = expected - actual, actual - expected
    if any(
        sum(counter.values()) != 1 or any(kind != "percent" for kind, _ in counter)
        for counter in diff
    ):
        return french
    old, new = target[0], source[0].group().replace(".", ",")
    return french[: old.start()] + new + french[old.end() :]
