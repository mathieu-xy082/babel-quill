import os
import subprocess
import sys
from pathlib import Path

import pytest

from babel_quill.storage.local import Workspace, atomic_bytes

TRY_LOCK = """
import sys
from pathlib import Path

import pytest

from babel_quill.storage.local import Workspace, atomic_bytes

try:
    with Workspace(Path(sys.argv[1])).locked():
        print("locked")
except ValueError as exc:
    sys.exit(str(exc))
"""


def test_workspace_lock_rejects_another_process_and_is_reusable(tmp_path: Path) -> None:
    work = Workspace(tmp_path / "Espace à reprendre")
    command = [sys.executable, "-c", TRY_LOCK, str(work.root)]
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with work.locked():
        busy = subprocess.run(
            command, capture_output=True, encoding="utf-8", timeout=10, env=environment
        )
        assert busy.returncode == 1
        assert "Un autre processus" in busy.stderr

    unlocked = subprocess.run(
        command, capture_output=True, encoding="utf-8", timeout=10, env=environment, check=True
    )
    assert unlocked.stdout.strip() == "locked"


def test_atomic_snapshot_retries_a_windows_sharing_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "book.json"
    target.write_bytes(b"previous")
    replace = Path.replace
    calls = []

    def replace_once(source: Path, dest: Path) -> Path:
        calls.append(dest)
        if len(calls) == 1:
            error = PermissionError("Sharing violation")
            error.winerror = 32
            assert dest.read_bytes() == b"previous"
            raise error
        return replace(source, dest)

    monkeypatch.setattr(Path, "replace", replace_once)
    atomic_bytes(target, b"new")
    assert calls == [target, target]
    assert target.read_bytes() == b"new"
