import hashlib
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

from babel_quill import installation
from babel_quill.config import yaml_data
from babel_quill.native_tools import epubcheck_command
from babel_quill.storage.local import Workspace
from babel_quill.translation.providers.llama_cpp import LlamaSettings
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

    def install_llama(
        cuda: bool, progress: Callable[[str], None] | None = None, **kw: object
    ) -> Path:
        assert not cuda
        return launcher

    def download(
        url: str,
        expected: str,
        target: Path,
        progress: Callable[[str], None] | None = None,
        **kw: object,
    ) -> None:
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

    def download(
        url: str,
        expected: str,
        target: Path,
        progress: Callable[[str], None] | None = None,
        **kw: object,
    ) -> None:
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


@pytest.mark.parametrize("mode", ["auto", "explicit"])
def test_desktop_ready_checks_files_without_hashing_or_starting_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation.shutil, "which", lambda tool: f"/tools/{tool}")

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Readiness must not hash weights or start subprocesses")

    monkeypatch.setattr(installation, "matches_sha256", forbidden)
    monkeypatch.setattr(installation.subprocess, "run", forbidden)
    model = Path("models") / HY_MT3_1_8B.filename
    server = Path("runtime/llama-server")
    settings = (
        AutoSettings(server_path=server, model_directory=model.parent)
        if mode == "auto"
        else LlamaSettings(model_path=model, model_sha256="0" * 64)
    )
    config = Path("translation.yaml")
    config.write_text(yaml.safe_dump(settings.model_dump(mode="json")), encoding="utf-8")
    assert not installation.desktop_ready(config)
    model.parent.mkdir()
    model.write_bytes(b"incomplete")
    if mode == "auto":
        server.parent.mkdir()
        server.touch()
        monkeypatch.setattr(installation, "HY_MT3_1_8B", replace(HY_MT3_1_8B, size_bytes=16))
        assert not installation.desktop_ready(config)
        model.write_bytes(b"x" * 16)
    assert installation.desktop_ready(config)
    # A configured external server does not require the pinned local runtime.
    assert installation.desktop_prerequisites(config) == []
    monkeypatch.setattr(installation.shutil, "which", lambda tool: None)
    assert not installation.desktop_ready(config)
    jar = installation.EPUBCHECK_JAR
    jar.parent.mkdir(parents=True)
    jar.touch()
    assert not installation.desktop_ready(config)
    monkeypatch.setattr(
        installation.shutil, "which", lambda tool: "/tools/java" if tool == "java" else None
    )
    assert installation.desktop_ready(config)


@pytest.mark.parametrize("content", [None, "[", "null", "model: x", "mode: auto"])
def test_desktop_ready_tolerates_absent_or_invalid_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str | None
) -> None:
    monkeypatch.chdir(tmp_path)
    config = Path("translation.yaml")
    if content is not None:
        config.write_text(content, encoding="utf-8")
    assert not installation.desktop_ready(config)


@pytest.mark.parametrize(
    ("system", "machine", "supported"),
    [
        ("Linux", "x86_64", True),
        ("Linux", "aarch64", False),
        ("Darwin", "arm64", True),
        ("Darwin", "x86_64", False),
        ("Windows", "AMD64", True),
    ],
)
def test_desktop_prerequisites_only_reports_system_blockers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    system: str,
    machine: str,
    supported: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation.platform, "system", lambda: system)
    monkeypatch.setattr(installation.platform, "machine", lambda: machine)
    monkeypatch.setattr(installation.shutil, "which", lambda tool: f"/tools/{tool}")
    blockers = installation.desktop_prerequisites(Path("missing.yaml"))
    assert len(blockers) == (0 if supported else 1)
    if not supported:
        assert "llama.cpp" in blockers[0]
    monkeypatch.setattr(installation.shutil, "which", lambda tool: None)
    monkeypatch.setattr(installation, "epubcheck_command", lambda: None)
    blockers = installation.desktop_prerequisites(Path("missing.yaml"))
    assert any("curl" in message and "PATH" in message for message in blockers)
    assert any("java" in message and "PATH" in message for message in blockers)


@pytest.mark.parametrize("fail", [False, True])
def test_prepare_desktop_locks_and_installs_epubcheck_before_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation, "desktop_prerequisites", lambda config, **kw: [])
    monkeypatch.setattr(installation, "epubcheck_command", lambda: None)
    events: list[str] = []
    messages: list[str] = []

    @contextmanager
    def locked(workspace: Workspace) -> Iterator[None]:
        assert workspace.root == (installation.TOOLS / ".installation").resolve()
        events.append("lock")
        try:
            yield
        finally:
            events.append("unlock")

    def epubcheck(progress: Callable[[str], None], **kw: object) -> None:
        events.append("epubcheck")
        progress("EPUBCheck prêt")

    def translation(
        backend: str, model: str, progress: Callable[[str], None], **kw: object
    ) -> None:
        assert (backend, model) == ("auto", "1.8b")
        events.append("translation")
        if fail:
            raise ValueError("Relancez l’installation")
        progress("Modèle prêt")
        target = installation.LOCAL / "installed-auto.yaml"
        target.parent.mkdir(parents=True)
        target.write_text("prepared", encoding="utf-8")

    monkeypatch.setattr(Workspace, "locked", locked)
    monkeypatch.setattr(installation, "install_epubcheck", epubcheck)
    monkeypatch.setattr(installation, "install_translation", translation)
    if fail:
        with pytest.raises(ValueError, match="Relancez"):
            installation.prepare_desktop(messages.append)
    else:
        result = installation.prepare_desktop(messages.append)
        assert result == installation.LOCAL / "installed-auto.yaml"
        assert result.read_text(encoding="utf-8") == "prepared"
    assert events == ["lock", "epubcheck", "translation", "unlock"]
    assert messages == (["EPUBCheck prêt"] if fail else ["EPUBCheck prêt", "Modèle prêt"])


def test_prepare_desktop_rejects_missing_system_tools_before_installing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation.shutil, "which", lambda tool: None)
    with pytest.raises(ValueError, match="curl"):
        installation.prepare_desktop(lambda message: None)
    assert not installation.TOOLS.exists()


def test_prepare_desktop_adds_only_epubcheck_to_a_valid_custom_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    model = tmp_path / "custom.gguf"
    model.write_bytes(b"mock weights")
    config = tmp_path / "custom.yaml"
    original = LlamaSettings(model_path=model, model_sha256="0" * 64, port=8899).model_dump_json()
    config.write_text(original, encoding="utf-8")
    monkeypatch.setattr(installation.platform, "machine", lambda: "unsupported")
    monkeypatch.setattr(installation.shutil, "which", lambda tool: f"/tools/{tool}")
    monkeypatch.setattr(installation, "epubcheck_command", lambda: None)
    calls = []

    def install_epubcheck(progress: Callable[[str], None], **kw: object) -> None:
        calls.append("epubcheck")

    def unexpected_translation(*args: object, **kwargs: object) -> None:
        pytest.fail("A valid translation profile must not be replaced")

    monkeypatch.setattr(installation, "install_epubcheck", install_epubcheck)
    monkeypatch.setattr(installation, "install_translation", unexpected_translation)
    result = installation.prepare_desktop(lambda _: None, config=config, prepare_translation=False)
    assert result == config
    assert calls == ["epubcheck"]
    assert config.read_text(encoding="utf-8") == original
    assert not (installation.LOCAL / "installed-auto.yaml").exists()


@pytest.mark.parametrize("exit_code", [0, 7])
def test_download_callback_streams_process_progress_without_redirecting_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int
) -> None:
    target = tmp_path / "model.gguf"
    expected = hashlib.sha256(b"weights").hexdigest()
    original_popen = subprocess.Popen
    stdout = sys.stdout

    def fake_curl(command: list[str], **kwargs: object) -> subprocess.Popen[str]:
        partial = Path(command[command.index("--output") + 1])
        # A local subprocess exercises real streaming/newline handling; no network.
        script = (
            "import pathlib, sys; "
            f"pathlib.Path({str(partial)!r}).write_bytes(b'weights'); "
            "sys.stderr.write('25% 2 bytes\\r100% 7 bytes\\r'); sys.stderr.flush(); "
            f"sys.exit({exit_code})"
        )
        assert kwargs == {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.PIPE,
            "text": True,
            "bufsize": 1,
        }
        return original_popen(
            [sys.executable, "-c", script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    monkeypatch.setattr(installation.subprocess, "Popen", fake_curl)
    messages: list[str] = []
    if exit_code:
        with pytest.raises(subprocess.CalledProcessError) as error:
            installation.download("https://example.test/weights", expected, target, messages.append)
        assert error.value.returncode == exit_code
        assert not target.exists()
    else:
        installation.download("https://example.test/weights", expected, target, messages.append)
        assert target.read_bytes() == b"weights"
        assert any("Vérification SHA-256" in message for message in messages)
        installation.download("https://example.test/weights", expected, target, messages.append)
        assert "déjà vérifié" in messages[-1]
    assert "25% 2 bytes" in messages and "100% 7 bytes" in messages
    assert sys.stdout is stdout


def test_desktop_translation_without_repository_reference_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installation.platform, "system", lambda: "Darwin")
    assert not installation.REFERENCE_CONFIG.exists()
    messages: list[str] = []
    launcher = Path("runtime/llama-server")

    def install_llama(
        cuda: bool, progress: Callable[[str], None] | None = None, **kw: object
    ) -> Path:
        assert not cuda
        assert progress is not None
        progress("runtime")
        return launcher

    def download(
        url: str,
        expected: str,
        target: Path,
        progress: Callable[[str], None] | None = None,
        **kw: object,
    ) -> None:
        assert url == HY_MT3_1_8B.download_url
        assert expected == HY_MT3_1_8B.sha256
        assert target.name == HY_MT3_1_8B.filename
        assert progress is not None
        progress("weights")

    monkeypatch.setattr(installation, "install_llama", install_llama)
    monkeypatch.setattr(installation, "download", download)
    installation.install_translation("auto", "1.8b", messages.append)
    settings = AutoSettings.model_validate(yaml_data(installation.LOCAL / "installed-auto.yaml"))
    assert settings.server_path == launcher
    assert settings.vram_limit_mib == 0
    assert messages[:2] == ["runtime", "weights"]
    assert "Profil de traduction prêt" in messages[-1]


@pytest.mark.parametrize("valid", [False, True])
def test_download_callback_preserves_hash_verification_and_resume_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, valid: bool
) -> None:
    target = tmp_path / "model.gguf"
    target.write_bytes(b"old")
    partial = target.with_name("model.gguf.part")
    partial.write_bytes(b"incomplete")
    expected = hashlib.sha256(b"valid").hexdigest()
    calls: list[list[str]] = []

    def transfer(command: list[str], progress: Callable[[str], None] | None, cancel: object) -> int:
        assert command[command.index("--speed-limit") + 1] == "1"
        assert command[command.index("--speed-time") + 1] == "30"
        calls.append(command)
        assert progress is not None
        if len(calls) == 1:
            assert partial.read_bytes() == b"incomplete"
            return 33
        assert not partial.exists()
        partial.write_bytes(b"valid" if valid else b"corrupt")
        progress("100%")
        return 0

    monkeypatch.setattr(installation, "run_download", transfer)
    messages: list[str] = []
    if valid:
        installation.download("https://example.test/weights", expected, target, messages.append)
        assert target.read_bytes() == b"valid"
    else:
        with pytest.raises(ValueError, match="SHA-256"):
            installation.download("https://example.test/weights", expected, target, messages.append)
        assert target.read_bytes() == b"old"
    assert len(calls) == 2
    assert not partial.exists()
    assert "100%" in messages
