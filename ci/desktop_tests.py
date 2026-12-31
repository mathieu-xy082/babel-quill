"""Run the same desktop acceptance tests in containers and on native runners."""

import argparse
import os
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from PySide6.QtWidgets import QApplication

from babel_quill.native_tools import epubcheck_command
from babel_quill.translation.providers.llama_hardware import detect_hardware


def check_bundle(package: Path) -> None:
    if sys.platform == "darwin":
        bin_dir = package / "Babel Quill.app/Contents/MacOS"
    else:
        bin_dir = package / "babel-quill"
    extension = ".exe" if sys.platform == "win32" else ""
    gui = bin_dir / ("babel-quill" + extension)
    worker = bin_dir / ("babel-quill-worker" + extension)
    if not gui.is_file() or not worker.is_file():
        raise SystemExit(f"Desktop executables missing from {bin_dir}")

    with TemporaryDirectory(prefix="babel-quill-startup-") as directory:
        home = Path(directory) / "Données utilisateur"
        env = {**os.environ, "BABEL_QUILL_HOME": str(home)}
        env.pop("PYTHONHOME", None)
        env.pop("PYTHONPATH", None)
        subprocess.run(
            [str(gui), "--check-startup"], cwd=directory, env=env, check=True, timeout=30
        )
        if not (home / ".babel-quill-work" / "desktop").is_dir():
            raise SystemExit("Packaged startup did not initialize the desktop library")
    os.environ["BABEL_QUILL_TEST_WORKER"] = str(worker)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path)
    args = parser.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if args.package:
        check_bundle(args.package.resolve())
    app = QApplication([])
    if app.platformName() != "offscreen":
        raise SystemExit("Qt did not start in offscreen mode")
    if epubcheck_command() is None:
        raise SystemExit("EPUBCheck is required for desktop acceptance tests")
    memory = detect_hardware().ram_mib
    if memory <= 0:
        raise SystemExit("Available memory could not be detected")

    print(f"{platform.system()} {platform.machine()} · Qt offscreen · {memory} MiB RAM", flush=True)
    return int(
        pytest.main(
            [
                "-ra",
                "tests/end_to_end/test_desktop.py",
                "tests/end_to_end/test_desktop_setup.py",
                "tests/integration/test_llama_runtime.py",
                "tests/integration/test_workspace_lock.py",
            ]
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
