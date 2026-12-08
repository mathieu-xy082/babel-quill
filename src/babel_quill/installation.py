"""Install the pinned native tools used by the Ubuntu setup script."""

import argparse
import hashlib
import shlex
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import yaml

from babel_quill.config import yaml_data
from babel_quill.storage.local import atomic_bytes
from babel_quill.translation.providers.llama_hardware import available_gpus
from babel_quill.translation.providers.llama_profiles import HY_MT3_1_8B, HY_MT3_7B, RUNTIME_BUILD
from babel_quill.translation.providers.llama_selection import AutoSettings

TOOLS = Path(".babel-quill-work/tools")
LOCAL = Path(".babel-quill-work/local-translation")
REFERENCE_CONFIG = Path("roadmap/local-translation-model-selection/llama-auto.yaml")
EPUBCHECK_VERSION = "5.3.0"
EPUBCHECK_SHA256 = "6c07e68584b2e2ce2f89fe06e1246dfead3eb36b46b340e7d93524f29dcff6c5"
LLAMA_SHA256 = {
    "cpu": "59087e9af2e630a53bc41949c297b69a34d8c2b5aa6b60e1aa1fe11804d0a76b",
    "cuda": "894a5a682bf6dd95782b2f3225da8eb042ec99dc1d934b0d6d8ac1088a2b9ef9",
    "cudart": "55bdcd57443b431f9397a7256dc9d292ceb9b001e452405be0d72662bc948964",
}


def matches_sha256(path: Path, expected: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def download(url: str, expected: str, target: Path) -> None:
    """Keep incomplete transfers separate and publish only verified files."""
    if matches_sha256(target, expected):
        print(f"Fichier déjà vérifié · {target.name}", flush=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    if not matches_sha256(partial, expected):
        print(f"Téléchargement · {target.name}", flush=True)
        command = [
            "curl",
            "--fail",
            "--location",
            "--retry",
            "2",
            "--connect-timeout",
            "20",
            "--continue-at",
            "-",
            "--output",
            str(partial),
            url,
        ]
        result = subprocess.run(command, check=False)
        if result.returncode == 33 and partial.is_file():
            partial.unlink()
            result = subprocess.run(command, check=False)
        result.check_returncode()
        if not matches_sha256(partial, expected):
            partial.unlink()
            raise ValueError(
                f"Empreinte SHA-256 incorrecte pour {target.name}. Relancez l’installation."
            )
    partial.replace(target)


def install_archive(
    url: str, expected: str, archive: Path, target: Path, folder: str, entry: str
) -> None:
    if (target / entry).is_file():
        return
    if target.exists():
        raise ValueError(f"Installation incomplète dans {target}. Déplacez ce dossier et relancez.")
    download(url, expected, archive)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        if archive.suffix == ".zip":
            with ZipFile(archive) as distribution:
                distribution.extractall(temp)
        else:
            with tarfile.open(archive, "r:gz") as distribution:
                distribution.extractall(temp, filter="data")
        payload = Path(temp) / folder
        if not (payload / entry).is_file():
            raise ValueError(f"{entry} introuvable dans {archive.name}")
        payload.rename(target)


def write_launcher(path: Path, command: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        candidate = Path(temp) / path.name
        candidate.write_text("#!/bin/sh\nset -eu\n" + command, encoding="utf-8")
        candidate.chmod(0o755)
        candidate.replace(path)


def install_epubcheck() -> None:
    print("Installation d’EPUBCheck", flush=True)
    folder = f"epubcheck-{EPUBCHECK_VERSION}"
    archive = TOOLS / f"{folder}.zip"
    jar = TOOLS / folder / "epubcheck.jar"
    install_archive(
        f"https://github.com/w3c/epubcheck/releases/download/v{EPUBCHECK_VERSION}/{archive.name}",
        EPUBCHECK_SHA256,
        archive,
        jar.parent,
        folder,
        jar.name,
    )
    launcher = TOOLS / "bin/epubcheck"
    write_launcher(launcher, f'exec java -jar {shlex.quote(str(jar.resolve()))} "$@"\n')
    version = subprocess.run(
        [launcher, "--version"], check=True, capture_output=True, text=True, timeout=30
    )
    if f"EPUBCheck v{EPUBCHECK_VERSION}" not in version.stdout + version.stderr:
        raise ValueError(f"Version EPUBCheck inattendue · {version.stdout}{version.stderr}")
    print(f"EPUBCheck {EPUBCHECK_VERSION} prêt")


def install_llama(cuda: bool) -> Path:
    backend = "CUDA 12.8" if cuda else "CPU"
    print(f"Installation de llama.cpp {RUNTIME_BUILD} · {backend}", flush=True)
    folder = f"llama-{RUNTIME_BUILD}"
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME_BUILD}"
    runtime = LOCAL / "runtime"
    downloads = LOCAL / "downloads"
    platform = "ubuntu-cuda-12.8-x64" if cuda else "ubuntu-x64"
    archive = f"{folder}-bin-{platform}.tar.gz"
    target = runtime / (folder if cuda else f"{folder}-cpu")
    install_archive(
        f"{url}/{archive}",
        LLAMA_SHA256["cuda" if cuda else "cpu"],
        downloads / archive,
        target,
        folder,
        "llama-server",
    )
    library_paths = [target.resolve()]
    if cuda:
        libraries = f"cudart-{archive.removesuffix('.tar.gz')}"
        install_archive(
            f"{url}/{libraries}.tar.gz",
            LLAMA_SHA256["cudart"],
            downloads / f"{libraries}.tar.gz",
            runtime / libraries,
            libraries,
            "libcudart.so.12",
        )
        library_paths.append((runtime / libraries).resolve())
    paths = shlex.quote(":".join(map(str, library_paths)))
    server = shlex.quote(str((target / "llama-server").resolve()))
    launcher = TOOLS / "bin" / ("llama-server-cuda" if cuda else "llama-server-cpu")
    write_launcher(
        launcher,
        f'export LD_LIBRARY_PATH={paths}${{LD_LIBRARY_PATH:+:"$LD_LIBRARY_PATH"}}\n'
        f'exec {server} "$@"\n',
    )
    version = subprocess.run(
        [launcher, "--version"], check=True, capture_output=True, text=True, timeout=30
    )
    if f"build {RUNTIME_BUILD.removeprefix('b')}," not in version.stdout + version.stderr:
        raise ValueError(f"Build llama-server inattendu · {version.stdout}{version.stderr}")
    return launcher


def install_translation(backend: str, model: str) -> None:
    cuda = backend == "auto" and bool(available_gpus())
    launcher = install_llama(cuda)
    config = AutoSettings.model_validate(yaml_data(REFERENCE_CONFIG))
    models = {
        "both": (HY_MT3_7B, HY_MT3_1_8B),
        "1.8b": (HY_MT3_1_8B,),
        "7b": (HY_MT3_7B,),
    }
    for profile in models[model]:
        download(profile.download_url, profile.sha256, config.model_directory / profile.filename)
    settings = config.model_copy(
        update={"server_path": launcher, "vram_limit_mib": config.vram_limit_mib if cuda else 0}
    )
    target = LOCAL / "installed-auto.yaml"
    atomic_bytes(
        target, yaml.safe_dump(settings.model_dump(mode="json"), sort_keys=False).encode("utf-8")
    )
    print(f"Profil de traduction prêt · {target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="component", required=True)
    commands.add_parser("epubcheck")
    translation = commands.add_parser("translation")
    translation.add_argument("backend", choices=("auto", "cpu"))
    translation.add_argument("model", choices=("both", "1.8b", "7b"))
    args = parser.parse_args()
    try:
        if args.component == "epubcheck":
            install_epubcheck()
        else:
            install_translation(args.backend, args.model)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        parser.exit(1, f"Installation interrompue · {error}\n")


if __name__ == "__main__":
    main()
