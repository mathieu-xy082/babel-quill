import hashlib
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest

from babel_quill import installation
from babel_quill.config import yaml_data
from babel_quill.native_tools import epubcheck_command
from babel_quill.storage.local import Workspace
from babel_quill.translation.providers.llama_profiles import HY_MT3_1_8B
from babel_quill.translation.providers.llama_selection import AutoSettings


@pytest.mark.skipif(sys.platform != "linux", reason="Installateur shell réservé à Ubuntu")
@pytest.mark.parametrize("existing_workspace", [False, True])
def test_installer_preserves_legacy_workspace(tmp_path: Path, existing_workspace: bool) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(Path("scripts/install.sh"), scripts / "install.sh")
    for helper in ("install-system.sh", "install-python.sh"):
        (scripts / helper).write_text("exit 0\n", encoding="utf-8")
    (tmp_path / ".git").touch()
    legacy = tmp_path / ".ruslit-work"
    legacy.mkdir()
    original = legacy / "book.json"
    original.write_bytes(b"existing data")
    current = tmp_path / ".babel-quill-work"
    if existing_workspace:
        current.mkdir()

    for _ in range(2):
        subprocess.run(["bash", scripts / "install.sh", "--demo"], cwd=tmp_path, check=True)

    assert original.read_bytes() == b"existing data"
    assert current.is_symlink() is not existing_workspace
    expected_root = current if existing_workspace else legacy
    assert Workspace(current).root == expected_root.resolve()


def test_installation_rejects_bad_download_and_reuses_verified_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "model.gguf"
    target.write_bytes(b"fichier precedent")
    expected = hashlib.sha256(b"poids valides").hexdigest()
    payloads = iter((b"poids invalides", b"poids valides"))
    calls = []

    def fake_curl(command: list[str], *, check: bool) -> subprocess.CompletedProcess[str]:
        partial = Path(command[command.index("--output") + 1])
        calls.append(partial)
        partial.write_bytes(next(payloads))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(installation.subprocess, "run", fake_curl)
    with pytest.raises(ValueError, match="SHA-256"):
        installation.download("https://example.test/model.gguf", expected, target)
    assert target.read_bytes() == b"fichier precedent"
    assert not calls[0].exists()

    installation.download("https://example.test/model.gguf", expected, target)
    installation.download("https://example.test/model.gguf", expected, target)
    assert target.read_bytes() == b"poids valides"
    assert len(calls) == 2
    assert not calls[1].exists()


def test_installation_writes_cpu_profile_with_selected_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference = installation.REFERENCE_CONFIG.resolve()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation, "REFERENCE_CONFIG", reference)
    installation.LOCAL.mkdir(parents=True)
    launcher = installation.TOOLS / "bin/llama-server-cpu"
    downloads = []

    def install_llama(cuda: bool) -> Path:
        assert not cuda
        return launcher

    def download(url: str, expected: str, target: Path) -> None:
        downloads.append((url, expected, target))

    monkeypatch.setattr(installation, "install_llama", install_llama)
    monkeypatch.setattr(installation, "download", download)
    installation.install_translation("cpu", "1.8b")

    installed = AutoSettings.model_validate(yaml_data(installation.LOCAL / "installed-auto.yaml"))
    assert installed.server_path == launcher
    assert installed.vram_limit_mib == 0
    assert downloads == [
        (
            HY_MT3_1_8B.download_url,
            HY_MT3_1_8B.sha256,
            installed.model_directory / HY_MT3_1_8B.filename,
        )
    ]


@pytest.mark.parametrize(
    ("system", "machine", "entry", "library"),
    [
        ("Darwin", "arm64", "llama-server", "libllama.dylib"),
        ("Windows", "AMD64", "llama-server.exe", "llama.dll"),
    ],
)
def test_portable_installer_keeps_server_and_libraries_together(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    system: str,
    machine: str,
    entry: str,
    library: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation.platform, "system", lambda: system)
    monkeypatch.setattr(installation.platform, "machine", lambda: machine)
    fake = tmp_path / "fixture"
    fake.mkdir()
    (fake / entry).write_bytes(b"server")
    (fake / library).write_bytes(b"library")
    calls = []

    def download(url: str, expected: str, target: Path) -> None:
        calls.append(url)
        assert f"/{installation.RUNTIME_BUILD}/" in url
        assert len(expected) == 64
        target.parent.mkdir(parents=True, exist_ok=True)
        if system == "Darwin":
            assert target.name.endswith("-macos-arm64.tar.gz")
            with tarfile.open(target, "w:gz") as archive:
                archive.add(fake, arcname=f"llama-{installation.RUNTIME_BUILD}")
        else:
            assert target.name.endswith("-win-cpu-x64.zip")
            with ZipFile(target, "w") as archive:
                for file in fake.iterdir():
                    archive.write(file, file.name)

    def verify(command: list[Path | str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        server, option = command
        assert option == "--version" and Path(server).name == entry
        assert Path(server).read_bytes() == b"server"
        assert Path(server).with_name(library).read_bytes() == b"library"
        return subprocess.CompletedProcess(
            command, 0, stdout=f"build {installation.RUNTIME_BUILD[1:]},", stderr=""
        )

    monkeypatch.setattr(installation, "download", download)
    monkeypatch.setattr(installation.subprocess, "run", verify)
    server = installation.install_llama(False)
    assert installation.install_llama(False) == server
    assert len(calls) == 1


def test_epubcheck_can_run_through_java_without_a_shell_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    jar = installation.EPUBCHECK_JAR.resolve()
    jar.parent.mkdir(parents=True)
    jar.touch()
    java = tmp_path / "Outils Java" / "java.exe"
    monkeypatch.setattr(
        installation.shutil, "which", lambda executable: str(java) if executable == "java" else None
    )

    assert epubcheck_command() == [str(java), "-jar", str(jar)]
