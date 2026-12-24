"""Durable atomic snapshots. One writer per workspace."""

import os
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import portalocker

from babel_quill.models.document import Model

WORKSPACE_DIRECTORY = ".babel-quill-work"
LEGACY_WORKSPACE_DIRECTORY = ".ruslit-work"


def atomic_bytes(path: Path, content: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            for attempt in range(6):
                try:
                    temp.replace(path)
                    break
                except PermissionError as error:
                    # Windows readers can briefly prevent replacement of an open snapshot.
                    if attempt == 5 or getattr(error, "winerror", None) not in (5, 32, 33):
                        raise
                    time.sleep(0.02)
        finally:
            temp.unlink(missing_ok=True)


class Workspace:
    def __init__(self, path: Path) -> None:
        self.root = path.expanduser().resolve()
        for parent in (self.root, *self.root.parents):
            marker = parent / ".git"
            if marker.is_file() or (marker / "HEAD").is_file():
                if self.root == parent or self.root.relative_to(parent).parts[0] not in (
                    WORKSPACE_DIRECTORY,
                    LEGACY_WORKSPACE_DIRECTORY,
                ):
                    raise ValueError(
                        "Dans un dépôt Git, utiliser .babel-quill-work/ pour les données"
                    )
                break
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def path(self, name: str) -> Path:
        path = self.root / name
        if path.name != name or path.is_symlink() or path.parent != self.root:
            raise ValueError("Chemin de travail invalide")
        return path

    @contextmanager
    def locked(self) -> Iterator[None]:
        with self.path(".lock").open("a+b") as handle:
            try:
                portalocker.lock(handle, portalocker.LOCK_EX | portalocker.LOCK_NB)
            except portalocker.AlreadyLocked as exc:
                raise ValueError("Un autre processus utilise cet espace de travail") from exc
            except portalocker.LockException as exc:
                raise ValueError(f"Impossible de verrouiller {self.root} · {exc}") from exc
            try:
                yield
            finally:
                portalocker.unlock(handle)

    def save(self, name: str, model: Model) -> None:
        atomic_bytes(self.path(name), (model.model_dump_json(indent=2) + "\n").encode("utf-8"))

    def read[T: Model](self, name: str, schema: type[T]) -> T:
        return schema.model_validate_json(self.path(name).read_bytes())
