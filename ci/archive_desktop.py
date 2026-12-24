"""Archive a validation bundle with its build versions and checksum."""

import argparse
import hashlib
import json
import shutil
import sys
from importlib.metadata import version
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target", choices=("ubuntu-24.04-x64", "fedora-45-x64", "windows-x64", "macos-arm64")
    )
    parser.add_argument("--package", type=Path, default=Path("dist/native"))
    parser.add_argument("--output", type=Path, default=Path("dist/artifacts"))
    args = parser.parse_args()

    name = "Babel Quill.app" if sys.platform == "darwin" else "babel-quill"
    if not (args.package / name).is_dir():
        raise SystemExit(f"Desktop bundle missing from {args.package}")
    project_version = version("babel-quill")
    stem = f"babel-quill-{project_version}-{args.target}"
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = {
        "target": args.target,
        "project_version": project_version,
        "python": sys.version.split()[0],
        "qt_for_python": version("PySide6-Essentials"),
        "pyinstaller": version("PyInstaller"),
        "pdm_lock_sha256": hashlib.sha256(Path("pdm.lock").read_bytes()).hexdigest(),
    }
    (args.output / f"{stem}.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    # Keep POSIX symlinks and executable permissions intact inside the CI artifact.
    bundle_dir = args.package / name
    archive_format = "zip" if sys.platform == "win32" else "gztar"
    artifact = Path(
        shutil.make_archive(
            str(args.output / stem), archive_format, root_dir=args.package, base_dir=bundle_dir.name
        )
    )
    with artifact.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    artifact.with_name(artifact.name + ".sha256").write_text(
        f"{sha256}  {artifact.name}\n", encoding="ascii"
    )
    print(f"{artifact} · {artifact.stat().st_size / 1024**2:.1f} Mio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
