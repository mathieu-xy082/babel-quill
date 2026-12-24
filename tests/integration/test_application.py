from pathlib import Path
from zipfile import ZipFile

from babel_quill.config import Rules
from babel_quill.models.document import Bibliography
from babel_quill.pipeline import application, workflow
from babel_quill.storage.local import Workspace


def test_run_book_from_python(tmp_path: Path, work: Workspace, metadata: Bibliography) -> None:
    source = tmp_path / "source.txt"
    source.write_text("На рассвете море было тихим.", encoding="utf-8")
    with work.locked():
        output = application.run_book(work, Rules(), source, metadata, synthetic=True, preview=True)
    assert output == work.path("example-preview.epub")
    with ZipFile(output) as archive:
        assert archive.read("mimetype") == b"application/epub+zip"
    paragraph = next(workflow.current_book(work).paragraphs())
    assert paragraph.translation_text == "[Test synthétique] На рассвете море было тихим."
