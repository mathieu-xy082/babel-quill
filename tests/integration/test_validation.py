from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from ruslit.export.epub import XHTML, export
from ruslit.models.document import Annotation, Book, Normalized, ProviderMetadata, Revision, digest
from ruslit.pipeline.workflow import NORMALIZED
from ruslit.storage.local import Workspace
from ruslit.translation.jobs import replace_paragraphs
from ruslit.validation.check import check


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
        assert paragraphs[0].text == p.source_text_ru
        assert ("Проло́г" in [node.text for node in paragraphs]) == enriched
        assert ("Une note" in [node.text for node in paragraphs]) == enriched


def test_epubcheck_rejection(
    prepared: Book,
    work: Workspace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    binary = tmp_path / "epubcheck"
    binary.write_text("#!/bin/sh\necho 'error epub' >&2\nexit 1\n")
    binary.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    _, report = check(prepared, work.read(NORMALIZED, Normalized), preview=True)
    with pytest.raises(ValueError, match="EPUBCheck a rejeté"):
        export(work, prepared, report, preview=True, check_preview=True)
    assert "error epub" in work.path("epubcheck-preview.log").read_text()
    assert not work.path("example-preview.epub").exists()
