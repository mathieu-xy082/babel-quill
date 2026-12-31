"""Portable TXT projection only; it is not a desktop workspace reader."""

from __future__ import annotations

from html import escape
from typing import Literal

from pydantic import Field, StrictInt, model_validator

from babel_quill.contracts.profile import PROFILE
from babel_quill.models.document import (
    Book,
    Hash,
    Identifier,
    Kind,
    Location,
    Model,
    NonEmpty,
    Pass,
    Status,
    Text,
    digest,
)
from babel_quill.models.language import LanguageTag


class PortableMetadata(Model):
    book_id: Identifier
    source_title: NonEmpty
    target_title: NonEmpty
    author: NonEmpty
    source_language: LanguageTag
    target_language: LanguageTag


class TxtLocation(Model):
    page: StrictInt = Field(ge=1, le=1)
    order: StrictInt = Field(ge=1, le=2_147_483_647)
    method: Literal["txt"]


class PortableRevision(Model):
    stage: Pass | Literal["manual"]
    status: Status
    text: Text | None

    @model_validator(mode="after")
    def validate_revision(self) -> PortableRevision:
        if self.status == "pending" or (self.status == "approved" and self.stage != "manual"):
            raise ValueError("Invalid revision state")
        if self.status == "failed":
            if self.text is not None:
                raise ValueError("Invalid revision text")
        elif not self.text or not self.text.strip():
            raise ValueError("Invalid revision text")
        return self


class PortableUnit(Model):
    paragraph_id: Identifier
    sequence_index: StrictInt = Field(ge=0, le=2_147_483_647)
    paragraph_type: Kind
    source_text: Text
    source_hash: Hash
    source_locations: list[TxtLocation] = Field(min_length=1)
    translation_revision: list[PortableRevision]
    validation_status: Literal["pending", "valid", "warning", "invalid"]

    @property
    def translation_status(self) -> Status:
        return self.translation_revision[-1].status if self.translation_revision else "pending"

    @property
    def translation_text(self) -> str | None:
        return next((r.text for r in reversed(self.translation_revision) if r.text), None)


class PortableBook(Model):
    format: str
    version: int = Field(strict=True)
    metadata: PortableMetadata
    source_id: Hash
    units: list[PortableUnit] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_invariants(self) -> PortableBook:
        if self.format != PROFILE["book_format"] or self.version != PROFILE["book_version"]:
            raise ValueError("Unsupported portable format/version")
        if not all((self.metadata.source_title, self.metadata.target_title, self.metadata.author)):
            raise ValueError("Blank metadata")
        counts: dict[str, int] = {}
        for index, unit in enumerate(self.units):
            if unit.sequence_index != index:
                raise ValueError("Invalid unit order")
            if (
                unit.paragraph_type == "image"
                or not unit.source_text
                or unit.source_text != unit.source_text.strip()
            ):
                raise ValueError("Expected a TXT unit")
            if unit.source_hash != digest(unit.source_text):
                raise ValueError("Invalid source_hash")
            key = digest(f"{self.metadata.book_id}\0{unit.paragraph_type}\0{unit.source_text}")
            counts[key] = counts.get(key, 0) + 1
            if unit.paragraph_id != f"p-{key[:24]}-{counts[key]}":
                raise ValueError("Invalid paragraph_id")
            approved = False
            for revision in unit.translation_revision:
                if approved and revision.status != "approved":
                    raise ValueError("Cannot overwrite approval")
                approved = revision.status == "approved"
        return self


def project_txt_book(book: Book) -> PortableBook:
    if book.schema_version not in {1, 2}:
        raise ValueError("Only desktop v1/v2 TXT books can be projected")
    units = []
    for paragraph in book.paragraphs():
        locations = []
        for loc in paragraph.source_locations:
            if not isinstance(loc, Location) or loc.method != "txt" or loc.page != 1:
                raise ValueError("Only desktop v1/v2 TXT books can be projected")
            locations.append(TxtLocation(page=1, order=loc.order, method="txt"))
        units.append(
            PortableUnit(
                paragraph_id=paragraph.paragraph_id,
                sequence_index=paragraph.sequence_index,
                paragraph_type=paragraph.paragraph_type,
                source_text=paragraph.source_text,
                source_hash=paragraph.source_hash,
                source_locations=locations,
                translation_revision=[
                    PortableRevision(stage=r.stage, status=r.status, text=r.text)
                    for r in paragraph.translation_revision
                ],
                validation_status=paragraph.validation_status,
            )
        )
    metadata = book.metadata
    return PortableBook(
        format=PROFILE["book_format"],
        version=PROFILE["book_version"],
        metadata=PortableMetadata(
            book_id=metadata.book_id,
            source_title=metadata.source_title,
            target_title=metadata.target_title,
            author=metadata.author,
            source_language=metadata.source_language,
            target_language=metadata.target_language,
        ),
        source_id=book.source_id,
        units=units,
    )


def xml_text(text: str) -> str:
    """Escape XML character data, not attributes or a complete EPUB document."""
    return escape(text, quote=False)
