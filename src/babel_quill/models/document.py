"""Version 1 of the on-disk interchange format."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from babel_quill.models.language import LanguageTag


def nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def clean_text(value: str) -> str:
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValueError("Caractère interdit en XML")
    return nfc(value)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


Text = Annotated[str, AfterValidator(clean_text)]
NonEmpty = Annotated[Text, Field(min_length=1), AfterValidator(lambda value: value.strip())]
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")]
Hash = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Status = Literal["pending", "translated", "revised", "verified", "approved", "failed"]
Kind = Literal["paragraph", "dialogue", "chapter", "section", "separator", "verse", "note", "quote"]
Pass = Literal["faithful", "literary", "verify", "harmonize"]
PASSES: tuple[Pass, ...] = ("faithful", "literary", "verify", "harmonize")


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", validate_default=True, frozen=True, allow_inf_nan=False
    )


class LanguagePair(Model):
    source_language: LanguageTag
    target_language: LanguageTag


LEGACY_PAIR = LanguagePair(source_language="ru", target_language="fr")


class LanguageSnapshot(Model):
    schema_version: Literal[1, 2] = 1
    languages: LanguagePair | None = None

    @property
    def pair(self) -> LanguagePair:
        return self.languages or LEGACY_PAIR

    @model_validator(mode="after")
    def require_languages(self) -> LanguageSnapshot:
        if (self.languages is None) != (self.schema_version == 1):
            raise ValueError("Le schéma v2 exige un couple de langues explicite")
        return self

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.schema_version == 1:
            data.pop("languages")
        return data


class Issue(Model):
    code: Identifier
    message: Text
    severity: Literal["warning", "error"] = "warning"


class Location(Model):
    source_id: Hash
    page: int = Field(ge=1)
    order: int = Field(ge=1)
    bbox: tuple[float, float, float, float] | None = None
    method: Literal["pdf", "txt", "ocr"]
    confidence: float | None = Field(default=None, ge=0, le=100)


class Block(Model):
    location: Location
    text: Text


class Page(Model):
    number: int = Field(ge=1)
    needs_ocr: bool
    height: float | None = Field(default=None, gt=0)
    blocks: list[Block]
    issues: list[Issue] = Field(default_factory=list)


class Extracted(LanguageSnapshot):
    source_id: Hash
    source_filename: Text
    pages: list[Page] = Field(min_length=1)

    @model_validator(mode="after")
    def check_locations(self) -> Extracted:
        for i, page in enumerate(self.pages, 1):
            if page.number != i:
                raise ValueError("Numérotation des pages invalide")
            orders = [block.location.order for block in page.blocks]
            if orders != sorted(set(orders)):
                raise ValueError("Ordre des blocs invalide")
            if any(
                block.location.source_id != self.source_id or block.location.page != i
                for block in page.blocks
            ):
                raise ValueError("Provenance étrangère à la page")
        return self


class Audit(Model):
    action: Identifier
    source_locations: list[Location]
    before: Text
    after: Text | None = None


class Unit(Model):
    paragraph_type: Kind = "paragraph"
    source_locations: list[Location] = Field(min_length=1)
    source_text: NonEmpty = Field(validation_alias=AliasChoices("source_text", "source_text_ru"))

    @model_validator(mode="after")
    def check_text(self) -> Unit:
        if not self.source_text:
            raise ValueError("Unité vide")
        return self


class Normalized(LanguageSnapshot):
    source_id: Hash
    extraction_hash: Hash
    units: list[Unit] = Field(min_length=1)
    audit: list[Audit]
    issues: list[Issue]

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = super().serialize(handler)
        if self.schema_version == 1:
            for unit in data["units"]:
                unit["source_text_ru"] = unit.pop("source_text")
        return data


class Bibliography(Model):
    book_id: Identifier
    source_title: NonEmpty = Field(validation_alias=AliasChoices("source_title", "title_ru"))
    target_title: NonEmpty = Field(validation_alias=AliasChoices("target_title", "title_fr"))
    author: NonEmpty
    source_language: LanguageTag = "ru"
    target_language: LanguageTag = "fr"
    source_edition: Text | None = None
    publication_year: int | None = Field(default=None, gt=0)
    translation_credit: Text | None = None

    @model_validator(mode="before")
    @classmethod
    def explicit_languages(cls, value: Any) -> Any:
        if isinstance(value, dict):
            if {"source_title", "target_title"} & value.keys():
                if not {"source_language", "target_language"} <= value.keys():
                    raise ValueError("Indiquer les langues source et cible dans les métadonnées")
            elif any(
                value.get(key, tag) != tag
                for key, tag in (("source_language", "ru"), ("target_language", "fr"))
            ):
                raise ValueError("Utiliser source_title et target_title pour un autre couple")
        return value

    @property
    def pair(self) -> LanguagePair:
        return LanguagePair(
            source_language=self.source_language, target_language=self.target_language
        )

    @model_validator(mode="after")
    def required_text(self) -> Bibliography:
        if not all((self.source_title, self.target_title, self.author)):
            raise ValueError("Titres et auteur obligatoires")
        return self


class ProviderMetadata(Model):
    provider: Identifier
    model: Text
    ai_assisted: bool = False
    synthetic: bool = False
    prompt_version: Text
    input_hash: Hash
    configuration: dict[str, int | float | str] = Field(default_factory=dict)
    request_id: Text | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class Revision(Model):
    stage: Pass | Literal["manual"]
    status: Status
    text: Text | None = None
    provider_metadata: ProviderMetadata
    issues: list[Issue] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_status(self) -> Revision:
        if self.status == "failed":
            if self.text is not None or not self.issues:
                raise ValueError("Un échec doit avoir un diagnostic et aucun texte")
        elif not self.text or not self.text.strip():
            raise ValueError("Une révision réussie doit contenir du texte")
        if self.status == "pending" or (self.status == "approved" and self.stage != "manual"):
            raise ValueError("État incompatible avec une révision")
        return self


class Annotation(Model):
    kind: Literal["glossary", "stress", "grammar"]
    text: NonEmpty


class Paragraph(Unit):
    book_id: Identifier
    chapter_id: Identifier
    section_id: Identifier
    paragraph_id: Identifier
    sequence_index: int = Field(ge=0)
    source_hash: Hash
    translation_revision: list[Revision] = Field(default_factory=list)
    glossary_references: list[Text] = Field(default_factory=list)
    validation_status: Literal["pending", "valid", "warning", "invalid"] = "pending"
    validation_issues: list[Issue] = Field(default_factory=list)
    annotations: list[Annotation] = Field(default_factory=list)
    note_references: list[Identifier] = Field(default_factory=list)

    @property
    def current(self) -> Revision | None:
        return next(
            (revision for revision in reversed(self.translation_revision) if revision.text), None
        )

    @property
    def translation_text(self) -> str | None:
        return self.current.text if self.current else None

    @property
    def translation_status(self) -> Status:
        return self.translation_revision[-1].status if self.translation_revision else "pending"

    @model_validator(mode="after")
    def check_history(self) -> Paragraph:
        if self.source_hash != digest(self.source_text):
            raise ValueError("Empreinte du paragraphe incohérente")
        approved = False
        for revision in self.translation_revision:
            if approved and revision.status != "approved":
                raise ValueError("Écrasement d’une approbation par une révision automatique")
            approved = revision.status == "approved"
        return self


class Section(Model):
    section_id: Identifier
    paragraphs: list[Paragraph] = Field(min_length=1)


class Chapter(Model):
    chapter_id: Identifier
    sections: list[Section] = Field(min_length=1)

    @property
    def heading(self) -> Paragraph | None:
        first = self.sections[0].paragraphs[0]
        return first if first.paragraph_type == "chapter" else None


class Book(Model):
    schema_version: Literal[1, 2] = 1
    metadata: Bibliography
    source_id: Hash
    chapters: list[Chapter] = Field(min_length=1)
    issues: list[Issue] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.schema_version == 1:
            metadata = data["metadata"]
            metadata["title_ru"] = metadata.pop("source_title")
            metadata["title_fr"] = metadata.pop("target_title")
            metadata.pop("target_language")
            for chapter in data["chapters"]:
                for section in chapter["sections"]:
                    for paragraph in section["paragraphs"]:
                        paragraph["source_text_ru"] = paragraph.pop("source_text")
        return data

    def paragraphs(self) -> Iterator[Paragraph]:
        for chapter in self.chapters:
            for section in chapter.sections:
                yield from section.paragraphs

    @model_validator(mode="after")
    def check_structure(self) -> Book:
        if self.schema_version == 1 and self.metadata.pair != LEGACY_PAIR:
            raise ValueError("Le schéma v1 est réservé au couple russe–français")
        identifiers: set[str] = set()

        def unique(identifier: str) -> None:
            if identifier in identifiers:
                raise ValueError(f"Identifiant dupliqué : {identifier}")
            identifiers.add(identifier)

        for chapter in self.chapters:
            unique(chapter.chapter_id)
            for section in chapter.sections:
                unique(section.section_id)
                for paragraph in section.paragraphs:
                    unique(paragraph.paragraph_id)
                    if (paragraph.book_id, paragraph.chapter_id, paragraph.section_id) != (
                        self.metadata.book_id,
                        chapter.chapter_id,
                        section.section_id,
                    ):
                        raise ValueError("Un paragraphe appartient à un autre parent")
                    if any(loc.source_id != self.source_id for loc in paragraph.source_locations):
                        raise ValueError("Provenance étrangère au document")
        notes = {p.paragraph_id for p in self.paragraphs() if p.paragraph_type == "note"}
        for paragraph in self.paragraphs():
            refs = paragraph.note_references
            if len(refs) != len(set(refs)) or set(refs) - notes or paragraph.paragraph_id in refs:
                raise ValueError("Renvoi de note inconnu, autoréférent ou dupliqué")
        if any(p.sequence_index != i for i, p in enumerate(self.paragraphs())):
            raise ValueError("Ordre des paragraphes invalide")
        return self
