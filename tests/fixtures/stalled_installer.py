"""Exercise the setup worker and real curl against a loopback test server."""

import hashlib
import sys
from pathlib import Path

from babel_quill.gui import worker
from babel_quill.installation import download
from babel_quill.storage.local import Workspace

url, target, lock, *arguments = sys.argv[1:]


def prepare(progress, *, cancel=None, **_):
    with Workspace(Path(lock)).locked():
        options = {"cancel": cancel} if cancel is not None else {}
        download(url, hashlib.sha256(b"expected").hexdigest(), Path(target), progress, **options)
    raise AssertionError("The stalled transfer should not complete")


worker.prepare_desktop = prepare
sys.argv = [sys.argv[0], *arguments]
raise SystemExit(worker.main())
