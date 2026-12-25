"""Console entry point shipped next to the windowed desktop application."""

import argparse
import io
import sys

from babel_quill import installation
from babel_quill.gui import worker
from babel_quill.gui.bundle import enter_bundle_home, prepare_external_tools


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    if getattr(sys, "frozen", False):
        prepare_external_tools()
    if sys.argv[1:2] != ["--setup-tools"]:
        return worker.main()

    parser = argparse.ArgumentParser(description="Installer les outils du paquet Babel Quill")
    parser.add_argument("--model", default="1.8b", choices=("1.8b", "7b", "both"))
    args = parser.parse_args(sys.argv[2:])
    enter_bundle_home()
    installation.main(["epubcheck"])
    installation.main(["translation", "cpu", args.model])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
