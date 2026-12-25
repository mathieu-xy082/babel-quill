import hashlib
import json
import os
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from threading import Event, Thread

import pytest
from fixtures.llama_server_stub import ThreadingLoopbackHTTPServer
from test_epub_import import source_epub

from babel_quill.gui.library import STATUS, Library, Status
from babel_quill.models.document import LanguagePair
from babel_quill.native_tools import epubcheck_command
from babel_quill.translation.providers.llama_cpp import LlamaSettings


def test_desktop_removes_a_paused_translation_and_allows_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    from babel_quill.gui.window import Window

    app = QApplication.instance() or QApplication([])
    library = Library(tmp_path / "bibliothèque")
    source = tmp_path / "livre fictif.txt"
    source.write_text("Ein fiktiver Text.", encoding="utf-8")
    pair = LanguagePair(source_language="de", target_language="fr")
    paused = library.add(source, "Premier ouvrage", "Premier livre", "Auteur fictif", pair, False)
    other = library.add(source, "Second ouvrage", "Second livre", "Auteur fictif", pair, False)
    work = library.work(paused.id)
    work.save(STATUS, Status(phase="paused", done=1, total=3))
    work.path("llama-checkpoints").mkdir()
    with library.workspace.locked(), pytest.raises(ValueError, match="Un autre processus"):
        library.remove(paused.id)

    window = Window(library, tmp_path / "local.yaml")
    try:
        window.show()
        assert window.selected_id() == paused.id
        assert window.remove.isVisible() and window.remove.isEnabled()

        def respond(role: QMessageBox.ButtonRole) -> None:
            dialog = app.activeModalWidget()
            assert isinstance(dialog, QMessageBox)
            next(button for button in dialog.buttons() if dialog.buttonRole(button) == role).click()

        QTimer.singleShot(0, lambda: respond(QMessageBox.ButtonRole.RejectRole))
        window.remove.click()
        assert window.selected_id() == paused.id and work.root.is_dir()

        QTimer.singleShot(0, lambda: respond(QMessageBox.ButtonRole.DestructiveRole))
        window.remove.click()
        assert window.items.count() == 1
        assert window.selected_id() == other.id
        assert not work.root.exists()
        assert list(library.workspace.root.glob(".deleted-*")) == []
        assert source.read_text(encoding="utf-8") == "Ein fiktiver Text."

        restarted = library.add(
            source, "Premier ouvrage", "Premier livre", "Auteur fictif", pair, False
        )
        window.refresh(restarted.id)
        assert restarted.id != paused.id
        assert window.action.text() == "Traduire"
        assert library.status(restarted.id) == Status()
    finally:
        window.close()


@pytest.mark.skipif(epubcheck_command() is None, reason="EPUBCheck requis pour le scénario")
def test_desktop_stops_and_resumes_after_reopening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QPushButton

    from babel_quill.gui.window import AddBook, Window

    if packaged_worker := os.getenv("BABEL_QUILL_TEST_WORKER"):
        monkeypatch.setattr("babel_quill.gui.window.worker_command", lambda: [packaged_worker])

    app = QApplication.instance() or QApplication([])

    def wait_until(condition: Callable[[], bool], timeout: float = 15) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            assert time.monotonic() < deadline, "La fenêtre n’atteint pas l’état attendu"
            app.processEvents()
            time.sleep(0.01)

    library = Library(tmp_path / "bibliothèque")
    source = tmp_path / "livre fictif.epub"
    source_epub(source)
    pair = LanguagePair(source_language="de", target_language="ja")
    second = library.add(source, "Second ouvrage", "Second book", "Auteur fictif", pair, False)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(source), ""))
    opened: list[Path] = []

    def open_url(url: QUrl) -> bool:
        opened.append(Path(url.toLocalFile()))
        return True

    monkeypatch.setattr(QDesktopServices, "openUrl", open_url)
    model = tmp_path / "fake.gguf"
    model.write_bytes(b"fictitious model")
    config = tmp_path / "test settings.yaml"
    calls = []
    first_request = Event()
    release = Event()

    class LlamaStub(BaseHTTPRequestHandler):
        def send_json(self, payload: dict) -> None:
            data = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            assert self.path == "/props"
            self.send_json(
                {
                    "build_info": settings.runtime_build + "-test",
                    "model_path": str(model),
                    "default_generation_settings": {"n_ctx": settings.context_tokens},
                }
            )

        def do_POST(self) -> None:
            assert self.path == "/v1/chat/completions"
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(payload["messages"][-1]["content"])
            if len(calls) == 1:
                first_request.set()
                assert release.wait(15)
            self.send_json(
                {
                    "model": settings.model,
                    "choices": [
                        {
                            "message": {"content": f"試訳 {len(calls)}。"},
                            "finish_reason": "stop",
                        }
                    ],
                }
            )

    with ThreadingLoopbackHTTPServer(("127.0.0.1", 0), LlamaStub) as server:
        settings = LlamaSettings(
            model_path=model,
            model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),
            port=server.server_address[1],
            timeout=20,
        )
        config.write_text(settings.model_dump_json(), encoding="utf-8")
        thread = Thread(target=server.serve_forever)
        thread.start()
        window = Window(library, config)
        reopened = None
        try:
            window.show()

            def fill_import() -> None:
                dialog = window.findChild(AddBook)
                dialog.title.setText("Der Leuchtturm")
                dialog.target_title.setText("灯台")
                dialog.source_language.setCurrentIndex(dialog.source_language.findData("de"))
                dialog.target_language.setCurrentIndex(dialog.target_language.findData("ja"))
                box = dialog.findChild(QDialogButtonBox)
                box.button(QDialogButtonBox.StandardButton.Ok).click()

            add = next(
                button
                for button in window.findChildren(QPushButton)
                if button.accessibleName() == "Ajouter un ouvrage"
            )
            QTimer.singleShot(0, fill_import)
            add.click()
            first, other = library.editions()
            assert first.source == source.resolve() and first.metadata.pair == pair
            assert other.id == second.id
            assert window.selected_id() == first.id
            assert window.languages.text() == "Allemand → Japonais"
            window.action.click()
            wait_until(first_request.is_set)
            window.items.setCurrentRow(1)
            assert window.selected_id() == second.id
            assert not window.action.isEnabled()
            assert not window.remove.isEnabled()
            window.items.setCurrentRow(0)
            assert window.action.text() == "Arrêter"
            assert not window.remove.isVisible()
            window.action.click()
            wait_until(lambda: window.worker.bytesToWrite() == 0)
            release.set()
            wait_until(lambda: window.active_id is None)
            assert window.state.text() == "En pause", window.message.text()
            assert library.status(first.id).done == 1
            assert len(calls) == 1
            assert not window.open_epub.isVisible()
            window.close()

            reopened = Window(Library(library.workspace.root), config)
            reopened.show()
            assert reopened.items.count() == 2
            assert reopened.action.text() == "Reprendre"
            reopened.action.click()
            wait_until(lambda: reopened.active_id is None, timeout=30)
            assert reopened.state.text() == "EPUB prêt", reopened.message.text()
            assert reopened.open_epub.isVisible()
            assert len(calls) == len(set(calls)) == 6
            output = library.output(first.id)
            assert output.is_file()
            assert library.status(first.id).done == library.status(first.id).total == 6
            reopened.open_epub.click()
            reopened.open_folder.click()
            assert opened == [output, output.parent]
        finally:
            release.set()
            for view in (window, reopened):
                if view is not None and view.active_id is not None:
                    view.stop()
                    view.worker.waitForFinished(25_000)
                if view is not None:
                    view.close()
            server.shutdown()
            thread.join()
