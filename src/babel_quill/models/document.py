"""Versioned on-disk document models."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Iterator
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
Kind = Literal[
    "paragraph", "dialogue", "chapter", "section", "separator", "verse", "note", "quote", "image"
]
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
    schema_version: Literal[1, 2, 3] = 1
    languages: LanguagePair | None = None

    @property
    def pair(self) -> LanguagePair:
        return self.languages or LEGACY_PAIR

    @model_validator(mode="after")
    def require_languages(self) -> LanguageSnapshot:
        if (self.languages is None) != (self.schema_version == 1):
            raise ValueError("Les schémas v2 et v3 exigent un couple de langues explicite")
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


class EpubLocation(Model):
    source_id: Hash
    resource: NonEmpty
    order: int = Field(ge=1)
    linear: bool
    method: Literal["epub"] = "epub"


SourceLocation = Annotated[Location | EpubLocation, Field(discriminator="method")]


class EpubAddress(Model):
    resource: NonEmpty
    fragment: NonEmpty | None = None


InlineTag = Literal["em", "strong", "sup", "sub", "i", "b", "code"]
BlockTag = Literal["p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "hr"]


class EpubRun(Model):
    text: Text = ""
    marks: tuple[InlineTag, ...] = ()
    language: LanguageTag | None = None
    link: EpubAddress | None = None
    noteref: bool = False
    image: Hash | None = None
    alt: Text = ""


class EpubMarkup(Model):
    tag: BlockTag
    language: LanguageTag
    anchors: tuple[NonEmpty, ...] = ()
    runs: list[EpubRun]


class EpubImage(Model):
    digest: Hash
    media_type: Literal["image/png", "image/jpeg"]
    data: str


class EpubTocEntry(Model):
    label: NonEmpty
    target: EpubAddress | None = None
    children: list[EpubTocEntry] = Field(default_factory=list)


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
    pages: list[Page] = Field(default_factory=list)
    epub: EpubSource | None = None

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = super().serialize(handler)
        if self.epub is None:
            data.pop("epub")
        return data

    @model_validator(mode="after")
    def check_locations(self) -> Extracted:
        if self.schema_version == 3:
            if self.pages or self.epub is None:
                raise ValueError("Extraction EPUB v3 attendue")
            check_epub_units(self.epub.units, self.source_id)
        elif self.epub is not None or not self.pages:
            raise ValueError("Extraction paginée attendue")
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
    source_locations: list[SourceLocation]
    before: Text
    after: Text | None = None


class Unit(Model):
    paragraph_type: Kind = "paragraph"
    source_locations: list[SourceLocation] = Field(min_length=1)
    source_text: Text = Field(validation_alias=AliasChoices("source_text", "source_text_ru"))
    epub: EpubMarkup | None = None

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.epub is None and "epub" in data:
            data.pop("epub")
        return data

    @model_validator(mode="after")
    def check_text(self) -> Unit:
        if self.epub:
            if len(self.source_locations) != 1 or not self.epub_location:
                raise ValueError("Provenance EPUB attendue")
            if self.source_text != nfc("".join(run.text for run in self.epub.runs)):
                raise ValueError("Texte et balisage EPUB incohérents")
            if self.paragraph_type == "image" and not any(run.image for run in self.epub.runs):
                raise ValueError("Illustration EPUB manquante")
        else:
            if any(isinstance(loc, EpubLocation) for loc in self.source_locations):
                raise ValueError("Balisage EPUB manquant")
            object.__setattr__(self, "source_text", self.source_text.strip())
        if not self.source_text.strip() and self.paragraph_type not in {"image", "separator"}:
            raise ValueError("Unité vide")
        if self.epub is None and (not self.source_text or self.paragraph_type == "image"):
            raise ValueError("Unité paginée vide ou non textuelle")
        return self

    @property
    def epub_location(self) -> EpubLocation | None:
        first = self.source_locations[0]
        return first if isinstance(first, EpubLocation) else None

    @property
    def translatable(self) -> bool:
        return bool(self.source_text.strip())


class EpubSource(Model):
    units: list[Unit] = Field(min_length=1)
    toc: list[EpubTocEntry] = Field(min_length=1)
    images: list[EpubImage]
    issues: list[Issue]


def check_epub_units(units: Iterable[Unit], source_id: str) -> None:
    for unit in units:
        location = unit.epub_location
        if location is None or location.source_id != source_id:
            raise ValueError("Provenance étrangère au document EPUB")


def epub_targets[T: Unit](units: Iterable[T]) -> dict[EpubAddress, T]:
    targets: dict[EpubAddress, T] = {}
    for unit in units:
        location, markup = unit.epub_location, unit.epub
        if location and markup:
            targets.setdefault(EpubAddress(resource=location.resource), unit)
            for anchor in markup.anchors:
                address = EpubAddress(resource=location.resource, fragment=anchor)
                if address in targets:
                    raise ValueError(f"Ancre EPUB dupliquée : {location.resource}#{anchor}")
                targets[address] = unit
    return targets


class Normalized(LanguageSnapshot):
    source_id: Hash
    extraction_hash: Hash
    units: list[Unit] = Field(min_length=1)
    audit: list[Audit]
    issues: list[Issue]
    epub_toc: list[EpubTocEntry] | None = None

    @model_validator(mode="after")
    def check_format(self) -> Normalized:
        if self.schema_version == 3 and self.epub_toc:
            check_epub_units(self.units, self.source_id)
        elif (
            self.schema_version == 3
            or self.epub_toc is not None
            or any(unit.epub for unit in self.units)
        ):
            raise ValueError("Format des unités normalisées incohérent")
        return self

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = super().serialize(handler)
        if self.epub_toc is None:
            data.pop("epub_toc")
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
    schema_version: Literal[1, 2, 3] = 1
    metadata: Bibliography
    source_id: Hash
    chapters: list[Chapter] = Field(min_length=1)
    issues: list[Issue] = Field(default_factory=list)
    epub_toc: list[EpubTocEntry] | None = None

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.epub_toc is None:
            data.pop("epub_toc")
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
        if self.schema_version == 3 and self.epub_toc:
            check_epub_units(self.paragraphs(), self.source_id)
        elif (
            self.schema_version == 3
            or self.epub_toc is not None
            or any(paragraph.epub for paragraph in self.paragraphs())
        ):
            raise ValueError("Format des paragraphes incohérent")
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
