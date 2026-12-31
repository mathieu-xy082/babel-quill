from importlib.metadata import version
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
gui_source = str(root / "src/babel_quill/gui/__main__.py")
worker_source = str(root / "ci/desktop_worker.py")
analysis = Analysis(
    [gui_source, worker_source],
    pathex=[str(root / "src")],
    datas=(collect_data_files("babel_quill.export", includes=["templates/*"])
           + collect_data_files("babel_quill.contracts", includes=["data/*.json"])),
    excludes=["hypothesis", "mypy", "numpy", "pytest"],
)
modules = PYZ(analysis.pure)
hooks = [
    item for item in analysis.scripts if item[1] not in {gui_source, worker_source}
]


def executable(source, name, *, console):
    script = next(item for item in analysis.scripts if item[1] == source)
    return EXE(
        modules, [*hooks, script], [], name=name, exclude_binaries=True, console=console, upx=False,
    )


gui = executable(gui_source, "babel-quill", console=False)
worker = executable(worker_source, "babel-quill-worker", console=True)
distribution = COLLECT(gui, worker, analysis.binaries, analysis.datas, name="babel-quill", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(
        distribution, name="Babel Quill.app", bundle_identifier="org.babel-quill.desktop",
        version=version("babel-quill"),
    )
