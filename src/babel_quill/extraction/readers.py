"""Extract immutable input bytes with per-page provenance."""

import csv
import hashlib
import io
import re
import statistics
import subprocess
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import pymupdf

from babel_quill.config import Rules
from babel_quill.extraction.epub import MAX_ARCHIVE, read_epub
from babel_quill.language_profiles import RUSSIAN, LanguageProfile, profile_for
from babel_quill.models.document import (
    LEGACY_PAIR,
    Block,
    Extracted,
    Issue,
    LanguagePair,
    Location,
    Page,
    nfc,
)

Box = tuple[float, float, float, float]
RawBlock = tuple[Box, str, float | None]
OCR = Callable[[pymupdf.Page], list[RawBlock]]


class Extractor(Protocol):
    def __call__(
        self, data: bytes, source_id: str, rules: Rules, ocr: OCR | None
    ) -> list[Page]: ...


def txt(data: bytes, source_id: str, rules: Rules, ocr: OCR | None) -> list[Page]:
    value = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    blocks = [
        Block(location=Location(source_id=source_id, page=1, order=i, method="txt"), text=text)
        for i, text in enumerate(re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", value), 1)
        if text.strip()
    ]
    if not blocks:
        raise ValueError("TXT vide")
    return [Page(number=1, needs_ocr=False, blocks=blocks)]


def tesseract(page: pymupdf.Page, *, profile: LanguageProfile = RUSSIAN) -> list[RawBlock]:
    if profile.ocr_model is None:
        raise ValueError("Aucun modèle Tesseract configuré pour ce profil")
    image = page.get_pixmap(dpi=300)
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", profile.ocr_model, "tsv"],
            input=image.tobytes("png"),  # type: ignore[no-untyped-call]
            capture_output=True,
            check=True,
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise ValueError(
            f"OCR indisponible : installer Tesseract et le modèle {profile.ocr_model}"
        ) from exc
    except subprocess.CalledProcessError as exc:
        message = exc.stderr.decode(errors="replace")
        raise ValueError(f"OCR en échec pour le modèle {profile.ocr_model} : {message}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Délai OCR dépassé") from exc
    groups: dict[tuple[str, str], dict[str, list[dict[str, str]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for row in csv.DictReader(io.StringIO(result.stdout.decode("utf-8")), delimiter="\t"):
        if row["level"] == "5" and row["text"] and row["text"].strip():
            groups[row["block_num"], row["par_num"]][row["line_num"]].append(row)
    blocks: list[RawBlock] = []
    for lines in groups.values():
        words = [word for line in lines.values() for word in line]
        left = min(int(word["left"]) for word in words)
        top = min(int(word["top"]) for word in words)
        right = max(int(word["left"]) + int(word["width"]) for word in words)
        bottom = max(int(word["top"]) + int(word["height"]) for word in words)
        confidence = min(float(word["conf"]) for word in words)
        blocks.append(
            (
                (left * 72 / 300, top * 72 / 300, right * 72 / 300, bottom * 72 / 300),
                "\n".join(
                    profile.word_separator.join(word["text"] for word in line)
                    for line in lines.values()
                ),
                confidence if confidence >= 0 else None,
            )
        )
    return blocks


def reading_order(
    blocks: list[RawBlock],
    center: float,
    layout: str,
) -> list[RawBlock]:
    def by_position(block: RawBlock) -> tuple[float, float]:
        return block[0][1], block[0][0]

    left = [block for block in blocks if block[0][2] <= center]
    right = [block for block in blocks if block[0][0] >= center]
    spanning = [block for block in blocks if block[0][0] < center < block[0][2]]
    overlap = (
        left
        and right
        and (
            max(min(b[0][1] for b in left), min(b[0][1] for b in right))
            < min(max(b[0][3] for b in left), max(b[0][3] for b in right))
        )
    )
    if layout == "single" or (layout == "auto" and not overlap):
        return sorted(blocks, key=by_position)
    ordered: list[RawBlock] = []
    for heading in sorted(spanning, key=by_position):
        for column in (left, right):
            above = [block for block in column if block[0][1] < heading[0][1]]
            ordered.extend(sorted(above, key=by_position))
            column[:] = [block for block in column if block[0][1] >= heading[0][1]]
        ordered.append(heading)
    return ordered + sorted(left, key=by_position) + sorted(right, key=by_position)


def native_blocks(page: pymupdf.Page, layout: str) -> list[RawBlock]:
    center = page.rect.width / 2
    result: list[RawBlock] = []
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    data = page.get_text("dict", flags=flags)  # type: ignore[no-untyped-call]
    for block in data["blocks"]:
        if block["type"] != 0:
            continue
        lines: list[tuple[Box, str]] = []
        for line in block["lines"]:
            value = ""
            previous = None
            for span in line["spans"]:
                if previous is not None and span["bbox"][0] - previous > span["size"] * 0.25:
                    value += " "
                value += span["text"]
                previous = span["bbox"][2]
            if value.strip():
                lines.append((line["bbox"], value))
        if not lines:
            continue
        left = [line for line in lines if line[0][2] <= center]
        right = [line for line in lines if line[0][0] >= center]
        overlap = (
            left
            and right
            and (
                max(min(b[0][1] for b in left), min(b[0][1] for b in right))
                < min(max(b[0][3] for b in left), max(b[0][3] for b in right))
            )
        )
        groups = [lines]
        if left and right and (layout == "double" or (layout == "auto" and overlap)):
            spanning = [line for line in lines if line not in left and line not in right]
            groups = [left, right, *[[line] for line in spanning]]
        for group in groups:
            box: Box = (
                min(line[0][0] for line in group),
                min(line[0][1] for line in group),
                max(line[0][2] for line in group),
                max(line[0][3] for line in group),
            )
            result.append((box, "\n".join(line[1] for line in group), None))
    return result


def pdf(data: bytes, source_id: str, rules: Rules, ocr: OCR | None) -> list[Page]:
    pages: list[Page] = []
    with pymupdf.open(stream=data, filetype="pdf") as document:  # type: ignore[no-untyped-call]
        if document.needs_pass or document.is_encrypted or document.metadata.get("encryption"):
            raise ValueError("PDF chiffré : extraction refusée")
        if document.is_repaired:
            raise ValueError("PDF corrompu : le lecteur a dû réparer sa structure")
        if not document.page_count:
            raise ValueError("PDF sans page")
        for number, page in enumerate(document, 1):
            # Use unrotated page coordinates for both text and OCR.
            page.set_rotation(0)
            native = native_blocks(page, rules.layout)
            raw_text = "".join(text for _, text, _ in native)
            letters = sum(char.isalpha() for char in raw_text)
            images = page.get_image_info()
            needs_ocr = (
                letters < (rules.min_letters or RUSSIAN.min_letters)
                or raw_text.count("\ufffd") > max(2, letters // 10)
            ) and bool(raw_text.strip() or images or page.get_drawings())
            used_ocr = needs_ocr and ocr is not None
            raw = ocr(page) if needs_ocr and ocr is not None else native
            issues: list[Issue] = []
            if needs_ocr and (not used_ocr or not any(t.strip() for _, t, _ in raw)):
                issues.append(
                    Issue(
                        code="ocr_required",
                        severity="error",
                        message=(
                            f"Page {number} : extraction insuffisante. Activer ou vérifier l’OCR."
                        ),
                    )
                )
            if images:
                area = page.rect.width * page.rect.height
                scan = used_ocr and any(
                    (b[2] - b[0]) * (b[3] - b[1]) >= area * 0.8
                    for b in (image["bbox"] for image in images)
                )
                if not scan or len(images) > 1:
                    issues.append(Issue(code="image", message=f"Page {number} : image à examiner."))
            blocks: list[Block] = []
            for order, (box, value, confidence) in enumerate(
                reading_order(raw, page.rect.width / 2, rules.layout), 1
            ):
                if confidence is not None and confidence < 65:
                    issues.append(
                        Issue(
                            code="ocr_confidence",
                            message=(
                                f"Page {number}, bloc {order} : "
                                f"confiance OCR minimale {confidence:g}."
                            ),
                        )
                    )
                blocks.append(
                    Block(
                        location=Location(
                            source_id=source_id,
                            page=number,
                            order=order,
                            bbox=box,
                            method="ocr" if used_ocr else "pdf",
                            confidence=confidence,
                        ),
                        text=nfc(value),
                    )
                )
            pages.append(
                Page(
                    number=number,
                    needs_ocr=needs_ocr,
                    height=page.rect.height,
                    blocks=blocks,
                    issues=issues,
                )
            )
    return pages


EXTRACTORS: dict[str, Extractor] = {".pdf": pdf, ".txt": txt}


def extract(
    path: Path, rules: Rules, *, ocr: OCR | None = None, pair: LanguagePair = LEGACY_PAIR
) -> Extracted:
    if path.suffix.lower() == ".epub":
        if ocr:
            raise ValueError("L’import EPUB utilise le texte XHTML : retirer --ocr")
        if rules.block_order or rules.boundaries or rules.note_links:
            raise ValueError("Les corrections par page ne s’appliquent pas à une source EPUB")
        try:
            with path.open("rb") as source:
                data = source.read(MAX_ARCHIVE + 1)
            if len(data) > MAX_ARCHIVE:
                raise ValueError("Taille maximale du fichier EPUB dépassée")
            source_id = hashlib.sha256(data).hexdigest()
            return Extracted(
                schema_version=3,
                languages=pair,
                source_id=source_id,
                source_filename=path.name,
                epub=read_epub(data, source_id, pair.source_language),
            )
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"EPUB absent ou illisible : {path.name} ({exc})") from exc
    extractor = EXTRACTORS.get(path.suffix.lower())
    if extractor is None:
        raise ValueError(f"Format non pris en charge : {path.suffix}")
    profile = profile_for(pair.source_language, generic_text=True)
    if rules.min_letters is None:
        rules = rules.model_copy(update={"min_letters": profile.min_letters})
    try:
        data = path.read_bytes()
        source_id = hashlib.sha256(data).hexdigest()
        pages = extractor(data, source_id, rules, ocr)
    except (OSError, UnicodeError, pymupdf.FileDataError) as exc:
        raise ValueError(f"Source absente, corrompue ou illisible : {path.name} ({exc})") from exc
    return Extracted(
        schema_version=1 if pair == LEGACY_PAIR else 2,
        languages=None if pair == LEGACY_PAIR else pair,
        source_id=source_id,
        source_filename=path.name,
        pages=pages,
    )


def line_height(block: Block) -> float | None:
    box = block.location.bbox
    return (box[3] - box[1]) / len(block.text.strip().splitlines()) if box else None


def typical_line_height(page: Page) -> float | None:
    heights = [height for block in page.blocks if (height := line_height(block)) and height > 0]
    return statistics.median(heights) if heights else None
