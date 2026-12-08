from pathlib import Path

import pytest

from babel_quill.config import Rules
from babel_quill.models.document import Bibliography, Book
from babel_quill.pipeline.workflow import build_book, clean_source, import_source
from babel_quill.storage.local import Workspace

SOURCE = "Пролог\n\n— Ёж идёт домой & ждёт.\n\nГлава 1\n\nМоре было тихим.\n"


@pytest.fixture
def work(tmp_path: Path) -> Workspace:
    return Workspace(tmp_path / "work")


@pytest.fixture
def metadata() -> Bibliography:
    return Bibliography(
        book_id="example", title_ru="Море", title_fr="La mer", author="Auteur fictif"
    )


@pytest.fixture
def prepared(tmp_path: Path, work: Workspace, metadata: Bibliography) -> Book:
    path = tmp_path / "sample.txt"
    path.write_text(SOURCE, encoding="utf-8")
    rules = Rules()
    import_source(work, path, rules, False)
    clean_source(work, rules)
    return build_book(work, metadata, rules)
