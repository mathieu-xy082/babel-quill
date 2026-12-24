import json
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, ZipFile

import pymupdf
import pytest

from babel_quill.export.epub import DC, XHTML, XML_LANG
from babel_quill.models.document import Book
from babel_quill.native_tools import epubcheck_command
from babel_quill.pipeline.workflow import BOOK

NS = {"x": XHTML}


def cli(
    work: Path, *args: str, ok: bool = True, rules: Path | None = None
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "babel_quill.cli", "--workspace", str(work)]
    if rules:
        command.extend(["--rules", str(rules)])
    result = subprocess.run(
        [*command, *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) == ok, (result.stdout, result.stderr)
    return result


def test_preview_is_reproducible_and_selectable(tmp_path: Path) -> None:
    root = tmp_path / "work"
    source = tmp_path / "text.txt"
    source.write_text("Пролог\n\nТест & <русский>.\n\nГлава 1\n\nЛес.", encoding="utf-8")
    metadata = tmp_path / "book.yaml"
    metadata.write_text("book_id: example\ntitle_ru: Тест\ntitle_fr: Essai\nauthor: Auteur\n")
    cli(root, "run", str(source), str(metadata), "--preview", "--synthetic")
    valid_path = root / "example-preview.epub"
    data = valid_path.read_bytes()
    cli(root, "run", str(source), str(metadata), "--preview", "--synthetic")
    assert valid_path.read_bytes() == data

    book = Book.model_validate_json((root / BOOK).read_bytes())
    chapter = book.chapters[0].chapter_id
    cli(root, "export", "--preview", "--chapter", chapter)
    with ZipFile(valid_path) as archive:
        assert archive.infolist()[0].filename == "mimetype"
        assert archive.infolist()[0].compress_type == ZIP_STORED
        nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
        assert [node.attrib["href"] for node in nav.findall(".//x:a", NS)] == [chapter + ".xhtml"]
        body = ET.fromstring(archive.read(f"EPUB/{chapter}.xhtml"))
        assert "Édition partielle" in "".join(body.itertext())
        assert "synthétique" in "".join(body.itertext())
        for div in body.findall(".//x:div", NS):
            ru, fr = div
            assert [ru.attrib["lang"], fr.attrib["lang"]] == ["ru", "fr"]
            assert fr.attrib["{http://www.w3.org/XML/1998/namespace}lang"] == "fr"
        assert body.findtext(".//x:div/x:p", namespaces=NS) == "Тест & <русский>."
        css = archive.read("EPUB/bilingual.css")
        assert b"italic" in css and b"px" not in css and b"column" not in css

    assert "bloqué" in cli(root, "export", ok=False).stderr
    assert not (root / "example.epub").exists()


def test_import_then_strict_epubcheck(tmp_path: Path) -> None:
    if not epubcheck_command():
        pytest.skip("EPUBCheck non installé")
    work = tmp_path / "work"
    source = tmp_path / "text.txt"
    source.write_text("Пролог\n\n— Ёж & море.\n\nГлава 1\n\nЛес.\n\nПримечание.", encoding="utf-8")
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        """boundaries:
  - {page: 1, order: 5, kind: note}
note_links:
  - reference: {page: 1, order: 2}
    note: {page: 1, order: 5}
""",
        encoding="utf-8",
    )
    metadata = tmp_path / "metadata.yaml"
    metadata.write_text("book_id: example\ntitle_ru: Тест\ntitle_fr: Essai\nauthor: Auteur\n")
    cli(work, "extract", str(source))
    cli(work, "normalize", rules=rules)
    cli(work, "segment", str(metadata), rules=rules)
    cli(work, "tasks")
    job = json.loads((work / "tasks.json").read_bytes())
    french = {
        "Пролог": "Prologue",
        "— Ёж & море.": "— Le hérisson & la mer.",
        "Глава 1": "Chapitre 1",
        "Лес.": "La forêt.",
        "Примечание.": "Une note.",
    }
    results = [
        {"id": item["id"], "text": french[item["russian"]]}
        for batch in job["batches"]
        for item in batch["items"]
    ]
    result_file = work / "results.json"
    result_file.write_text(json.dumps({"results": results}, ensure_ascii=False), encoding="utf-8")
    cli(work, "import-results", str(result_file), "test éditorial", "--ai-assisted")
    cli(work, "validate")
    cli(work, "run", str(source), str(metadata), rules=rules)
    cover = tmp_path / "cover.png"
    pixels = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 120), False)
    pixels.clear_with(240)
    pixels.save(cover)
    cli(work, "export", "--cover", str(cover))
    assert (work / "epubcheck.log").is_file()
    with ZipFile(work / "example.epub") as archive:
        package = ET.fromstring(archive.read("EPUB/package.opf"))
        assert package.attrib["version"] == "3.0"
        assert archive.read("EPUB/cover.png") == cover.read_bytes()
        assert [
            node.text for node in package.findall(".//{http://purl.org/dc/elements/1.1/}language")
        ] == [
            "ru",
            "fr",
        ]
        assert (
            "assistée par intelligence artificielle"
            in archive.read("EPUB/titlepage.xhtml").decode()
        )
        assert "Chapitre 1" in archive.read("EPUB/nav.xhtml").decode()
        book = Book.model_validate_json((work / BOOK).read_bytes())
        href = archive.read(f"EPUB/{book.chapters[0].chapter_id}.xhtml").decode()
        note = archive.read(f"EPUB/{book.chapters[1].chapter_id}.xhtml").decode()
        assert 'epub:type="noteref"' in href
        assert 'epub:type="footnote"' in note and "Retour au passage" in note

    paragraph = book.chapters[0].sections[0].paragraphs[1]
    alignment = work / "reading.json"
    pairs = [{"ru": "— Ёж", "fr": "— Le hérisson"}, {"ru": "& море.", "fr": "& la mer."}]

    def save_alignment() -> None:
        alignment.write_text(
            json.dumps({"paragraphs": {paragraph.paragraph_id: pairs}}, ensure_ascii=False),
            encoding="utf-8",
        )

    save_alignment()
    cli(work, "export", "--segments", str(alignment))
    path = work / "example-segments.epub"
    version = path.read_bytes()
    assert (work / "epubcheck-segments.log").is_file()
    with ZipFile(path) as archive:
        root = ET.fromstring(archive.read(f"EPUB/{paragraph.chapter_id}.xhtml"))
        group = root.find(f".//x:div[@id='{paragraph.paragraph_id}']", NS)
        assert group is not None
        assert [(node.attrib["lang"], node.text) for node in list(group)[:4]] == [
            ("ru", "— Ёж"),
            ("fr", "— Le hérisson"),
            ("ru", "& море."),
            ("fr", "& la mer."),
        ]
        assert group.find(".//x:a", NS) is not None
    pairs[1]["fr"] = "& la forêt."
    save_alignment()
    error = cli(work, "export", "--segments", str(alignment), ok=False)
    assert "ne reconstituent pas le paragraphe" in error.stderr
    assert path.read_bytes() == version


@pytest.mark.parametrize(
    ("source_language", "target_language", "heading", "original", "translation", "segments"),
    [
        (
            "de-DE",
            "en-GB",
            "Kapitel 1",
            "„Der Hafen ist still.“",
            "“The harbour is quiet.”",
            ("„Der Hafen", "ist still.“"),
        ),
        (
            "ja-JP",
            "en-US",
            "第一章　海",
            "「港は静かだ。」",
            "“The harbour is quiet.”",
            ("「港は", "静かだ。」"),
        ),
    ],
)
def test_multilingual_input_to_strict_epub(
    tmp_path: Path,
    source_language: str,
    target_language: str,
    heading: str,
    original: str,
    translation: str,
    segments: tuple[str, str],
) -> None:
    if not epubcheck_command():
        pytest.skip("EPUBCheck non installé")
    work = tmp_path / "work"
    source = tmp_path / "text.txt"
    source.write_text(f"{heading}\n\n{original}\n", encoding="utf-8")
    metadata = tmp_path / "metadata.yaml"
    metadata.write_text(
        json.dumps(
            {
                "book_id": "harbor",
                "source_title": heading,
                "target_title": "The harbour",
                "author": "Fictif",
                "source_language": source_language,
                "target_language": target_language,
            }
        )
    )
    cli(work, "run", str(source), str(metadata), "--preview")
    cli(work, "tasks")
    job = json.loads((work / "tasks.json").read_bytes())
    items = [item for batch in job["batches"] for item in batch["items"]]
    assert [item["source_text"] for item in items] == [heading, original]
    responses = tmp_path / "responses.json"
    responses.write_text(
        json.dumps(
            {
                "results": [
                    {"id": items[0]["id"], "text": "Chapter 1"},
                    {"id": items[1]["id"], "text": translation},
                ]
            }
        )
    )
    cli(work, "import-results", str(responses), "fixture en")
    alignment = tmp_path / "segments.json"
    alignment.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "languages": {
                    "source_language": source_language,
                    "target_language": target_language,
                },
                "paragraphs": {
                    items[1]["id"]: [
                        {"source_text": segments[0], "translation_text": "“The harbour"},
                        {"source_text": segments[1], "translation_text": "is quiet.”"},
                    ]
                },
            }
        )
    )
    cli(work, "export", "--segments", str(alignment))

    book = Book.model_validate_json((work / BOOK).read_bytes())
    assert (work / "epubcheck-segments.log").is_file()
    with ZipFile(work / "harbor-segments.epub") as archive:
        opf = ET.fromstring(archive.read("EPUB/package.opf"))
        assert [node.text for node in opf.findall(f".//{{{DC}}}language")] == [
            source_language,
            target_language,
        ]
        assert [node.get(XML_LANG) for node in opf.findall(f".//{{{DC}}}title")] == [
            target_language,
            source_language,
        ]
        nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
        assert [(node.get("lang"), node.text) for node in nav.findall(".//x:a/x:span", NS)] == [
            (source_language, heading),
            (target_language, "Chapter 1"),
        ]
        content = ET.fromstring(archive.read(f"EPUB/{book.chapters[0].chapter_id}.xhtml"))
        paragraph = content.find(f".//x:div[@id='{items[1]['id']}']", NS)
        assert paragraph is not None
        assert [(node.get("lang"), node.get(XML_LANG)) for node in paragraph] == [
            (source_language, source_language),
            (target_language, target_language),
        ] * 2
        assert [node.text for node in paragraph] == [
            segments[0],
            "“The harbour",
            segments[1],
            "is quiet.”",
        ]

    annotations = tmp_path / "cases.json"
    annotations.write_text(
        json.dumps(
            {
                "paragraphs": {
                    items[1]["id"]: [
                        {"index": 0, "word": "Hafen", "case": "acc"},
                    ]
                }
            }
        )
    )
    failure = cli(work, "export", "--case-colors", str(annotations), ok=False)
    assert "disponibles pour le texte russe" in failure.stderr
