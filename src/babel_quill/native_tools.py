"""Resolve native tools shared by installation, CLI export and the desktop worker."""

import shutil
from pathlib import Path

from babel_quill.storage.local import WORKSPACE_DIRECTORY

TOOLS = Path(WORKSPACE_DIRECTORY) / "tools"
EPUBCHECK_VERSION = "5.3.0"
EPUBCHECK_JAR = TOOLS / f"epubcheck-{EPUBCHECK_VERSION}" / "epubcheck.jar"


def epubcheck_command() -> list[str] | None:
    if executable := shutil.which("epubcheck"):
        return [executable]
    if EPUBCHECK_JAR.is_file():
        if java := shutil.which("java"):
            return [java, "-jar", str(EPUBCHECK_JAR.resolve())]
        raise ValueError("EPUBCheck nécessite Java. Ajoutez java au PATH.")
    return None
