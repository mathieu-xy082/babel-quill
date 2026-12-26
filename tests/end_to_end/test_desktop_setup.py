import hashlib
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from babel_quill.gui.library import Library, Status
from babel_quill.models.document import LanguagePair
from babel_quill.translation.providers.llama_cpp import LlamaSettings


def test_desktop_prepares_local_tools_with_confirmation_and_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QProcess, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    from babel_quill.gui.window import Window

    app = QApplication.instance() or QApplication([])

    def wait_until(condition: Callable[[], bool]) -> None:
        deadline = time.monotonic() + 15
        while not condition():
            assert time.monotonic() < deadline, "État d’installation attendu absent"
            app.processEvents()
            time.sleep(0.01)

    monkeypatch.setattr("babel_quill.gui.setup.desktop_prerequisites", lambda _: [])
    monkeypatch.setattr("babel_quill.installation.epubcheck_command", lambda: ["epubcheck"])
    library = Library(tmp_path / "bibliothèque")
    source = tmp_path / "ouvrage.txt"
    source.write_text("Ein fiktiver Text.", encoding="utf-8")
    edition = library.add(
        source,
        "Ouvrage fictif",
        "Livre fictif",
        "Auteur fictif",
        LanguagePair(source_language="de", target_language="fr"),
        False,
    )
    config = tmp_path / "installed.yaml"
    missing = tmp_path / "missing.yaml"
    release = tmp_path / "release"
    stub = Path(__file__).parents[1] / "fixtures/installer_stub.py"
    fail = "fail"
    monkeypatch.setattr(
        "babel_quill.gui.setup.worker_command",
        lambda: [sys.executable, str(stub), str(config), str(release), fail],
    )
    window = Window(library, missing)

    def confirm(button: QMessageBox.StandardButton) -> None:
        def respond() -> None:
            dialog = app.activeModalWidget()
            assert isinstance(dialog, QMessageBox)
            assert dialog.defaultButton() == dialog.button(QMessageBox.StandardButton.Cancel)
            assert "1,35 Go" in dialog.text() and "EPUBCheck" in dialog.text()
            dialog.button(button).click()

        QTimer.singleShot(0, respond)

    try:
        window.show()
        assert window.setup.isVisible() and not window.action.isEnabled()
        assert "Hy‑MT3 1.8B" in window.setup.plan.text()
        confirm(QMessageBox.StandardButton.Cancel)
        window.setup.action.click()
        assert not window.setup.busy
        assert window.setup.process.state() == QProcess.ProcessState.NotRunning
        assert not config.exists()

        confirm(QMessageBox.StandardButton.Ok)
        window.setup.action.click()
        wait_until(lambda: "50 %" in window.setup.message.text())
        assert window.setup.busy and window.setup.progress.isVisible()
        assert not window.action.isEnabled() and not window.setup.action.isEnabled()
        assert window.selected_id() == edition.id
        release.touch()
        wait_until(lambda: not window.setup.busy)
        assert "Disque plein" in window.setup.message.text()
        assert "PATH" in window.setup.message.text()
        assert "réessayez" in window.setup.message.text()
        assert window.setup.action.isEnabled() and not window.action.isEnabled()

        fail = "success"
        model = tmp_path / "modèle fictif.gguf"
        model.write_bytes(b"fictitious model")
        config.write_text(
            LlamaSettings(
                model_path=model, model_sha256=hashlib.sha256(model.read_bytes()).hexdigest()
            ).model_dump_json(),
            encoding="utf-8",
        )
        confirm(QMessageBox.StandardButton.Ok)
        window.setup.action.click()
        wait_until(lambda: not window.setup.busy)
        assert window.setup.ready and not window.setup.isVisible()
        assert window.action.isEnabled() and window.action.text() == "Traduire"
        assert window.config == config and window.selected_id() == edition.id
        assert library.status(edition.id) == Status()
        assert source.read_text(encoding="utf-8") == "Ein fiktiver Text."
    finally:
        release.touch()
        window.setup.process.waitForFinished(15_000)
        app.processEvents()
        window.close()


def test_desktop_shows_system_blockers_without_starting_installation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QApplication

    from babel_quill.gui.window import Window

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        "babel_quill.gui.setup.desktop_prerequisites",
        lambda _: ["Installez java et ajoutez-le au PATH, puis réessayez."],
    )
    window = Window(Library(tmp_path / "bibliothèque"), tmp_path / "missing.yaml")
    try:
        window.show()
        app.processEvents()
        assert window.setup.isVisible()  # Also available before importing a book.
        assert "java" in window.setup.message.text()
        window.setup.action.click()
        assert not window.setup.busy
        assert window.setup.process.state() == QProcess.ProcessState.NotRunning
    finally:
        window.close()


@pytest.mark.parametrize("outcome", ["failed-start", "missing-profile", "crashed-worker"])
def test_desktop_does_not_accept_an_unsuccessful_installer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    from babel_quill.gui.window import Window

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("babel_quill.gui.setup.desktop_prerequisites", lambda _: [])
    command = (
        [str(tmp_path / "absent-worker")]
        if outcome == "failed-start"
        else [sys.executable, "-c", "pass"]
        if outcome == "missing-profile"
        else [sys.executable, "-c", "raise RuntimeError('Erreur fictive du worker')"]
    )
    monkeypatch.setattr("babel_quill.gui.setup.worker_command", lambda: command)
    window = Window(Library(tmp_path / "bibliothèque"), tmp_path / "missing.yaml")

    def confirm() -> None:
        dialog = app.activeModalWidget()
        assert isinstance(dialog, QMessageBox)
        dialog.button(QMessageBox.StandardButton.Ok).click()

    try:
        window.show()
        QTimer.singleShot(0, confirm)
        window.setup.action.click()
        deadline = time.monotonic() + 15
        while window.setup.busy:
            assert time.monotonic() < deadline
            app.processEvents()
            time.sleep(0.01)
        assert window.setup.isVisible() and not window.setup.ready
        assert window.setup.action.isEnabled() and not window.setup.progress.isVisible()
        assert "réessayez" in window.setup.message.text()
        if outcome == "missing-profile":
            assert "profil" in window.setup.message.text()
        if outcome == "crashed-worker":
            assert "Erreur fictive du worker" in window.setup.message.text()
    finally:
        window.setup.process.waitForFinished(15_000)
        app.processEvents()
        window.close()
