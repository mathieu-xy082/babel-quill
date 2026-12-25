"""Translate with the unpacked desktop worker and open the result in calibre."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from babel_quill.gui.library import Library
from babel_quill.gui.window import Window
from babel_quill.models.document import Book, LanguagePair
from babel_quill.pipeline.workflow import BOOK
from babel_quill.translation.providers.llama_profiles import HY_MT3_1_8B


def wait_for(condition: Callable[[], bool], seconds: int, failure: Callable[[], str]) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() >= deadline:
            raise RuntimeError(failure())
        QTest.qWait(20)


def reader_opened(settings: Path, epub: Path) -> bool:
    try:
        prefs = json.loads(settings.read_text(encoding="utf-8"))
    except (FileNotFoundError, PermissionError, json.JSONDecodeError):
        return False
    history = prefs.get("session_data", {}).get("standalone_recently_opened", [])
    return any(Path(entry["pathtoebook"]).resolve() == epub for entry in history)


def translate(worker: Path, home: Path) -> Path:
    source = home / "Le récit fictif.txt"
    source.write_text(
        "Am frühen Morgen entzündete Mira die Lampe am Fenster.\n\n"
        "Auf dem Weg zum Hafen sah sie zwei kleine Boote.\n\n"
        "Als sie nach Hause kam, stellte sie die Blumen auf den Tisch.\n",
        encoding="utf-8",
    )
    work = home / ".babel-quill-work"
    library = Library(work / "desktop")
    edition = library.add(
        source,
        "Der Weg zum Hafen",
        "Le chemin du port",
        "Babel Quill",
        LanguagePair(source_language="de", target_language="fr"),
        False,
    )
    window = Window(library, work / "local-translation" / "installed-auto.yaml")
    # Drive the normal window controls with the worker from the unpacked archive.
    from babel_quill.gui import window as desktop

    original_worker = desktop.worker_command
    desktop.worker_command = lambda: [str(worker)]
    try:
        window.show()
        window.action.click()
        wait_for(
            lambda: window.statuses[edition.id].done > 0 or window.active_id is None,
            180,
            lambda: window.message.text(),
        )
        if window.active_id is None:
            raise RuntimeError(f"Translation ended before the pause: {window.message.text()}")
        window.action.click()
        wait_for(lambda: window.active_id is None, 180, lambda: "Worker did not pause")
        paused = library.status(edition.id)
        if paused.phase != "paused" or not 0 < paused.done < paused.total:
            raise RuntimeError(f"Expected a partial translation before resuming: {paused}")
        print(f"Paused after {paused.done}/{paused.total} passages", flush=True)

        window.action.click()
        wait_for(lambda: window.active_id is None, 300, lambda: "Worker did not finish")
        status = library.status(edition.id)
        if status.phase != "ready" or status.done != status.total:
            raise RuntimeError(f"EPUB was not validated: {status}")
        book = library.work(edition.id).read(BOOK, Book)
        for paragraph in book.paragraphs():
            if paragraph.translatable:
                revision = paragraph.current
                if revision is None:
                    raise RuntimeError("Missing translation")
                metadata = revision.provider_metadata
                if (
                    metadata.model != HY_MT3_1_8B.alias
                    or metadata.configuration.get("model_sha256") != HY_MT3_1_8B.sha256
                    or metadata.configuration.get("backend") != "cpu"
                    or metadata.configuration.get("gpu_layers") != 0
                ):
                    raise RuntimeError(f"Unexpected inference runtime: {metadata}")
        print(
            f"{status.done} passages translated · {status.profile} · {status.message}", flush=True
        )
        return library.output(edition.id).resolve()
    finally:
        desktop.worker_command = original_worker
        if window.active_id is not None:
            window.stop()
            window.worker.waitForFinished(25_000)
        window.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=lambda p: Path(p).resolve())
    parser.add_argument("--work", type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()

    bundle = args.work / "Paquet décompressé"
    home = args.work / "Données utilisateur"
    home.mkdir(parents=True)
    if sys.platform == "win32":
        shutil.unpack_archive(args.archive, bundle)
        binaries = bundle / "babel-quill"
        gui = binaries / "babel-quill.exe"
        worker = binaries / "babel-quill-worker.exe"
        reader_config = Path(os.environ["APPDATA"]) / "calibre"
    else:
        shutil.unpack_archive(args.archive, bundle, filter="data")
        binaries = bundle / "Babel Quill.app/Contents/MacOS"
        gui = binaries / "babel-quill"
        worker = binaries / "babel-quill-worker"
        reader_config = Path.home() / "Library/Preferences/calibre"

    env = {**os.environ, "BABEL_QUILL_HOME": str(home)}
    for key in ("PYTHONHOME", "PYTHONPATH", "QT_QPA_PLATFORM"):
        env.pop(key, None)
    os.chdir(home)
    subprocess.run([str(worker), "--setup-tools"], env=env, check=True, timeout=600)
    subprocess.run([str(gui), "--check-startup"], env=env, check=True, timeout=60)

    app = QApplication([])
    print(f"Native Qt platform: {app.platformName()}", flush=True)
    epub = translate(worker, home)
    print("Opening the validated EPUB through the system association", flush=True)
    if sys.platform == "darwin":
        # Bound the Launch Services call on the CI runner independently of Qt.
        subprocess.run(["/usr/bin/open", str(epub)], check=True, timeout=30)
    elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(epub))):
        raise RuntimeError("Qt could not open the EPUB in the associated reader")
    settings = reader_config / "viewer-webengine.json"
    deadline = time.monotonic() + 90
    while not reader_opened(settings, epub):
        if time.monotonic() >= deadline:
            raise RuntimeError(f"calibre did not record opening {epub}")
        time.sleep(0.25)
    print(f"EPUB opened in calibre through the system association: {epub}", flush=True)


if __name__ == "__main__":
    main()
