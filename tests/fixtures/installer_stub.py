"""Exercise the real preparation worker with a tiny, offline installer."""

import sys
import time
from pathlib import Path

from babel_quill.gui import worker

config, release, fail = sys.argv[1:4]


def prepare(progress, **_):
    progress("Téléchargement · modèle fictif.gguf · 50 %")
    deadline = time.monotonic() + 15
    while not Path(release).is_file():
        if time.monotonic() > deadline:
            raise ValueError("Le test n’a pas libéré l’installateur simulé.")
        time.sleep(0.01)
    if fail == "fail":
        raise OSError("Disque plein · exemple fictif")
    return Path(config)


worker.prepare_desktop = prepare
sys.argv = [sys.argv[0], "--prepare-local"]
raise SystemExit(worker.main())
