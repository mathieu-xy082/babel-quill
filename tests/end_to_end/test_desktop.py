import hashlib
import json
import shutil
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

import pytest

from babel_quill.gui.library import Library
from babel_quill.models.document import LanguagePair
from babel_quill.translation.providers.llama_cpp import LlamaSettings


@pytest.mark.skipif(shutil.which("epubcheck") is None, reason="EPUBCheck requis pour le scénario")
def test_desktop_stops_and_resumes_after_reopening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication

    from babel_quill.gui.window import Window

    app = QApplication.instance() or QApplication([])

    def wait_until(condition: Callable[[], bool], timeout: float = 15) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            assert time.monotonic() < deadline, "La fenêtre n’atteint pas l’état attendu"
            app.processEvents()
            time.sleep(0.01)

    library = Library(tmp_path / "bibliothèque")
    source = tmp_path / "livre fictif.txt"
    source.write_text("Der Wind wehte.\n\nDas Haus stand still.\n", encoding="utf-8")
    pair = LanguagePair(source_language="de", target_language="en")
    first = library.add(source, "Alphabet", "Alphabet", "Auteur fictif", pair, False)
    library.add(source, "Second ouvrage", "Second book", "Auteur fictif", pair, False)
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
                            "message": {"content": f"Translation {len(calls)}."},
                            "finish_reason": "stop",
                        }
                    ],
                }
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), LlamaStub) as server:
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
            assert window.selected_id() == first.id
            window.action.click()
            wait_until(first_request.is_set)
            window.items.setCurrentRow(1)
            assert window.title.text() == "Second ouvrage"
            assert not window.action.isEnabled()
            window.items.setCurrentRow(0)
            assert window.action.text() == "Arrêter"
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
            assert len(calls) == 2 and calls[0] != calls[1]
            assert library.output(first.id).is_file()
            assert library.status(first.id).done == library.status(first.id).total == 2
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
