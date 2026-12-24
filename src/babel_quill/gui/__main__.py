"""Launch the Babel Quill desktop prototype."""

import argparse
import sys
from pathlib import Path

from babel_quill.gui.library import Library
from babel_quill.storage.local import WORKSPACE_DIRECTORY


def main() -> int:
    work = Path(WORKSPACE_DIRECTORY)
    parser = argparse.ArgumentParser(description="Bibliothèque de traduction Babel Quill")
    parser.add_argument("--library", type=Path, default=work / "desktop")
    parser.add_argument(
        "--local-config", type=Path, default=work / "local-translation" / "installed-auto.yaml"
    )
    args = parser.parse_args()
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "Interface Qt indisponible. Exécutez pdm sync -G gui avec Python 3.12 à 3.14.",
            file=sys.stderr,
        )
        return 1

    from babel_quill.gui.window import Window

    app = QApplication([])
    try:
        window = Window(Library(args.library), args.local_config.expanduser().resolve())
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
