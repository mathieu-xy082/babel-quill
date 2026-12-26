"""Opens one workspace and reports progress as JSON lines on stdout."""

import argparse
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from threading import Event, Thread
from zipfile import BadZipFile

from babel_quill.config import Rules
from babel_quill.gui.library import EDITION, STATUS, Edition, Library, Status
from babel_quill.installation import prepare_desktop
from babel_quill.models.document import Book
from babel_quill.native_tools import epubcheck_command
from babel_quill.pipeline.application import load_local_settings, run_book
from babel_quill.translation.providers.llama_selection import AutoSettings


class StopRequested(Exception):
    pass


def emit(status: Status) -> None:
    print(status.model_dump_json(), flush=True)


def translate(library: Library, edition_id: str, config: Path, stop: Event) -> int:
    work = library.work(edition_id)
    with library.workspace.locked(), work.locked():
        edition = work.read(EDITION, Edition)
        status = library.status(edition_id).model_copy(
            update={"phase": "running", "message": "Préparation de l’ouvrage…"}
        )

        def check_stop() -> None:
            if stop.is_set():
                raise StopRequested

        def log(message: str) -> None:
            nonlocal status
            if message.startswith("Profil chargé · "):
                status = status.model_copy(
                    update={"profile": message.removeprefix("Profil chargé · ")}
                )
            else:
                status = status.model_copy(update={"message": message})
            emit(status)
            check_stop()

        def saved(book: Book) -> None:
            nonlocal status
            paragraphs = [paragraph for paragraph in book.paragraphs() if paragraph.translatable]
            done = sum(paragraph.translation_text is not None for paragraph in paragraphs)
            message = (
                "Export et validation de l’EPUB…"
                if done == len(paragraphs)
                else "Traduction en cours…"
            )
            status = status.model_copy(
                update={"done": done, "total": len(paragraphs), "message": message}
            )
            emit(status)
            check_stop()

        # If the process disappears, a fresh window can offer to resume the same workspace.
        work.save(STATUS, status.model_copy(update={"phase": "paused", "message": ""}))
        try:
            check_stop()
            if epubcheck_command() is None:
                raise ValueError("EPUBCheck est requis. Installez les outils Babel Quill.")
            settings = load_local_settings(config)
            profile = (
                "Sélection automatique Hy‑MT3"
                if isinstance(settings, AutoSettings)
                else settings.model
            )
            status = status.model_copy(update={"profile": profile})
            emit(status)
            run_book(
                work,
                Rules(),
                edition.source,
                edition.metadata,
                ocr=edition.ocr,
                local_config=settings,
                progress=log,
                on_local_saved=saved,
            )
        except StopRequested:
            status = status.model_copy(update={"phase": "paused", "message": ""})
        except (OSError, ValueError) as error:
            status = status.model_copy(update={"phase": "failed", "message": str(error)})
        else:
            status = status.model_copy(update={"phase": "ready", "message": "Validé par EPUBCheck"})
        work.save(STATUS, status)
        emit(status)
        return int(status.phase == "failed")


def prepare_tools() -> int:
    def progress(message: str) -> None:
        print(json.dumps({"installation_message": message}), flush=True)

    try:
        config = prepare_desktop(progress)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError, BadZipFile) as error:
        detail = str(error)
        if isinstance(error, subprocess.CalledProcessError) and isinstance(error.stderr, str):
            detail += "\n" + error.stderr.strip()
        progress(f"Installation interrompue · {detail}")
        print(detail, file=sys.stderr, flush=True)
        return 1
    print(json.dumps({"installation_config": str(config.resolve())}), flush=True)
    return 0


def main() -> int:
    if sys.argv[1:] == ["--prepare-local"]:
        return prepare_tools()
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("edition_id")
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    stop = Event()

    def watch_parent() -> None:
        # A stop byte and EOF both request a stop at a durable checkpoint.
        os.read(sys.stdin.fileno(), 1)
        stop.set()

    Thread(target=watch_parent, daemon=True).start()
    try:
        return translate(Library(args.library), args.edition_id, args.config, stop)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
