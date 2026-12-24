"""Run the same desktop acceptance tests in containers and on native runners."""

import os
import platform

import pytest
from PySide6.QtWidgets import QApplication

from babel_quill.native_tools import epubcheck_command
from babel_quill.translation.providers.llama_hardware import detect_hardware


def main() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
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
                "tests/integration/test_llama_runtime.py",
                "tests/integration/test_workspace_lock.py",
            ]
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
