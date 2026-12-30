"""Install pinned native tools for the local translation workflow."""

import argparse
import hashlib
import platform
import shlex
import shutil
import stat
import subprocess
import tarfile
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from zipfile import ZipFile

import yaml

from babel_quill.config import yaml_data
from babel_quill.native_tools import EPUBCHECK_JAR, EPUBCHECK_VERSION, TOOLS, epubcheck_command
from babel_quill.storage.local import WORKSPACE_DIRECTORY, Workspace, atomic_bytes
from babel_quill.translation.providers.llama_cpp import LlamaSettings
from babel_quill.translation.providers.llama_hardware import available_gpus
from babel_quill.translation.providers.llama_profiles import HY_MT3_1_8B, HY_MT3_7B, RUNTIME_BUILD
from babel_quill.translation.providers.llama_selection import AutoSettings

LOCAL = Path(WORKSPACE_DIRECTORY) / "local-translation"
REFERENCE_CONFIG = Path("roadmap/local-translation-model-selection/llama-auto.yaml")
EPUBCHECK_SHA256 = "6c07e68584b2e2ce2f89fe06e1246dfead3eb36b46b340e7d93524f29dcff6c5"
LLAMA_SHA256 = {
    "cpu": "59087e9af2e630a53bc41949c297b69a34d8c2b5aa6b60e1aa1fe11804d0a76b",
    "cuda": "894a5a682bf6dd95782b2f3225da8eb042ec99dc1d934b0d6d8ac1088a2b9ef9",
    "cudart": "55bdcd57443b431f9397a7256dc9d292ceb9b001e452405be0d72662bc948964",
}

PORTABLE_CPU_ASSETS = {
    ("Darwin", "arm64"): (
        "macos-arm64.tar.gz",
        "3eca6041c3a4e1a42c56136c34b88c55f5dc52028b8947f3e688548de1d7b1c9",
        "llama-server",
    ),
    ("Windows", "amd64"): (
        "win-cpu-x64.zip",
        "1c61e1b217253870cd32b1f8b066c8d9873776b30a3f26720f33468361dd78f8",
        "llama-server.exe",
    ),
}


def matches_sha256(path: Path, expected: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def report(message: str, progress: Callable[[str], None] | None = None) -> None:
    print(message, flush=True)
    if progress is not None:
        progress(message)


def translation_ready(config: Path) -> bool:
    """Check local files without hashing weights or launching subprocesses.

    Explicit LlamaSettings describe an externally managed server. Relative paths
    retain the application's working directory, including in frozen bundles.
    """
    try:
        data = yaml_data(config)
        if isinstance(data, dict) and data.get("mode") == "auto":
            auto = AutoSettings.model_validate(data)
            return auto.server_path.expanduser().is_file() and any(
                available_model(
                    auto.model_directory.expanduser() / profile.filename, profile.size_bytes
                )
                for profile in (HY_MT3_1_8B, HY_MT3_7B)
            )
        settings = LlamaSettings.model_validate(data)
        return available_model(settings.model_path.expanduser())
    except (OSError, ValueError, UnicodeError, yaml.YAMLError):
        return False


def available_model(path: Path, size: int | None = None) -> bool:
    try:
        info = path.stat()
    except OSError:
        return False
    return (
        stat.S_ISREG(info.st_mode) and info.st_size > 0 and (size is None or info.st_size == size)
    )


def validator_ready() -> bool:
    try:
        return epubcheck_command() is not None
    except (OSError, ValueError):
        return False


def desktop_ready(config: Path) -> bool:
    return translation_ready(config) and validator_ready()


def desktop_prerequisites(config: Path, *, prepare_translation: bool | None = None) -> list[str]:
    """Return only system blockers for automatic preparation, not missing assets."""
    if prepare_translation is None:
        prepare_translation = not translation_ready(config)
    needs_validator = not validator_ready()
    missing = []
    if (prepare_translation or needs_validator) and not shutil.which("curl"):
        missing.append("Installez curl et ajoutez-le au PATH, puis réessayez.")
    if needs_validator and not shutil.which("java"):
        missing.append("Installez java et ajoutez-le au PATH, puis réessayez.")
    if prepare_translation:
        system, machine = platform.system(), platform.machine().lower()
        if not (
            system == "Linux"
            and machine in {"x86_64", "amd64"}
            or (system, machine) in PORTABLE_CPU_ASSETS
        ):
            missing.append(f"Distribution llama.cpp indisponible pour {system} {machine}.")
    return missing


class InstallationCancelled(Exception):
    pass


def check_cancelled(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise InstallationCancelled


def prepare_desktop(
    progress: Callable[[str], None],
    *,
    config: Path | None = None,
    prepare_translation: bool | None = None,
    cancel: Event | None = None,
) -> Path:
    """Install off the UI process; propagate failures and report real progress."""
    target = LOCAL / "installed-auto.yaml"
    config = target if config is None else config
    if prepare_translation is None:
        prepare_translation = not translation_ready(config)
    if missing := desktop_prerequisites(config, prepare_translation=prepare_translation):
        raise ValueError("\n".join(missing))
    with Workspace(TOOLS / ".installation").locked():
        check_cancelled(cancel)
        if not prepare_translation and not translation_ready(config):
            raise ValueError(
                "Le profil de traduction n’est plus disponible. Vérifiez-le puis réessayez."
            )
        if not validator_ready():
            install_epubcheck(progress=progress, cancel=cancel)
        check_cancelled(cancel)
        if prepare_translation:
            install_translation("auto", "1.8b", progress=progress, cancel=cancel)
        check_cancelled(cancel)
    return target if prepare_translation else config


def run_download(
    command: list[str], progress: Callable[[str], None] | None, cancel: Event | None = None
) -> int:
    check_cancelled(cancel)
    if progress is None and cancel is None:
        result = subprocess.run(command, check=False)
        if result.returncode != 33:
            result.check_returncode()
        return result.returncode
    # Universal-newline decoding exposes curl's carriage-return progress updates.
    with subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, bufsize=1
    ) as process:
        done = Event()

        def watch_cancel(stop: Event) -> None:
            while not done.wait(0.1):
                if stop.is_set():
                    process.kill()
                    return

        watcher = Thread(target=watch_cancel, args=(cancel,)) if cancel is not None else None
        if watcher is not None:
            watcher.start()
        try:
            assert process.stderr is not None
            for line in process.stderr:
                if progress is not None and (message := line.strip()):
                    progress(message)
            code = process.wait()
        except BaseException:
            process.kill()
            raise
        finally:
            done.set()
            if watcher is not None:
                watcher.join()
    check_cancelled(cancel)
    if code not in (0, 33):
        raise subprocess.CalledProcessError(code, command)
    return code


def download(
    url: str,
    expected: str,
    target: Path,
    progress: Callable[[str], None] | None = None,
    *,
    cancel: Event | None = None,
) -> None:
    """Keep incomplete transfers separate and publish only verified files."""
    check_cancelled(cancel)
    if matches_sha256(target, expected):
        report(f"Fichier déjà vérifié · {target.name}", progress)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    if not matches_sha256(partial, expected):
        check_cancelled(cancel)
        report(f"Téléchargement · {target.name}", progress)
        command = [
            "curl",
            "--fail",
            "--location",
            "--retry",
            "2",
            "--connect-timeout",
            "20",
            "--speed-limit",
            "1",
            "--speed-time",
            "30",
            "--continue-at",
            "-",
            "--output",
            str(partial),
            url,
        ]
        code = run_download(command, progress, cancel)
        check_cancelled(cancel)
        if code == 33 and partial.is_file():
            partial.unlink()
            code = run_download(command, progress, cancel)
        if code:
            raise subprocess.CalledProcessError(code, command)
        report(f"Vérification SHA-256 · {target.name}", progress)
        verified = matches_sha256(partial, expected)
        check_cancelled(cancel)
        if not verified:
            partial.unlink()
            raise ValueError(
                f"Empreinte SHA-256 incorrecte pour {target.name}. Relancez l’installation."
            )
    check_cancelled(cancel)
    partial.replace(target)


def install_archive(
    url: str,
    expected: str,
    archive: Path,
    target: Path,
    folder: str,
    entry: str,
    progress: Callable[[str], None] | None = None,
    *,
    cancel: Event | None = None,
) -> None:
    check_cancelled(cancel)
    if (target / entry).is_file():
        return
    if target.exists():
        raise ValueError(f"Installation incomplète dans {target}. Déplacez ce dossier et relancez.")
    download(url, expected, archive, progress=progress, cancel=cancel)
    report(f"Extraction · {archive.name}", progress)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        unpacked = Path(temp) / "distribution"
        unpacked.mkdir()
        if archive.suffix == ".zip":
            with ZipFile(archive) as distribution:
                distribution.extractall(unpacked)
        else:
            with tarfile.open(archive, "r:gz") as distribution:
                distribution.extractall(unpacked, filter="data")
        payload = unpacked / folder
        if not (payload / entry).is_file():
            raise ValueError(f"{entry} introuvable dans {archive.name}")
        check_cancelled(cancel)
        payload.rename(target)


def write_launcher(path: Path, command: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        candidate = Path(temp) / path.name
        candidate.write_text("#!/bin/sh\nset -eu\n" + command, encoding="utf-8")
        candidate.chmod(0o755)
        candidate.replace(path)


def install_epubcheck(
    progress: Callable[[str], None] | None = None, *, cancel: Event | None = None
) -> None:
    report("Installation d’EPUBCheck", progress)
    if not (java := shutil.which("java")):
        raise ValueError("EPUBCheck nécessite Java. Ajoutez java au PATH.")
    jar = EPUBCHECK_JAR
    folder = jar.parent.name
    archive = TOOLS / f"{folder}.zip"
    install_archive(
        f"https://github.com/w3c/epubcheck/releases/download/v{EPUBCHECK_VERSION}/{archive.name}",
        EPUBCHECK_SHA256,
        archive,
        jar.parent,
        folder,
        jar.name,
        progress=progress,
        cancel=cancel,
    )
    if platform.system() != "Windows":
        launcher = TOOLS / "bin/epubcheck"
        write_launcher(launcher, f'exec java -jar {shlex.quote(str(jar.resolve()))} "$@"\n')
    version = subprocess.run(
        [java, "-jar", str(jar.resolve()), "--version"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if f"EPUBCheck v{EPUBCHECK_VERSION}" not in version.stdout + version.stderr:
        raise ValueError(f"Version EPUBCheck inattendue · {version.stdout}{version.stderr}")
    report(f"EPUBCheck {EPUBCHECK_VERSION} prêt", progress)


def install_llama(
    cuda: bool, progress: Callable[[str], None] | None = None, *, cancel: Event | None = None
) -> Path:
    backend = "CUDA 12.8" if cuda else "CPU"
    report(f"Installation de llama.cpp {RUNTIME_BUILD} · {backend}", progress)
    folder = f"llama-{RUNTIME_BUILD}"
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME_BUILD}"
    system, machine = platform.system(), platform.machine().lower()
    if system == "Linux" and machine in {"x86_64", "amd64"}:
        server = install_linux_llama(cuda, url, folder, progress=progress, cancel=cancel)
    elif not cuda and (asset := PORTABLE_CPU_ASSETS.get((system, machine))):
        suffix, sha256, entry = asset
        name = f"{folder}-bin-{suffix}"
        target = LOCAL / "runtime" / name.removesuffix(".tar.gz").removesuffix(".zip")
        install_archive(
            f"{url}/{name}",
            sha256,
            LOCAL / "downloads" / name,
            target,
            "." if suffix.endswith(".zip") else folder,
            entry,
            progress=progress,
            cancel=cancel,
        )
        server = target / entry
    else:
        raise ValueError(f"Distribution llama.cpp indisponible pour {system} {machine} · {backend}")

    version = subprocess.run(
        [server.resolve(), "--version"], check=True, capture_output=True, text=True, timeout=30
    )
    if f"build {RUNTIME_BUILD.removeprefix('b')}," not in version.stdout + version.stderr:
        raise ValueError(f"Build llama-server inattendu · {version.stdout}{version.stderr}")
    return server


def install_linux_llama(
    cuda: bool,
    url: str,
    folder: str,
    progress: Callable[[str], None] | None = None,
    *,
    cancel: Event | None = None,
) -> Path:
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
        progress=progress,
        cancel=cancel,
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
            progress=progress,
            cancel=cancel,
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
    return launcher


def install_translation(
    backend: str,
    model: str,
    progress: Callable[[str], None] | None = None,
    *,
    cancel: Event | None = None,
) -> None:
    cuda = backend == "auto" and platform.system() == "Linux" and bool(available_gpus())
    launcher = install_llama(cuda, progress=progress, cancel=cancel)
    config = (
        AutoSettings.model_validate(yaml_data(REFERENCE_CONFIG))
        if REFERENCE_CONFIG.is_file()
        else AutoSettings(server_path=launcher)
    )
    models = {
        "both": (HY_MT3_7B, HY_MT3_1_8B),
        "1.8b": (HY_MT3_1_8B,),
        "7b": (HY_MT3_7B,),
    }
    for profile in models[model]:
        download(
            profile.download_url,
            profile.sha256,
            config.model_directory / profile.filename,
            progress=progress,
            cancel=cancel,
        )
    check_cancelled(cancel)
    settings = config.model_copy(
        update={"server_path": launcher, "vram_limit_mib": config.vram_limit_mib if cuda else 0}
    )
    target = LOCAL / "installed-auto.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_bytes(
        target, yaml.safe_dump(settings.model_dump(mode="json"), sort_keys=False).encode("utf-8")
    )
    report(f"Profil de traduction prêt · {target}", progress)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="component", required=True)
    commands.add_parser("epubcheck")
    translation = commands.add_parser("translation")
    translation.add_argument("backend", choices=("auto", "cpu"))
    translation.add_argument("model", choices=("both", "1.8b", "7b"))
    args = parser.parse_args(argv)
    try:
        with Workspace(TOOLS / ".installation").locked():
            if args.component == "epubcheck":
                install_epubcheck()
            else:
                install_translation(args.backend, args.model)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        parser.exit(1, f"Installation interrompue · {error}\n")


if __name__ == "__main__":
    main()
