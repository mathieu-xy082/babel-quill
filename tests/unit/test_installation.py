import hashlib
import subprocess
from pathlib import Path

import pytest

from ruslit import installation
from ruslit.config import yaml_data
from ruslit.translation.providers.llama_profiles import HY_MT3_1_8B
from ruslit.translation.providers.llama_selection import AutoSettings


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
