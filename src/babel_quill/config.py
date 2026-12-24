from pathlib import Path
from typing import Literal

import yaml
from pydantic import (
    AliasChoices,
    Field,
    PositiveInt,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from babel_quill.models.document import Kind, Model, Text


class GlossaryEntry(Model):
    russian: Text = Field(min_length=1, validation_alias=AliasChoices("russian", "source_term"))
    preferred: Text = Field(min_length=1)
    forms: list[Text] = Field(default_factory=list)
    variants: list[Text] = Field(default_factory=list)
    category: Text = ""

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        data: dict[str, object] = handler(self)
        if not self.forms:
            data.pop("forms", None)
        return data


class BlockAddress(Model):
    page: int = Field(ge=1)
    order: int = Field(ge=1)


class Boundary(Model):
    page: int = Field(ge=1)
    order: int = Field(ge=1)
    kind: Kind = "paragraph"
    split_lines: bool = False
    split_before: list[PositiveInt] = Field(default_factory=list)
    merge_previous: bool = False
    continue_from: BlockAddress | None = None
    keep_together: bool = False

    @model_validator(mode="after")
    def check_options(self) -> "Boundary":
        if (
            sum(
                (
                    self.split_lines,
                    bool(self.split_before),
                    self.merge_previous,
                    self.continue_from is not None,
                )
            )
            > 1
        ):
            raise ValueError("Choisir une seule opération de correction de frontière")
        if self.keep_together and (self.split_lines or self.split_before):
            raise ValueError("Un bloc conservé entier ne peut pas être explicitement découpé")
        if self.continue_from and (self.continue_from.page, self.continue_from.order) >= (
            self.page,
            self.order,
        ):
            raise ValueError("La continuation doit désigner un bloc précédent")
        if self.split_before != sorted(set(self.split_before)) or 1 in self.split_before:
            raise ValueError(
                "Les lignes de coupe doivent être croissantes et commencer à 2 ou plus"
            )
        return self


class NoteLink(Model):
    reference: BlockAddress
    note: BlockAddress


class Rules(Model):
    min_letters: int = Field(default=12, ge=1)
    layout: Literal["auto", "single", "double"] = "auto"
    chapter_pattern: str = r"(?i)^(глава\s+.+|пролог|эпилог)$"
    section_pattern: str = r"(?i)^часть\s+.+$"
    separator_pattern: str = r"^(?:\*\s*){3,}$"
    block_order: dict[PositiveInt, list[PositiveInt]] = Field(default_factory=dict)
    boundaries: list[Boundary] = Field(default_factory=list)
    note_links: list[NoteLink] = Field(default_factory=list)
    dehyphenations: dict[Text, Text] = Field(default_factory=dict)
    glossary: list[GlossaryEntry] = Field(default_factory=list)
    summary: Text = ""
    characters: list[Text] = Field(default_factory=list)
    places: list[Text] = Field(default_factory=list)
    style: Text = ""


def yaml_data(path: Path) -> object:
    return yaml.safe_load(path.read_text(encoding="utf-8"))
