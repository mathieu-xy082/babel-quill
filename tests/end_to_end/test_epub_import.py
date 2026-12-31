import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, ZipFile

import pymupdf
import pytest
from test_cli import cli

from babel_quill.contracts.portable import project_txt_book
from babel_quill.export.epub import EPUB, OPF, XHTML
from babel_quill.models.document import Book, Extracted, Paragraph
from babel_quill.native_tools import epubcheck_command
from babel_quill.pipeline.workflow import BOOK, EXTRACTED

NS = {"x": XHTML, "p": OPF}


def xhtml(content: str) -> str:
    return (
        f'<html xmlns="{XHTML}" xmlns:epub="{EPUB}" xml:lang="de" lang="de">'
        f"<head><title>Der Leuchtturm</title></head><body>{content}</body></html>"
    )


def source_epub(
    path: Path,
    *,
    href: str = "two.xhtml#pier",
    encrypted: bool = False,
    layout: str = "",
    replace_body: str | None = None,
) -> bytes:
    image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 16, 16), False)
    image.clear_with(180)
    png = image.tobytes("png")
    with ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip", compress_type=ZIP_STORED)
        archive.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">'
            '<rootfiles><rootfile full-path="Book/volume.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        if encrypted:
            archive.writestr("META-INF/encryption.xml", "<encryption/>")
        archive.writestr(
            "Book/volume.opf",
            f'<package xmlns="{OPF}" version="3.0" unique-identifier="identifier">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:identifier id="identifier">urn:example:lighthouse</dc:identifier>'
            "<dc:title>Der Leuchtturm</dc:title><dc:language>de</dc:language>"
            '<meta property="dcterms:modified">2000-01-01T00:00:00Z</meta>'
            f"{layout}</metadata><manifest>"
            '<item id="nav" href="toc.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            '<item id="two" href="text/two.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="notes" href="text/notes.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="one" href="text/one.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="beam" href="art/light%20beam.png" media-type="image/png"/>'
            '</manifest><spine><itemref idref="one"/>'
            '<itemref idref="two"/><itemref idref="notes" linear="no"/></spine></package>',
        )
        archive.writestr(
            "Book/toc.xhtml",
            xhtml(
                '<nav epub:type="toc" id="contents"><h1>Inhalt</h1><ol>'
                '<li><span>Die Küste</span><ol><li><a href="text/one.xhtml#entry">Ankunft</a></li>'
                '<li><a href="text/two.xhtml#pier">Der Pier</a></li></ol></li>'
                '<li><a href="text/notes.xhtml#bell">Anmerkung</a></li></ol></nav>'
            ),
        )
        archive.writestr("Book/text/two.xhtml", xhtml('<p id="pier">Am Pier war es still.</p>'))
        archive.writestr(
            "Book/text/notes.xhtml",
            xhtml(
                '<aside id="bell" epub:type="footnote"><p>Ein Signal. '
                '<a href="one.xhtml#reference">Zurück</a></p></aside>'
            ),
        )
        archive.writestr(
            "Book/text/one.xhtml",
            xhtml(
                replace_body
                or (
                    '<section id="entry"><h1>Der Leuchtturm</h1>'
                    '<p id="reference">Der <em>rote</em> Himmel &amp; '
                    '<strong><span xml:lang="en">a ship</span></strong>.'
                    '<a epub:type="noteref" href="notes.xhtml#bell"><sup>1</sup></a><br/>'
                    f'Weiter zum <a href="{href}">Pier</a>.</p>'
                    "<h3>Das Signal</h3><hr/>"
                    '<figure><img src="../art/light%20beam.png" alt="Licht &amp; Nacht"/>'
                    "<figcaption>Eine Lampe.</figcaption></figure></section>"
                )
            ),
        )
        archive.writestr("Book/art/light beam.png", png)
    return png


@pytest.fixture
def epub_metadata(tmp_path: Path) -> Path:
    metadata = tmp_path / "book.yaml"
    metadata.write_text(
        "book_id: lighthouse\nsource_title: Der Leuchtturm\ntarget_title: The Lighthouse\n"
        "author: Fictif\nsource_language: de\ntarget_language: en\n",
        encoding="utf-8",
    )
    return metadata


def test_native_epub_roundtrip(tmp_path: Path, epub_metadata: Path) -> None:
    work = tmp_path / "work"
    source = tmp_path / "lighthouse.epub"
    image = source_epub(source)
    translations = {
        "Der Leuchtturm": "The Lighthouse",
        "Der rote Himmel & a ship.1\nWeiter zum Pier.": "The red sky & a ship. On to the pier.",
        "Das Signal": "The signal",
        "Eine Lampe.": "A lamp.",
        "Am Pier war es still.": "It was quiet on the pier.",
        "Ein Signal. Zurück": "A signal. Back",
    }
    cli(work, "extract", str(source), "--metadata", str(epub_metadata))
    cli(work, "normalize")
    cli(work, "segment", str(epub_metadata))
    snapshot = Extracted.model_validate_json((work / EXTRACTED).read_bytes())
    assert snapshot.schema_version == 3 and not snapshot.pages
    assert snapshot.epub and [u.epub_location.resource for u in snapshot.epub.units] == [
        *["Book/text/one.xhtml"] * 6,
        "Book/text/two.xhtml",
        "Book/text/notes.xhtml",
    ]
    cli(work, "tasks")
    job = json.loads((work / "tasks.json").read_bytes())
    items = [item for batch in job["batches"] for item in batch["items"]]
    assert job["schema_version"] == 2 and list(translations) == [i["source_text"] for i in items]
    result = tmp_path / "results.json"
    result.write_text(
        json.dumps(
            {
                "results": [
                    {"id": item["id"], "text": translations[item["source_text"]]} for item in items
                ]
            }
        )
    )
    cli(work, "import-results", str(result), "fixture en")
    cli(work, "validate")
    cli(work, "run", str(source), str(epub_metadata), "--preview")
    book = Book.model_validate_json((work / BOOK).read_bytes())
    with pytest.raises(ValueError, match="Only desktop v1/v2 TXT"):
        project_txt_book(book)
    first, second, auxiliary = book.chapters
    heading, text, section, _, _, _ = [p for s in first.sections for p in s.paragraphs]
    note = auxiliary.sections[0].paragraphs[0]
    assert heading.paragraph_id == items[0]["id"] and text.note_references == [note.paragraph_id]

    def href(p: Paragraph) -> str:
        return f"{p.chapter_id}.xhtml#{p.paragraph_id}"

    preview = work / "lighthouse-preview.epub"
    baseline = preview.read_bytes()
    cli(work, "run", str(source), str(epub_metadata), "--preview")
    assert preview.read_bytes() == baseline
    with ZipFile(preview) as archive:
        opf = ET.fromstring(archive.read("EPUB/package.opf"))
        assert [
            (node.get("idref"), node.get("linear")) for node in opf.findall("p:spine/p:itemref", NS)
        ][2:] == [(first.chapter_id, None), (second.chapter_id, None), (auxiliary.chapter_id, "no")]
        nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
        assert nav.findtext(".//x:li/x:span", namespaces=NS) == "Die Küste"
        assert [node.text for node in nav.findall(".//x:li/x:ol/x:li/x:a", NS)] == [
            "Ankunft",
            "Der Pier",
        ]
        chapter = ET.fromstring(archive.read(f"EPUB/{first.chapter_id}.xhtml"))
        assert chapter.findtext(".//x:em", namespaces=NS) == "rote"
        assert chapter.findtext(".//x:strong", namespaces=NS) == "a ship"
        assert chapter.find(".//x:span[x:strong]", NS).get("lang") == "en"
        assert (
            chapter.findtext(f'.//x:div[@id="{section.paragraph_id}"]/x:h3', namespaces=NS)
            == "Das Signal"
        )
        assert chapter.find(".//x:br", NS) is not None
        assert chapter.find(".//x:hr", NS) is not None
        links = chapter.findall(".//x:a", NS)
        assert [a.get("href") for a in links] == [
            href(note),
            href(second.sections[0].paragraphs[0]),
        ]
        assert links[0].get(f"{{{EPUB}}}type") == "noteref"
        note_doc = ET.fromstring(archive.read(f"EPUB/{auxiliary.chapter_id}.xhtml"))
        assert note_doc.find(".//x:a", NS).get("href") == href(text)
        img = chapter.find(".//x:img", NS)
        assert img.get("alt") == "Licht & Nacht"
        assert archive.read(f"EPUB/{img.get('src')}") == image
        assert (
            "Traduction en attente" not in archive.read(f"EPUB/{first.chapter_id}.xhtml").decode()
        )

    if epubcheck_command():
        cli(work, "export")
        assert (work / "lighthouse.epub").is_file()
        cli(work, "export", "--preview", "--check-preview", "--chapter", first.chapter_id)
        with ZipFile(preview) as archive:
            chapter = ET.fromstring(archive.read(f"EPUB/{first.chapter_id}.xhtml"))
            assert not chapter.findall(".//x:a", NS)
            assert "Weiter zum Pier." in "".join(chapter.itertext())


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (None, "Archive EPUB illisible"),
        ({"encrypted": True}, "chiffré"),
        ({"layout": '<meta property="rendition:layout">pre-paginated</meta>'}, "mise en page fixe"),
        ({"href": "two.xhtml#unknown"}, "Cible de lien EPUB introuvable"),
        ({"href": "%2E%2E/%2E%2E/%2E%2E/file"}, "hors du conteneur EPUB"),
        ({"replace_body": "<p>Exemple.<svg/></p>"}, "Balisage EPUB hors périmètre"),
    ],
)
def test_epub_import_failure_keeps_previous_extraction(
    tmp_path: Path, epub_metadata: Path, kwargs: dict[str, str | bool] | None, message: str
) -> None:
    work = tmp_path / "work"
    source = tmp_path / "lighthouse.epub"
    source_epub(source)
    cli(work, "extract", str(source), "--metadata", str(epub_metadata))
    initial = (work / EXTRACTED).read_bytes()
    if kwargs is None:
        source.write_bytes(b"not an EPUB")
    else:
        source_epub(source, **kwargs)
    assert message in cli(work, "extract", str(source), ok=False).stderr
    assert (work / EXTRACTED).read_bytes() == initial
