"""Editorial alignment for short reading segments within a canonical paragraph."""

from typing import Any, Literal

from pydantic import AliasChoices, Field, SerializerFunctionWrapHandler, model_serializer

from babel_quill.models.document import Book, Identifier, LanguageSnapshot, Model, Text


class ReadingPair(Model):
    source_text: Text = Field(validation_alias=AliasChoices("source_text", "ru"))
    translation_text: Text = Field(validation_alias=AliasChoices("translation_text", "fr"))


class ReadingAlignment(LanguageSnapshot):
    schema_version: Literal[1, 2] = 1
    paragraphs: dict[Identifier, list[ReadingPair]] = Field(min_length=1)

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = super().serialize(handler)
        if self.schema_version == 1:
            for segments in data["paragraphs"].values():
                for segment in segments:
                    segment["ru"] = segment.pop("source_text")
                    segment["fr"] = segment.pop("translation_text")
        return data

    def verify(self, book: Book) -> None:
        if self.pair != book.metadata.pair:
            raise ValueError("Alignement destiné à un autre couple de langues")
        paragraphs = {paragraph.paragraph_id: paragraph for paragraph in book.paragraphs()}
        for identifier, pairs in self.paragraphs.items():
            paragraph = paragraphs.get(identifier)
            if paragraph is None:
                raise ValueError(f"{identifier} : paragraphe d’alignement inconnu")
            if paragraph.paragraph_type not in ("paragraph", "dialogue"):
                raise ValueError(f"{identifier} : seul le texte courant peut être segmenté")
            if len(pairs) < 2 or any(
                not pair.source_text.strip() or not pair.translation_text.strip() for pair in pairs
            ):
                raise ValueError(f"{identifier} : fournir au moins deux paires non vides")
            for language, parts, baseline in (
                (
                    self.pair.source_language,
                    [pair.source_text for pair in pairs],
                    paragraph.source_text,
                ),
                (
                    self.pair.target_language,
                    [pair.translation_text for pair in pairs],
                    paragraph.translation_text or "",
                ),
            ):
                rebuilt = {" ".join(" ".join(parts).split())}
                if language.split("-", 1)[0] == "ja":
                    rebuilt.add(" ".join("".join(parts).split()))
                if " ".join(baseline.split()) not in rebuilt:
                    raise ValueError(
                        f"{identifier} : les segments {language} ne reconstituent pas le paragraphe"
                    )
