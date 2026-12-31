"""One local workspace and one immutable source selection per library entry."""

import re
from pathlib import Path
from shutil import rmtree
from typing import Literal
from uuid import uuid4

from babel_quill.models.document import Bibliography, LanguagePair, Model
from babel_quill.storage.local import Workspace
from babel_quill.translation.providers.hymt_languages import hymt_languages

EDITION = "edition.json"
STATUS = "desktop-status.json"
WORK_ID = re.compile(r"ouvrage-[0-9a-f]{32}")

type Phase = Literal["new", "running", "paused", "failed", "ready"]
REMOVABLE_PHASES = ("new", "paused", "failed")


class Edition(Model):
    source: Path
    metadata: Bibliography
    ocr: bool

    @property
    def id(self) -> str:
        return self.metadata.book_id


class Status(Model):
    phase: Phase = "new"
    done: int = 0
    total: int = 0
    profile: str = ""
    message: str = ""
    model_integrity_failed: bool = False


class Library:
    def __init__(self, path: Path) -> None:
        self.workspace = Workspace(path)

    def work(self, edition_id: str) -> Workspace:
        if WORK_ID.fullmatch(edition_id) is None:
            raise ValueError("Identifiant d’ouvrage invalide")
        path = self.workspace.path(edition_id)
        if not path.is_dir():
            raise ValueError("Ouvrage introuvable dans la bibliothèque")
        return Workspace(path)

    def add(
        self,
        source: Path,
        title: str,
        target_title: str,
        author: str,
        pair: LanguagePair,
        ocr: bool,
    ) -> Edition:
        hymt_languages(pair)
        source = source.resolve(strict=True)
        suffix = source.suffix.lower()
        if not source.is_file() or suffix not in {".epub", ".pdf", ".txt"}:
            raise ValueError("Choisir un fichier EPUB, PDF ou TXT")
        if ocr and suffix != ".pdf":
            raise ValueError("L’OCR est réservé aux PDF")
        metadata = Bibliography(
            book_id=f"ouvrage-{uuid4().hex}",
            source_title=title,
            target_title=target_title,
            author=author,
            source_language=pair.source_language,
            target_language=pair.target_language,
        )
        edition = Edition(source=source, metadata=metadata, ocr=ocr)
        work = Workspace(self.workspace.path(edition.id))
        work.save(EDITION, edition)
        return edition

    def remove(self, edition_id: str) -> None:
        with self.workspace.locked():
            work = self.work(edition_id)
            edition = work.read(EDITION, Edition)
            if self.status(edition_id).phase not in REMOVABLE_PHASES:
                raise ValueError("Seule une traduction inachevée et à l’arrêt peut être supprimée.")
            if edition.source.resolve().is_relative_to(work.root):
                raise ValueError("Le fichier source se trouve dans le dossier de la traduction.")

            # Keep a partially deleted workspace out of the library if cleanup fails.
            removed = self.workspace.path(f".deleted-{edition_id}-{uuid4().hex}")
            work.root.rename(removed)
            rmtree(removed)

    def editions(self) -> list[Edition]:
        editions = [
            self.work(path.name).read(EDITION, Edition)
            for path in self.workspace.root.iterdir()
            if WORK_ID.fullmatch(path.name) and not path.is_symlink() and (path / EDITION).is_file()
        ]
        return sorted(editions, key=lambda edition: edition.metadata.source_title.casefold())

    def output(self, edition_id: str) -> Path:
        return self.work(edition_id).path(f"{edition_id}.epub")

    def status(self, edition_id: str) -> Status:
        work = self.work(edition_id)
        status = work.read(STATUS, Status) if work.path(STATUS).exists() else Status()
        if status.phase == "ready" and not self.output(edition_id).is_file():
            return status.model_copy(
                update={"phase": "paused", "message": "EPUB absent. Reprendre pour l’exporter."}
            )
        return status
