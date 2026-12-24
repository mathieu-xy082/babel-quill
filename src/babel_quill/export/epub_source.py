"""Render normalized EPUB source runs and load their local illustrations."""

import base64
import hashlib
from collections.abc import Iterable
from itertools import groupby

from markupsafe import Markup, escape

from babel_quill.models.document import Book, EpubAddress, EpubRun, Extracted, Paragraph
from babel_quill.pipeline.workflow import EXTRACTED
from babel_quill.storage.local import Workspace


def illustrations(
    work: Workspace, book: Book, paragraphs: Iterable[Paragraph]
) -> dict[str, tuple[str, str, bytes]]:
    ids = {run.image for p in paragraphs if p.epub for run in p.epub.runs if run.image}
    if not ids:
        return {}
    extracted = work.read(EXTRACTED, Extracted)
    if not extracted.epub or extracted.source_id != book.source_id:
        raise ValueError("Illustrations d’une autre source EPUB")
    result: dict[str, tuple[str, str, bytes]] = {}
    for image in extracted.epub.images:
        if image.digest not in ids:
            continue
        data = base64.b64decode(image.data, validate=True)
        if hashlib.sha256(data).hexdigest() != image.digest:
            raise ValueError(f"Illustration EPUB altérée : {image.digest}")
        extension = "png" if image.media_type == "image/png" else "jpg"
        result[image.digest] = (f"images/{image.digest}.{extension}", image.media_type, data)
    if ids != result.keys():
        raise ValueError("Illustration EPUB absente de l’extraction")
    return result


def render_source(
    paragraph: Paragraph, targets: dict[EpubAddress, str], images: dict[str, str]
) -> Markup:
    markup = paragraph.epub
    if markup is None:
        raise ValueError("Balisage EPUB manquant")

    def render_run(run: EpubRun) -> Markup:
        if run.image:
            content = Markup('<img src="{}" alt="{}"/>').format(images[run.image], run.alt)
        else:
            content = escape(run.text)
            if markup.tag != "pre":
                content = Markup("<br/>").join(content.split("\n"))
        for mark in reversed(run.marks):
            content = Markup("<{0}>{1}</{0}>").format(mark, content)
        if run.language and run.language != markup.language:
            content = Markup('<span lang="{0}" xml:lang="{0}">{1}</span>').format(
                run.language, content
            )
        return content

    pieces: list[Markup] = []
    for (link, noteref), runs in groupby(markup.runs, lambda run: (run.link, run.noteref)):
        content = Markup("").join(render_run(run) for run in runs)
        if link and (href := targets.get(link)):
            if noteref:
                content = Markup('<a epub:type="noteref" href="{}">{}</a>').format(href, content)
            else:
                content = Markup('<a href="{}">{}</a>').format(href, content)
        pieces.append(content)
    return Markup("").join(pieces)
