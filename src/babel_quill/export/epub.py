"""Small deterministic EPUB 3 container with XML generated from trusted structure."""

import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from jinja2 import Environment, PackageLoader, StrictUndefined
from markupsafe import Markup

from babel_quill.export.cases import CASE_LABELS, CaseAnnotations, annotate
from babel_quill.export.segments import ReadingAlignment
from babel_quill.models.document import Book, Chapter
from babel_quill.storage.local import Workspace, atomic_bytes
from babel_quill.validation.check import Report

MIMETYPE = "application/epub+zip"
XHTML = "http://www.w3.org/1999/xhtml"
EPUB = "http://www.idpf.org/2007/ops"
OPF = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
ENV = Environment(
    loader=PackageLoader("babel_quill.export", "templates"),
    autoescape=True,
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


def xml(node: ET.Element) -> bytes:
    return cast(bytes, ET.tostring(node, encoding="utf-8", xml_declaration=True))


def chapter_titles(chapter: Chapter, index: int) -> tuple[str, str | None]:
    heading = chapter.heading
    if heading:
        return heading.source_text, heading.translation_text
    return f"Раздел {index}", f"Section {index}"


def navigation(chapters: list[Chapter]) -> bytes:
    html = ET.Element("html", {"xmlns": XHTML, "xmlns:epub": EPUB, "lang": "fr", XML_LANG: "fr"})
    ET.SubElement(ET.SubElement(html, "head"), "title").text = "Table des matières"
    nav = ET.SubElement(ET.SubElement(html, "body"), "nav", {"epub:type": "toc", "id": "toc"})
    ET.SubElement(nav, "h1").text = "Table des matières"
    listing = ET.SubElement(nav, "ol")
    for i, chapter in enumerate(chapters, 1):
        ru, fr = chapter_titles(chapter, i)
        link = ET.SubElement(
            ET.SubElement(listing, "li"), "a", {"href": chapter.chapter_id + ".xhtml"}
        )
        span = ET.SubElement(link, "span", {"lang": "ru", XML_LANG: "ru"})
        span.text = ru
        if fr:
            span.tail = " · "
            ET.SubElement(link, "span", {"lang": "fr", XML_LANG: "fr"}).text = fr
    return xml(html)


def package(
    book: Book,
    chapters: list[Chapter],
    title: str,
    ai: bool,
    modified: str,
    cover: tuple[str, str] | None,
    segmented: bool,
    case_colored: bool,
) -> bytes:
    root = ET.Element(
        "package",
        {
            "xmlns": OPF,
            "version": "3.0",
            "unique-identifier": "identifier",
            XML_LANG: "fr",
        },
    )
    metadata = ET.SubElement(root, "metadata", {"xmlns:dc": DC})
    ET.SubElement(metadata, "dc:identifier", {"id": "identifier"}).text = (
        "urn:babel-quill:"
        + book.metadata.book_id
        + (":segments" if segmented else "")
        + (":cases" if case_colored else "")
    )
    ET.SubElement(metadata, "dc:title", {"id": "fr-title", XML_LANG: "fr"}).text = title
    ET.SubElement(
        metadata, "dc:title", {"id": "ru-title", XML_LANG: "ru"}
    ).text = book.metadata.source_title
    ET.SubElement(
        metadata, "meta", {"refines": "#fr-title", "property": "title-type"}
    ).text = "main"
    ET.SubElement(
        metadata, "meta", {"refines": "#ru-title", "property": "title-type"}
    ).text = "original"
    ET.SubElement(metadata, "dc:creator").text = book.metadata.author
    for language in ("ru", "fr"):
        ET.SubElement(metadata, "dc:language").text = language
    if book.metadata.source_edition:
        ET.SubElement(metadata, "dc:source").text = book.metadata.source_edition
    if book.metadata.translation_credit:
        ET.SubElement(metadata, "dc:contributor").text = book.metadata.translation_credit
    ET.SubElement(metadata, "dc:description").text = (
        "Édition bilingue russe-français. "
        + ("Traduction assistée par intelligence artificielle." if ai else "")
    ).strip()
    ET.SubElement(metadata, "meta", {"property": "dcterms:modified"}).text = modified
    manifest = ET.SubElement(root, "manifest")
    for id_, href, media, props in [
        ("nav", "nav.xhtml", "application/xhtml+xml", "nav"),
        ("titlepage", "titlepage.xhtml", "application/xhtml+xml", None),
        ("css", "bilingual.css", "text/css", None),
        *(
            (chapter.chapter_id, chapter.chapter_id + ".xhtml", "application/xhtml+xml", None)
            for chapter in chapters
        ),
        *([("cover", cover[0], cover[1], "cover-image")] if cover else []),
    ]:
        attrs = {"id": id_, "href": href, "media-type": media}
        if props:
            attrs["properties"] = props
        ET.SubElement(manifest, "item", attrs)
    spine = ET.SubElement(root, "spine")
    for id_ in ["titlepage", "nav", *(chapter.chapter_id for chapter in chapters)]:
        ET.SubElement(spine, "itemref", {"idref": id_})
    return xml(root)


def include_cover(path: Path | None) -> tuple[str, str, bytes] | None:
    if path is None:
        return None
    image = path.read_bytes()
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "cover.png", "image/png", image
    if image.startswith(b"\xff\xd8\xff"):
        return "cover.jpg", "image/jpeg", image
    raise ValueError("La couverture locale doit être en PNG ou JPEG")


def write_archive(
    path: Path,
    book: Book,
    chapters: list[Chapter],
    *,
    preview: bool,
    enrich: bool,
    cover: Path | None,
    modified: str,
    alignment: ReadingAlignment | None,
    cases: CaseAnnotations | None,
) -> None:
    if datetime.strptime(modified, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") != modified:
        raise ValueError("Date EPUB attendue sous la forme AAAA-MM-JJThh:mm:ssZ")
    chosen = [p for c in chapters for s in c.sections for p in s.paragraphs]
    anchors = {p.paragraph_id: f"{p.chapter_id}.xhtml#{p.paragraph_id}" for p in chosen}
    backlinks: dict[str, list[str]] = {}
    for paragraph in chosen:
        for reference in paragraph.note_references:
            backlinks.setdefault(reference, []).append(anchors[paragraph.paragraph_id])
    ai = any(
        r.provider_metadata.ai_assisted and r.text for p in chosen for r in p.translation_revision
    )
    synthetic = any(p.current and p.current.provider_metadata.synthetic for p in chosen)
    segments = alignment.paragraphs if alignment else {}
    colored: dict[str, list[Markup]] = {}
    if cases:
        for paragraph in chosen:
            identifier = paragraph.paragraph_id
            if identifier in cases.paragraphs:
                pairs = segments.get(identifier)
                pieces = [pair.ru for pair in pairs] if pairs else [paragraph.source_text]
                colored[identifier] = annotate(pieces, cases.paragraphs[identifier])
    title = book.metadata.target_title
    if alignment:
        title += " — Segments courts"
    if colored:
        title += " — Cas russes"
    if preview:
        title += " (édition partielle)"
    image = include_cover(cover)
    front = ENV.get_template("titlepage.xhtml.j2").render(
        metadata=book.metadata,
        preview=preview,
        ai=ai,
        synthetic=synthetic,
        case_labels=CASE_LABELS if colored else {},
        cover=image[0] if image else None,
    )
    with ZipFile(path, "w") as archive:

        def add(name: str, content: str | bytes, method: int = ZIP_DEFLATED) -> None:
            archive.writestr(ZipInfo(name), content, compress_type=method)

        add("mimetype", MIMETYPE, ZIP_STORED)
        add(
            "META-INF/container.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>""",
        )
        add(
            "EPUB/package.opf",
            package(
                book,
                chapters,
                title,
                ai,
                modified,
                (image[0], image[1]) if image else None,
                alignment is not None,
                bool(colored),
            ),
        )
        add("EPUB/nav.xhtml", navigation(chapters))
        add("EPUB/titlepage.xhtml", front)
        css = ENV.loader.get_source(ENV, "bilingual.css")[0]  # type: ignore[union-attr]
        if colored:
            css += ENV.loader.get_source(ENV, "cases.css")[0]  # type: ignore[union-attr]
        add("EPUB/bilingual.css", css)
        if image:
            add("EPUB/" + image[0], image[2])
        for i, chapter in enumerate(chapters, 1):
            add(
                "EPUB/" + chapter.chapter_id + ".xhtml",
                ENV.get_template("chapter.xhtml.j2").render(
                    title=chapter_titles(chapter, i)[0],
                    paragraphs=[p for section in chapter.sections for p in section.paragraphs],
                    preview=preview,
                    synthetic=synthetic,
                    enrich=enrich,
                    anchors=anchors,
                    backlinks=backlinks,
                    segments=segments,
                    colored=colored,
                ),
            )


def export(
    work: Workspace,
    book: Book,
    report: Report,
    *,
    preview: bool = False,
    chapter_ids: set[str] | None = None,
    enrich: bool = False,
    cover: Path | None = None,
    modified: str = "2000-01-01T00:00:00Z",
    check_preview: bool = False,
    alignment: ReadingAlignment | None = None,
    cases: CaseAnnotations | None = None,
) -> Path:
    if chapter_ids and not preview:
        raise ValueError("Une sélection de chapitres nécessite le mode aperçu")
    if any(issue.code == "coverage" for issue in report.issues):
        raise ValueError(
            "Export bloqué : le document segmenté doit correspondre au texte normalisé"
        )
    if not preview and not report.valid:
        raise ValueError("Export complet bloqué : consulter validation.json")
    chapters = [c for c in book.chapters if not chapter_ids or c.chapter_id in chapter_ids]
    if not chapters or (chapter_ids and chapter_ids != {c.chapter_id for c in chapters}):
        raise ValueError("Sélection de chapitres inconnue")
    if alignment:
        alignment.verify(book)
    if cases:
        cases.verify(book)
        if not any(
            p.paragraph_id in cases.paragraphs
            for c in chapters
            for s in c.sections
            for p in s.paragraphs
        ):
            raise ValueError("Aucune annotation de cas dans les chapitres sélectionnés")
    check = not preview or check_preview
    checker = shutil.which("epubcheck") if check else None
    if check and not checker:
        raise ValueError("EPUBCheck est requis pour cet export")
    suffix = (
        ("-segments" if alignment else "")
        + ("-cases" if cases else "")
        + ("-preview" if preview else "")
    )
    target = work.path(book.metadata.book_id + suffix + ".epub")
    with TemporaryDirectory(dir=work.root) as scratch:
        candidate = Path(scratch) / target.name
        write_archive(
            candidate,
            book,
            chapters,
            preview=preview,
            enrich=enrich,
            cover=cover,
            modified=modified,
            alignment=alignment,
            cases=cases,
        )
        if checker:
            try:
                result = subprocess.run(
                    [checker, str(candidate)],
                    capture_output=True,
                    timeout=180,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                atomic_bytes(
                    work.path("epubcheck" + suffix + ".log"),
                    (exc.stdout or b"") + (exc.stderr or b"") + b"\nTimeout: 180 s\n",
                )
                raise ValueError("Délai EPUBCheck dépassé : consulter le journal") from exc
            atomic_bytes(work.path("epubcheck" + suffix + ".log"), result.stdout + result.stderr)
            if result.returncode:
                raise ValueError("EPUBCheck a rejeté le fichier : consulter le journal")
        atomic_bytes(target, candidate.read_bytes())
    return target
