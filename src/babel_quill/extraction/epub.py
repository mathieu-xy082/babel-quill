"""Read the supported subset of a reflowable EPUB without extracting files."""

import base64
import hashlib
import posixpath
import re
from collections.abc import Iterator
from io import BytesIO
from typing import cast
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, ZipInfo
from zlib import error as ZlibError

from babel_quill.models.document import (
    BlockTag,
    EpubAddress,
    EpubImage,
    EpubLocation,
    EpubMarkup,
    EpubRun,
    EpubSource,
    EpubTocEntry,
    InlineTag,
    Issue,
    Kind,
    Unit,
    epub_targets,
)
from babel_quill.models.language import LanguageTag

CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
OPF = "http://www.idpf.org/2007/opf"
XHTML = "http://www.w3.org/1999/xhtml"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
MAX_ARCHIVE = 128 * 1024 * 1024
MAX_RESOURCE = 16 * 1024 * 1024
BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "hr"}
CONTAINERS = {
    "body",
    "main",
    "section",
    "article",
    "div",
    "aside",
    "header",
    "footer",
    "figure",
    "figcaption",
    "blockquote",
}
BLOCK_CONTENT = BLOCKS | CONTAINERS | {"img"}
INLINE = {"em", "strong", "sup", "sub", "i", "b", "code"}
NOTES = {"footnote", "endnote", "rearnote"}
SPACE = re.compile(r"[ \t\r\n]+")


def address(resource: str, href: str) -> EpubAddress:
    url = urlsplit(href)
    path = unquote(url.path, errors="strict")
    if url.scheme or url.netloc or url.query or path.startswith("/") or "\\" in path:
        raise ValueError(f"Adresse EPUB locale attendue : {resource} → {href}")
    target = (
        posixpath.normpath(posixpath.join(posixpath.dirname(resource), path)) if path else resource
    )
    if not target or target in {".", ".."} or target.startswith("../"):
        raise ValueError(f"Adresse hors du conteneur EPUB : {resource} → {href}")
    return EpubAddress(resource=target, fragment=unquote(url.fragment, errors="strict") or None)


def tag(element: ET.Element) -> str:
    return element.tag.removeprefix(f"{{{XHTML}}}")


def semantic(element: ET.Element) -> set[str]:
    return set(element.get(EPUB_TYPE, "").split())


def language(element: ET.Element, inherited: LanguageTag) -> LanguageTag:
    return element.get(XML_LANG) or element.get("lang") or inherited


def identifier(element: ET.Element) -> str | None:
    return element.get("id") or element.get(XML_ID)


def visible(element: ET.Element) -> bool:
    return "hidden" not in element.attrib and tag(element) not in {"script", "style", "nav"}


class Reader:
    def __init__(self, archive: ZipFile, source_id: str, source_language: LanguageTag):
        self.archive = archive
        self.source_id = source_id
        self.source_language = source_language
        self.issues: list[Issue] = []
        self.assets: dict[str, EpubImage] = {}
        self.manifest: dict[str, tuple[str, str, set[str]]] = {}
        self.media: dict[str, str] = {}
        self.bytes_read = 0

        entries = archive.infolist()
        self.entries: dict[str, ZipInfo] = {info.filename: info for info in entries}
        if len(entries) != len(self.entries) or len(entries) > 10_000:
            raise ValueError("Nombre ou noms des entrées ZIP invalides")
        if "META-INF/encryption.xml" in self.entries or any(info.flag_bits & 1 for info in entries):
            raise ValueError("EPUB chiffré ou protégé : importer un fichier sans chiffrement")

    def read(self, resource: str) -> bytes:
        info = self.entries.get(resource)
        if info is None or info.is_dir():
            raise ValueError(f"Ressource EPUB manquante : {resource}")
        if info.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
            raise ValueError(f"Compression ZIP EPUB non prise en charge : {resource}")
        self.bytes_read += info.file_size
        if info.file_size > MAX_RESOURCE or self.bytes_read > MAX_ARCHIVE:
            raise ValueError(f"Limite de lecture EPUB dépassée : {resource}")
        return self.archive.read(info)

    def xml(self, resource: str) -> ET.Element:
        try:
            data = self.read(resource)
            if b"<!ENTITY" in data:
                raise ValueError(f"Déclaration d’entité XML interdite : {resource}")
            root = ET.fromstring(data, parser=ET.XMLParser(encoding="UTF-8"))
        except ET.ParseError as exc:
            raise ValueError(f"XML EPUB invalide : {resource} ({exc})") from exc
        pending = [(root, 0)]
        while pending:
            element, depth = pending.pop()
            if depth > 80:
                raise ValueError(f"XML EPUB trop imbriqué : {resource}")
            pending.extend((child, depth + 1) for child in element)
        return root

    def image(self, resource: str, src: str) -> str:
        target = address(resource, src)
        if not src or target.fragment:
            raise ValueError(f"Adresse d’illustration EPUB invalide : {resource} → {src}")
        path = target.resource
        if path not in self.assets:
            media = self.media.get(path)
            if media not in {"image/png", "image/jpeg"}:
                raise ValueError(f"Illustration EPUB hors PNG/JPEG : {path}")
            data = self.read(path)
            signature = b"\x89PNG\r\n\x1a\n" if media == "image/png" else b"\xff\xd8\xff"
            if not data.startswith(signature):
                raise ValueError(f"Illustration EPUB invalide : {path}")
            self.assets[path] = EpubImage(
                digest=hashlib.sha256(data).hexdigest(),
                media_type=media,
                data=base64.b64encode(data).decode("ascii"),
            )
        return self.assets[path].digest

    def inline(
        self, element: ET.Element, resource: str, current: EpubRun, *, root: bool = False
    ) -> Iterator[EpubRun]:
        if not visible(element):
            return
        name = tag(element)
        updates: dict[str, object] = {
            "language": language(element, current.language or self.source_language)
        }
        if not root:
            if name in INLINE:
                updates["marks"] = (*current.marks, cast(InlineTag, name))
            elif name == "a":
                href = element.get("href")
                if href is not None:
                    url = urlsplit(href)
                    if url.scheme in {"http", "https", "mailto"} or url.netloc:
                        self.issues.append(
                            Issue(
                                code="epub_external_link",
                                message=f"Lien externe conservé comme texte : {resource} → {href}",
                            )
                        )
                    else:
                        updates["link"] = address(resource, href)
                        updates["noteref"] = "noteref" in semantic(element)
            elif name == "img":
                yield EpubRun.model_validate(
                    {
                        **current.model_dump(),
                        **updates,
                        "image": self.image(resource, element.get("src", "")),
                        "alt": element.get("alt", ""),
                    }
                )
                return
            elif name == "br":
                yield current.model_copy(update={"text": "\n"})
                return
            elif name not in {"span", "small", "abbr", "cite", "s", "u", "bdi"}:
                raise ValueError(f"Balisage EPUB hors périmètre : {resource} <{name}>")
        state = current.model_copy(update=updates)
        if element.text:
            yield state.model_copy(update={"text": element.text})
        for child in element:
            yield from self.inline(child, resource, state)
            if child.tail:
                yield state.model_copy(update={"text": child.tail})

    def content(self, resource: str, linear: bool) -> list[Unit]:
        root = self.xml(resource)
        body = root.find(f"{{{XHTML}}}body")
        if root.tag != f"{{{XHTML}}}html" or body is None:
            raise ValueError(f"Document XHTML EPUB invalide : {resource}")
        seen: set[str] = set()
        for element in root.iter():
            if id_ := identifier(element):
                if id_ in seen:
                    raise ValueError(f"Ancre EPUB dupliquée : {resource}#{id_}")
                seen.add(id_)
        units: list[Unit] = []
        pending: list[str] = []

        def walk(element: ET.Element, inherited: LanguageTag, note: bool, quote: bool) -> None:
            if not visible(element):
                return
            name = tag(element)
            lang = language(element, inherited)
            is_note = note or bool(semantic(element) & NOTES)
            is_quote = quote or name == "blockquote"
            if id_ := identifier(element):
                pending.append(id_)
            if name in CONTAINERS and any(tag(child) in BLOCK_CONTENT for child in element):
                for child in element:
                    empty_anchor = (
                        tag(child) == "a"
                        and identifier(child)
                        and not len(child)
                        and not (child.text or "").strip()
                    )
                    if visible(child) and tag(child) not in BLOCK_CONTENT and not empty_anchor:
                        raise ValueError(f"Bloc EPUB inattendu : {resource} <{tag(child)}>")
                    if child.tail and child.tail.strip():
                        raise ValueError(f"Texte hors bloc EPUB : {resource}")
                if element.text and element.text.strip():
                    raise ValueError(f"Texte hors bloc EPUB : {resource}")
                for child in element:
                    walk(child, lang, is_note, is_quote)
                return
            if name == "a":
                return
            if name not in BLOCK_CONTENT:
                raise ValueError(f"Bloc EPUB hors périmètre : {resource} <{name}>")
            runs = tidy_runs(
                self.inline(element, resource, EpubRun(language=lang), root=name != "img"),
                pre=name == "pre",
            )
            text = "".join(run.text for run in runs)
            if not (text.strip() or any(run.image for run in runs) or name == "hr"):
                return
            kind: Kind = "paragraph"
            if name == "hr":
                kind = "separator"
            elif not text.strip():
                kind = "image"
            elif is_note:
                kind = "note"
            elif name == "h1":
                kind = "chapter"
            elif name in {"h2", "h3", "h4", "h5", "h6"}:
                kind = "section"
            elif is_quote:
                kind = "quote"
            elif name == "pre":
                kind = "verse"
            anchors = pending + [
                id_
                for descendant in element.iter()
                if descendant is not element
                if (id_ := identifier(descendant))
            ]
            block_tag = cast(BlockTag, name) if name in BLOCKS else "p"
            units.append(
                Unit(
                    paragraph_type=kind,
                    source_locations=[
                        EpubLocation(
                            source_id=self.source_id,
                            resource=resource,
                            order=len(units) + 1,
                            linear=linear,
                        )
                    ],
                    source_text=text,
                    epub=EpubMarkup(
                        tag="blockquote" if kind == "quote" else block_tag,
                        language=lang,
                        anchors=tuple(anchors),
                        runs=runs,
                    ),
                )
            )
            pending.clear()

        if id_ := identifier(root):
            pending.append(id_)
        walk(body, language(root, self.source_language), False, False)
        if not units:
            raise ValueError(f"Document de lecture EPUB vide : {resource}")
        if pending and (markup := units[-1].epub):
            units[-1] = units[-1].model_copy(
                update={"epub": markup.model_copy(update={"anchors": (*markup.anchors, *pending)})}
            )
        return units

    def toc(self, resource: str) -> list[EpubTocEntry]:
        root = self.xml(resource)
        tables = [nav for nav in root.iter(f"{{{XHTML}}}nav") if "toc" in semantic(nav)]
        if len(tables) != 1:
            raise ValueError(f"Table des matières EPUB absente ou ambiguë : {resource}")

        def entries(container: ET.Element) -> list[EpubTocEntry]:
            result: list[EpubTocEntry] = []
            for item in container.findall(f"{{{XHTML}}}ol/{{{XHTML}}}li"):
                label = next((child for child in item if tag(child) in {"a", "span"}), None)
                if label is None or not (text := " ".join("".join(label.itertext()).split())):
                    raise ValueError(f"Entrée de navigation EPUB sans libellé : {resource}")
                href = label.get("href")
                result.append(
                    EpubTocEntry(
                        label=text,
                        target=address(resource, href) if href is not None else None,
                        children=entries(item),
                    )
                )
            return result

        return entries(tables[0])

    def book(self) -> EpubSource:
        if self.read("mimetype") != b"application/epub+zip":
            raise ValueError("Type MIME EPUB invalide")
        container = self.xml("META-INF/container.xml")
        packages = container.findall(f"{{{CONTAINER}}}rootfiles/{{{CONTAINER}}}rootfile")
        if len(packages) != 1 or packages[0].get("media-type") != "application/oebps-package+xml":
            raise ValueError("Une seule édition EPUB avec document OPF est prise en charge")
        package = address("", packages[0].get("full-path", ""))
        if package.fragment:
            raise ValueError("Chemin OPF EPUB invalide")
        root = self.xml(package.resource)
        if root.tag != f"{{{OPF}}}package" or root.get("version") != "3.0":
            raise ValueError("Un document OPF EPUB 3 est requis")
        for meta in root.findall(f"{{{OPF}}}metadata/{{{OPF}}}meta"):
            if (
                meta.get("property") == "rendition:layout"
                and (meta.text or "").strip() == "pre-paginated"
            ):
                raise ValueError("La mise en page fixe EPUB est hors périmètre")

        for item in root.findall(f"{{{OPF}}}manifest/{{{OPF}}}item"):
            id_, href, media = (item.get(attr, "") for attr in ("id", "href", "media-type"))
            props = set(item.get("properties", "").split())
            if not id_ or not href or not media or id_ in self.manifest:
                raise ValueError("Entrée de manifeste EPUB invalide")
            url = urlsplit(href)
            if url.scheme or url.netloc:
                continue
            target = address(package.resource, href)
            if target.fragment or target.resource in self.media:
                raise ValueError(f"Ressource du manifeste EPUB ambiguë : {href}")
            self.manifest[id_] = (target.resource, media, props)
            self.media[target.resource] = media

        nav = [
            path
            for path, media, props in self.manifest.values()
            if "nav" in props and media == "application/xhtml+xml"
        ]
        if len(nav) != 1:
            raise ValueError("Un seul document de navigation EPUB XHTML est requis")
        units: list[Unit] = []
        seen: set[str] = set()
        for item in root.findall(f"{{{OPF}}}spine/{{{OPF}}}itemref"):
            if "rendition:layout-pre-paginated" in item.get("properties", "").split():
                raise ValueError("La mise en page fixe EPUB est hors périmètre")
            idref = item.get("idref", "")
            if idref not in self.manifest or idref in seen:
                raise ValueError(f"Entrée du spine EPUB inconnue ou dupliquée : {idref}")
            seen.add(idref)
            path, media, _ = self.manifest[idref]
            if path == nav[0]:
                continue
            if media != "application/xhtml+xml":
                raise ValueError(f"Document de lecture EPUB hors XHTML : {path}")
            units.extend(self.content(path, linear=item.get("linear") != "no"))
        if not any((loc := unit.epub_location) and loc.linear for unit in units):
            raise ValueError("Le spine EPUB doit contenir au moins un document de lecture linéaire")
        toc = self.toc(nav[0])
        targets = epub_targets(units)
        for unit in units:
            for run in unit.epub.runs if unit.epub else []:
                if run.link and run.link not in targets:
                    raise ValueError(
                        "Cible de lien EPUB introuvable : "
                        f"{run.link.resource}#{run.link.fragment or ''}"
                    )
                if run.noteref and run.link and targets[run.link].paragraph_type != "note":
                    raise ValueError(
                        f"Cible de note EPUB sans sémantique de note : {run.link.fragment}"
                    )
        pending = list(toc)
        while pending:
            entry = pending.pop()
            if entry.target and entry.target not in targets:
                raise ValueError(f"Cible de navigation EPUB introuvable : {entry.label}")
            pending.extend(entry.children)
        return EpubSource(
            units=units,
            toc=toc,
            images=list({image.digest: image for image in self.assets.values()}.values()),
            issues=self.issues,
        )


def tidy_runs(runs: Iterator[EpubRun], *, pre: bool) -> list[EpubRun]:
    result: list[EpubRun] = []
    after_space = True
    for run in runs:
        text = run.text
        if run.image:
            after_space = False
        elif text == "\n":
            after_space = True
        elif not pre:
            text = SPACE.sub(" ", text)
            if after_space:
                text = text.lstrip(" ")
            if not text:
                continue
            after_space = text.endswith(" ")
        result.append(EpubRun.model_validate({**run.model_dump(), "text": text}))
    if not pre:
        while result and not result[-1].image:
            if text := result[-1].text.rstrip(" \n"):
                result[-1] = result[-1].model_copy(update={"text": text})
                break
            result.pop()
    return result


def read_epub(data: bytes, source_id: str, source_language: LanguageTag) -> EpubSource:
    try:
        with ZipFile(BytesIO(data)) as archive:
            return Reader(archive, source_id, source_language).book()
    except (BadZipFile, EOFError, NotImplementedError, RuntimeError, ZlibError) as exc:
        raise ValueError(f"Archive EPUB illisible : {exc}") from exc
