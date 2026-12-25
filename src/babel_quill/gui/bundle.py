"""Locate writable data and the worker executable in a desktop bundle."""

import os
import sys
from pathlib import Path


def enter_bundle_home() -> None:
    if not getattr(sys, "frozen", False):
        return

    from PySide6.QtCore import QCoreApplication, QStandardPaths

    QCoreApplication.setApplicationName("Babel Quill")
    directory = os.getenv("BABEL_QUILL_HOME") or QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation
    )
    if not directory:
        raise ValueError("Répertoire de données Babel Quill introuvable")
    home = Path(directory).expanduser().resolve()
    home.mkdir(parents=True, exist_ok=True)
    os.chdir(home)


def worker_command() -> list[str]:
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable)
        suffix = ".exe" if sys.platform == "win32" else ""
        return [str(executable.with_name("babel-quill-worker" + suffix))]
    return [sys.executable, "-m", "babel_quill.gui.worker"]


def prepare_external_tools() -> None:
    """Drop the bootloader library overrides before invoking system binaries."""
    private = Path(getattr(sys, "_MEIPASS"))
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetDllDirectoryW(None)
        os.environ["PATH"] = os.pathsep.join(
            entry for entry in os.get_exec_path() if not Path(entry).is_relative_to(private)
        )
    elif sys.platform == "linux":
        original = os.environ.get("LD_LIBRARY_PATH_ORIG", "")
        system_paths = [
            entry
            for entry in original.split(os.pathsep)
            if entry and not Path(entry).is_relative_to(private)
        ]
        if system_paths:
            os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(system_paths)
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)
