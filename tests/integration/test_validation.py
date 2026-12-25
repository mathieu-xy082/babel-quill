import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from babel_quill.export.cases import CaseAnnotations, CaseWord
from babel_quill.export.epub import XHTML, export
from babel_quill.export.segments import ReadingAlignment, ReadingPair
from babel_quill.models.document import (
    Annotation,
    Book,
    Normalized,
    ProviderMetadata,
    Revision,
    digest,
)
from babel_quill.pipeline.workflow import NORMALIZED
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import replace_paragraphs
from babel_quill.validation.check import check


def test_block_invalid_alignment(prepared: Book, work: Workspace) -> None:
    revision = Revision(
        stage="faithful",
        status="translated",
        text="Même traduction.",
        provider_metadata=ProviderMetadata(
            provider="human",
            model="test",
            prompt_version="1",
            input_hash=digest("test"),
        ),
    )
    paragraphs = list(prepared.paragraphs())
    book = replace_paragraphs(
        prepared,
        {
            p.paragraph_id: p.model_copy(update={"translation_revision": [revision]})
            for p in paragraphs[:2]
        },
    )
    normalized = work.read(NORMALIZED, Normalized)
    _, report = check(book, normalized)
    assert {"missing_translation", "suspected_duplicate"} <= {issue.code for issue in report.issues}
    assert not report.valid
    changed = normalized.model_copy(update={"units": normalized.units[:-1]})
    assert "coverage" in {i.code for i in check(book, changed)[1].issues}
    with pytest.raises(ValueError, match="bloqué"):
        export(work, book, report)


def test_optional_annotations(prepared: Book, work: Workspace) -> None:
    p = next(prepared.paragraphs())
    book = replace_paragraphs(
        prepared,
        {
            p.paragraph_id: p.model_copy(
                update={
                    "annotations": [
                        Annotation(kind="stress", text="Проло́г"),
                        Annotation(kind="grammar", text="Une note"),
                    ]
                }
            )
        },
    )
    _, report = check(book, work.read(NORMALIZED, Normalized), preview=True)
    for enriched in (False, True):
        path = export(work, book, report, preview=True, enrich=enriched)
        with ZipFile(path) as archive:
            root = ET.fromstring(archive.read("EPUB/" + p.chapter_id + ".xhtml"))
        paragraphs = root.findall(f".//{{{XHTML}}}div/*")
        assert paragraphs[0].text == p.source_text
        assert ("Проло́г" in [node.text for node in paragraphs]) == enriched
        assert ("Une note" in [node.text for node in paragraphs]) == enriched


def test_epubcheck_rejection(
    prepared: Book,
    work: Workspace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = tmp_path / "epubcheck.py"
    script.write_text("import sys\nsys.exit('error epub')\n", encoding="utf-8")
    monkeypatch.setattr(
        "babel_quill.export.epub.epubcheck_command", lambda: [sys.executable, str(script)]
    )
    _, report = check(prepared, work.read(NORMALIZED, Normalized), preview=True)
    with pytest.raises(ValueError, match="EPUBCheck a rejeté"):
        export(work, prepared, report, preview=True, check_preview=True)
    assert "error epub" in work.path("epubcheck-preview.log").read_text()
    assert not work.path("example-preview.epub").exists()


def test_cases_keep_russian_and_legend_separate(prepared: Book, work: Workspace) -> None:
    paragraph = next(p for p in prepared.paragraphs() if p.source_text == "Море было тихим.")
    revision = Revision(
        stage="faithful",
        status="translated",
        text="La mer était calme.",
        provider_metadata=ProviderMetadata(
            provider="human",
            model="test",
            prompt_version="1",
            input_hash=digest("test"),
        ),
    )
    identifier = paragraph.paragraph_id
    book = replace_paragraphs(
        prepared,
        {
            identifier: paragraph.model_copy(update={"translation_revision": [revision]}),
        },
    )
    alignment = ReadingAlignment(
        paragraphs={
            identifier: [
                ReadingPair(ru="Море было", fr="La mer était"),
                ReadingPair(ru="тихим.", fr="calme."),
            ],
        }
    )
    marked = CaseAnnotations(
        paragraphs={
            identifier: [CaseWord(index=2, word="тихим", case="ins")],
        }
    )
    _, report = check(book, work.read(NORMALIZED, Normalized), preview=True)
    for cases in (None, marked):
        path = export(work, book, report, preview=True, alignment=alignment, cases=cases)
        with ZipFile(path) as archive:
            number_of_legends = sum(
                b'id="case-legend"' in archive.read(name)
                for name in archive.namelist()
                if name.endswith(".xhtml")
            )
            root = ET.fromstring(archive.read("EPUB/" + paragraph.chapter_id + ".xhtml"))
        section = root.find(f".//{{{XHTML}}}div[@id='{identifier}']")
        assert section is not None
        assert ["".join(node.itertext()) for node in section] == [
            "Море было",
            "La mer était",
            "тихим.",
            "calme.",
        ]
        assert number_of_legends == int(cases is not None)
        highlights = section.findall(f".//{{{XHTML}}}span")
        assert [node.text for node in highlights] == (["тихим"] if cases else [])
        if cases:
            assert highlights[0].attrib["class"] == "case-word case-ins"
    stale = CaseAnnotations(
        paragraphs={
            identifier: [CaseWord(index=2, word="спокойным", case="ins")],
        }
    )
    with pytest.raises(ValueError, match="mot annoté différent"):
        export(work, book, report, preview=True, alignment=alignment, cases=stale)
