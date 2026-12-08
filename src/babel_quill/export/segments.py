"""Editorial alignment for short reading segments within a canonical paragraph."""

from typing import Literal

from pydantic import Field

from babel_quill.models.document import Book, Identifier, Model, Text


class ReadingPair(Model):
    ru: Text
    fr: Text


class ReadingAlignment(Model):
    schema_version: Literal[1] = 1
    paragraphs: dict[Identifier, list[ReadingPair]] = Field(min_length=1)

    def verify(self, book: Book) -> None:
        paragraphs = {paragraph.paragraph_id: paragraph for paragraph in book.paragraphs()}
        for identifier, pairs in self.paragraphs.items():
            paragraph = paragraphs.get(identifier)
            if paragraph is None:
                raise ValueError(f"{identifier} : paragraphe d’alignement inconnu")
            if paragraph.paragraph_type not in ("paragraph", "dialogue"):
                raise ValueError(f"{identifier} : seul le texte courant peut être segmenté")
            if len(pairs) < 2 or any(not pair.ru.strip() or not pair.fr.strip() for pair in pairs):
                raise ValueError(f"{identifier} : fournir au moins deux paires non vides")
            for language, parts, baseline in (
                ("ru", [pair.ru for pair in pairs], paragraph.source_text_ru),
                ("fr", [pair.fr for pair in pairs], paragraph.translation_fr or ""),
            ):
                if " ".join(" ".join(parts).split()) != " ".join(baseline.split()):
                    raise ValueError(
                        f"{identifier} : les segments {language} ne reconstituent pas le paragraphe"
                    )
