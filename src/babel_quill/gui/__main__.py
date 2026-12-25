"""Launch the Babel Quill desktop prototype."""

import argparse
import sys
from pathlib import Path

from babel_quill.gui.bundle import enter_bundle_home
from babel_quill.gui.library import Library
from babel_quill.storage.local import WORKSPACE_DIRECTORY


def main() -> int:
    work = Path(WORKSPACE_DIRECTORY)
    parser = argparse.ArgumentParser(description="Bibliothèque de traduction Babel Quill")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--local-config", type=Path)
    parser.add_argument("--check-startup", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    library = args.library.expanduser().resolve() if args.library else work / "desktop"
    config = (
        args.local_config.expanduser().resolve()
        if args.local_config
        else work / "local-translation" / "installed-auto.yaml"
    )
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication, QMessageBox
    except ImportError:
        print(
            "Interface Qt indisponible. Exécutez pdm sync -G gui avec Python 3.12 à 3.14.",
            file=sys.stderr,
        )
        return 1

    from babel_quill.gui.window import Window

    app = QApplication([])
    try:
        enter_bundle_home()
        window = Window(Library(library), config.resolve())
    except (OSError, ValueError) as error:
        if getattr(sys, "frozen", False) and not args.check_startup:
            QMessageBox.critical(None, "Démarrage impossible", str(error))
        else:
            print(str(error), file=sys.stderr)
        return 1
    window.show()
    if args.check_startup:
        QTimer.singleShot(0, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
