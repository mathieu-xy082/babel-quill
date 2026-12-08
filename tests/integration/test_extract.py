import hashlib
import shutil
import subprocess
from pathlib import Path

import pymupdf
import pytest

from babel_quill.config import Rules
from babel_quill.extraction.readers import RawBlock, extract, tesseract


def test_native_and_scan_detection_preserve_columns_and_hash(tmp_path: Path) -> None:
    file = tmp_path / "mixed.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=400, height=700)
        page.insert_text((230, 100), "Right column content")
        page.insert_text((20, 100), "Left column content")
        page.insert_text((230, 200), "More right content")
        page.insert_text((20, 200), "More left content")
        vector = pdf.new_page()
        vector.draw_rect((25, 30, 45, 80))
        pdf.new_page()
        pdf.save(file)
    original = file.read_bytes()
    called = []

    def spy(page: pymupdf.Page) -> list[RawBlock]:
        called.append(page.number)
        return [((10, 10, 100, 40), "Глава вторая", 56)]

    document = extract(file, Rules(), ocr=spy)
    assert called == [1]
    assert file.read_bytes() == original
    assert document.source_id == hashlib.sha256(original).hexdigest()
    assert [b.text.strip() for b in document.pages[0].blocks] == [
        "Left column content",
        "More left content",
        "Right column content",
        "More right content",
    ]
    assert [p.needs_ocr for p in document.pages] == [False, True, False]
    assert document.pages[1].blocks[0].location.confidence == 56
    assert document.pages[1].issues[0].code == "ocr_confidence"
    assert extract(file, Rules()).pages[1].issues[0].severity == "error"


def test_invalid_sources(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Format"):
        extract(tmp_path / "a.fb2", Rules())
    with pytest.raises(ValueError, match="illisible"):
        extract(tmp_path / "missing.pdf", Rules())
    file = tmp_path / "bad.pdf"
    file.write_bytes(b"not a pdf")
    with pytest.raises(ValueError, match="corrompu"):
        extract(file, Rules())
    with pymupdf.open() as document:
        document.new_page()
        document.save(file, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret")
    with pytest.raises(ValueError, match="chiffré"):
        extract(file, Rules())


def test_tesseract_russian(tmp_path: Path) -> None:
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract non installé")
    langs = subprocess.check_output(["tesseract", "--list-langs"], text=True)
    if "rus" not in langs.splitlines():
        pytest.skip("Modèle OCR russe non installé")
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not font.is_file():
        pytest.skip("Police cyrillique non installée")
    scanned = tmp_path / "scan.pdf"
    with pymupdf.open() as original, pymupdf.open() as output:
        page = original.new_page(width=450, height=100)
        page.insert_text(
            (20, 55), "Русский текст", fontname="dejavu", fontfile=str(font), fontsize=28
        )
        pixmap = page.get_pixmap(dpi=150)
        output.new_page(width=450, height=100).insert_image(page.rect, pixmap=pixmap)
        output.save(scanned)
    extracted = extract(scanned, Rules(), ocr=tesseract)
    assert "Русский текст" in " ".join(block.text for block in extracted.pages[0].blocks)
    assert extracted.pages[0].blocks[0].location.method == "ocr"
    assert extracted.pages[0].blocks[0].location.confidence is not None
