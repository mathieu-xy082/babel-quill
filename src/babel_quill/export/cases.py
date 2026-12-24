"""Grammatical annotations over the original Russian wording."""

import re
from collections.abc import Sequence
from typing import Literal

from markupsafe import Markup, escape
from pydantic import Field

from babel_quill.language_profiles import RUSSIAN, profile_for
from babel_quill.models.document import Book, Identifier, Model, Text

RussianCase = Literal["gen", "acc", "dat", "ins", "prep"]
CASE_LABELS: dict[RussianCase, str] = {
    "gen": "Génitif",
    "acc": "Accusatif",
    "dat": "Datif",
    "ins": "Instrumental",
    "prep": "Prépositionnel",
}
WORD = re.compile(r"[^\W\d_]+(?:[-‐‑][^\W\d_]+)*")


class CaseWord(Model):
    index: int = Field(ge=0)
    word: Text
    case: RussianCase


class CaseAnnotations(Model):
    schema_version: Literal[1] = 1
    paragraphs: dict[Identifier, list[CaseWord]] = Field(min_length=1)

    def verify(self, book: Book) -> None:
        if profile_for(book.metadata.source_language) != RUSSIAN:
            raise ValueError("Les couleurs grammaticales sont disponibles pour le texte russe")
        originals = {p.paragraph_id: p.source_text for p in book.paragraphs()}
        for identifier, annotations in self.paragraphs.items():
            if identifier not in originals:
                raise ValueError(f"{identifier} : paragraphe d’annotation inconnu")
            words = WORD.findall(originals[identifier])
            indices = {annotation.index for annotation in annotations}
            if not annotations or len(indices) != len(annotations):
                raise ValueError(f"{identifier} : annotations de cas vides ou dupliquées")
            for annotation in annotations:
                if annotation.index >= len(words) or annotation.word != words[annotation.index]:
                    raise ValueError(
                        f"{identifier} : mot annoté différent du russe "
                        f"à l’indice {annotation.index}"
                    )


def annotate(pieces: Sequence[str], annotations: Sequence[CaseWord]) -> list[Markup]:
    """Project validated word ordinals onto the whole paragraph or its reading segments."""
    cases = {annotation.index: annotation.case for annotation in annotations}
    index = 0
    rendered = []
    for piece in pieces:
        start = 0
        fragments = []
        for match in WORD.finditer(piece):
            case = cases.get(index)
            if case:
                fragments.append(escape(piece[start : match.start()]))
                fragments.append(
                    Markup('<span class="case-word case-{}">{}</span>').format(case, match[0])
                )
                start = match.end()
            index += 1
        fragments.append(escape(piece[start:]))
        rendered.append(Markup("").join(fragments))
    return rendered
