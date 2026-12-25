"""Small deterministic EPUB 3 container with XML generated from trusted structure."""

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
from babel_quill.export.epub_source import illustrations, render_source
from babel_quill.export.segments import ReadingAlignment
from babel_quill.models.document import (
    LEGACY_PAIR,
    Book,
    Chapter,
    EpubAddress,
    EpubTocEntry,
    LanguagePair,
    epub_targets,
)
from babel_quill.native_tools import epubcheck_command
from babel_quill.storage.local import Workspace, atomic_bytes
from babel_quill.validation.check import Report

MIMETYPE = "application/epub+zip"
XHTML = "http://www.w3.org/1999/xhtml"
EPUB = "http://www.idpf.org/2007/ops"
OPF = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
SECTION_LABEL = {"de": "Abschnitt", "en": "Section", "fr": "Section", "ja": "節", "ru": "Раздел"}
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


def chapter_titles(chapter: Chapter, index: int, pair: LanguagePair) -> tuple[str, str | None]:
    heading = chapter.heading
    if heading:
        return heading.source_text, heading.translation_text
    source_label = SECTION_LABEL.get(pair.source_language.split("-", 1)[0], "")
    target_label = SECTION_LABEL.get(pair.target_language.split("-", 1)[0], "")
    return f"{source_label} {index}".strip(), f"{target_label} {index}".strip()


def navigation(
    chapters: list[Chapter],
    pair: LanguagePair,
    toc: list[EpubTocEntry] | None,
    targets: dict[EpubAddress, str],
) -> bytes:
    html = ET.Element("html", {"xmlns": XHTML, "xmlns:epub": EPUB, "lang": "fr", XML_LANG: "fr"})
    ET.SubElement(ET.SubElement(html, "head"), "title").text = "Table des matières"
    nav = ET.SubElement(ET.SubElement(html, "body"), "nav", {"epub:type": "toc", "id": "toc"})
    ET.SubElement(nav, "h1").text = "Table des matières"
    listing = ET.SubElement(nav, "ol")

    def imported(entries: list[EpubTocEntry], parent: ET.Element) -> None:
        for entry in entries:
            href = targets.get(entry.target) if entry.target else None
            children = ET.Element("ol")
            imported(entry.children, children)
            if not href and not len(children):
                continue
            item = ET.SubElement(parent, "li")
            attrs = {"lang": pair.source_language, XML_LANG: pair.source_language, "dir": "auto"}
            if href:
                attrs["href"] = href
            ET.SubElement(item, "a" if href else "span", attrs).text = entry.label
            if len(children):
                item.append(children)

    if toc:
        imported(toc, listing)
        if len(listing):
            return xml(html)
    for i, chapter in enumerate(chapters, 1):
        source, target = chapter_titles(chapter, i, pair)
        link = ET.SubElement(
            ET.SubElement(listing, "li"), "a", {"href": chapter.chapter_id + ".xhtml"}
        )
        span = ET.SubElement(
            link,
            "span",
            {"lang": pair.source_language, XML_LANG: pair.source_language, "dir": "auto"},
        )
        span.text = source
        if target:
            span.tail = " · "
            ET.SubElement(
                link,
                "span",
                {"lang": pair.target_language, XML_LANG: pair.target_language, "dir": "auto"},
            ).text = target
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
    source_images: dict[str, tuple[str, str, bytes]],
) -> bytes:
    pair = book.metadata.pair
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
        + (f":{pair.source_language}:{pair.target_language}" if pair != LEGACY_PAIR else "")
        + (":segments" if segmented else "")
        + (":cases" if case_colored else "")
    )
    ET.SubElement(
        metadata, "dc:title", {"id": "translation-title", XML_LANG: pair.target_language}
    ).text = title
    ET.SubElement(
        metadata, "dc:title", {"id": "source-title", XML_LANG: pair.source_language}
    ).text = book.metadata.source_title
    ET.SubElement(
        metadata, "meta", {"refines": "#translation-title", "property": "title-type"}
    ).text = "main"
    ET.SubElement(
        metadata, "meta", {"refines": "#source-title", "property": "title-type"}
    ).text = "original"
    ET.SubElement(metadata, "dc:creator").text = book.metadata.author
    for language in dict.fromkeys((pair.source_language, pair.target_language)):
        ET.SubElement(metadata, "dc:language").text = language
    if book.metadata.source_edition:
        ET.SubElement(metadata, "dc:source").text = book.metadata.source_edition
    if book.metadata.translation_credit:
        ET.SubElement(metadata, "dc:contributor").text = book.metadata.translation_credit
    ET.SubElement(metadata, "dc:description").text = (
        (
            "Édition bilingue russe-français. "
            if pair == LEGACY_PAIR
            else f"Édition bilingue {pair.source_language} / {pair.target_language}. "
        )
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
        *((f"img-{key}", path, media, None) for key, (path, media, _) in source_images.items()),
    ]:
        attrs = {"id": id_, "href": href, "media-type": media}
        if props:
            attrs["properties"] = props
        ET.SubElement(manifest, "item", attrs)
    spine = ET.SubElement(root, "spine")
    for id_ in ("titlepage", "nav"):
        ET.SubElement(spine, "itemref", {"idref": id_})
    for chapter in chapters:
        attrs = {"idref": chapter.chapter_id}
        location = chapter.sections[0].paragraphs[0].epub_location
        if location and not location.linear:
            attrs["linear"] = "no"
        ET.SubElement(spine, "itemref", attrs)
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
    source_images: dict[str, tuple[str, str, bytes]],
) -> None:
    if datetime.strptime(modified, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") != modified:
        raise ValueError("Date EPUB attendue sous la forme AAAA-MM-JJThh:mm:ssZ")
    chosen = [p for c in chapters for s in c.sections for p in s.paragraphs]
    anchors = {p.paragraph_id: f"{p.chapter_id}.xhtml#{p.paragraph_id}" for p in chosen}
    targets = {
        address: anchors[p.paragraph_id]
        for address, p in epub_targets(book.paragraphs()).items()
        if p.paragraph_id in anchors
    }
    image_paths = {key: value[0] for key, value in source_images.items()}
    rich = {p.paragraph_id: render_source(p, targets, image_paths) for p in chosen if p.epub}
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
                pieces = (
                    [segment.source_text for segment in pairs] if pairs else [paragraph.source_text]
                )
                colored[identifier] = annotate(pieces, cases.paragraphs[identifier])
    title = book.metadata.target_title
    if book.metadata.target_language.split("-", 1)[0] == "fr":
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
                source_images,
            ),
        )
        pair = book.metadata.pair
        add("EPUB/nav.xhtml", navigation(chapters, pair, book.epub_toc, targets))
        add("EPUB/titlepage.xhtml", front)
        css = ENV.loader.get_source(ENV, "bilingual.css")[0]  # type: ignore[union-attr]
        if colored:
            css += ENV.loader.get_source(ENV, "cases.css")[0]  # type: ignore[union-attr]
        add("EPUB/bilingual.css", css)
        if image:
            add("EPUB/" + image[0], image[2])
        for image_path, _, payload in source_images.values():
            add("EPUB/" + image_path, payload)
        for i, chapter in enumerate(chapters, 1):
            add(
                "EPUB/" + chapter.chapter_id + ".xhtml",
                ENV.get_template("chapter.xhtml.j2").render(
                    title=chapter_titles(chapter, i, pair)[0],
                    source_language=pair.source_language,
                    target_language=pair.target_language,
                    paragraphs=[p for section in chapter.sections for p in section.paragraphs],
                    preview=preview,
                    synthetic=synthetic,
                    enrich=enrich,
                    anchors=anchors,
                    backlinks=backlinks,
                    segments=segments,
                    colored=colored,
                    rich=rich,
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
    if book.epub_toc is not None and (alignment or cases):
        raise ValueError(
            "Source EPUB : les segments courts et les couleurs de cas sont indisponibles"
        )
    source_images = illustrations(
        work,
        book,
        (p for chapter in chapters for section in chapter.sections for p in section.paragraphs),
    )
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
    checker = epubcheck_command() if check else None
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
            source_images=source_images,
        )
        if checker:
            try:
                result = subprocess.run(
                    [*checker, str(candidate)],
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
