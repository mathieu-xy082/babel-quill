import hashlib
import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.providers import llama_hardware, llama_runtime, llama_selection
from babel_quill.translation.providers.llama_cpp import LlamaCppClient, LlamaSettings
from babel_quill.translation.providers.llama_hardware import GPU, MIB, Hardware, available_ram
from babel_quill.translation.providers.llama_selection import AutoSettings, Candidate, select


@pytest.fixture
def auto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AutoSettings:
    settings = AutoSettings(server_path=tmp_path / "fake-server", model_directory=tmp_path)
    settings.server_path.touch()
    settings.server_path.chmod(0o700)
    presets = []
    for model, placements in llama_selection.PLACEMENTS:
        weights = model.filename.encode()
        (tmp_path / model.filename).write_bytes(weights)
        fake = replace(model, size_bytes=len(weights), sha256=hashlib.sha256(weights).hexdigest())
        presets.append((fake, placements))
    monkeypatch.setattr(llama_selection, "PLACEMENTS", presets)
    return settings


@pytest.mark.parametrize(
    ("ram", "vram", "model", "layers"),
    [
        (7000, 3000, "7b", 11),
        (6500, 2300, "7b", 8),
        (7000, None, "7b", 0),
        (3000, 2600, "1.8b", "all"),
        (3000, None, "1.8b", 0),
    ],
)
def test_chooses_profile_from_resources(
    auto: AutoSettings, ram: int, vram: int | None, model: str, layers: int | str
) -> None:
    gpus = (GPU("GPU-test", vram),) if vram is not None else ()
    result = select(auto, Hardware(ram, gpus))
    assert result.candidates[0].model.alias == f"hy-mt3-{model}-q4-k-m"
    assert result.candidates[0].placement.layers == layers


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_portable_cpu_uses_available_memory(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setattr(llama_hardware.sys, "platform", platform)
    monkeypatch.setattr(
        llama_hardware.psutil, "virtual_memory", lambda: SimpleNamespace(available=7900 * MIB)
    )
    assert llama_hardware.detect_hardware() == Hardware(7900)


def test_checks_cgroup_parents(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "meminfo").write_text("MemAvailable: 8192000 kB\n")
    (proc / "self/cgroup").write_text("0::/services/book\n")
    root = tmp_path / "cg"
    (root / "services/book").mkdir(parents=True)
    (root / "services/book/memory.current").write_text("104857600")
    (root / "services/book/memory.max").write_text("max")
    (root / "services/memory.current").write_text("1073741824")
    (root / "services/memory.high").write_text("3221225472")
    assert available_ram(proc, root) == 2048


def test_gpu_probe_keeps_visible_device_and_ignores_invalid_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = "0, GPU-larger, 5000\n1, GPU-visible, 2800\n2, GPU-broken, [N/A]\n"
    monkeypatch.setattr(
        llama_hardware.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, stdout=data),
    )
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "GPU-vis,GPU-broken")
    assert llama_hardware.available_gpus() == (GPU("GPU-visible", 2800),)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "-1")
    assert not llama_hardware.available_gpus()


def test_preview_tolerates_missing_weight_without_starting_server(
    auto: AutoSettings, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    (auto.model_directory / llama_selection.HY_MT3_7B.filename).unlink()
    config = work.path("local.yaml")
    config.write_text(auto.model_dump_json())
    monkeypatch.setattr("babel_quill.pipeline.application.detect_hardware", lambda: Hardware(7000))
    result = CliRunner().invoke(
        app, ["--workspace", str(work.root), "translate-local", str(config), "--dry-run"]
    )
    assert result.exit_code == 0, result.exception
    assert "poids absents" in result.stdout
    assert "Profil prévu · hy-mt3-1.8b-q4-k-m" in result.stdout
    assert not work.path(workflow.BOOK).exists()


@pytest.mark.parametrize("corrupted", [False, True])
def test_falls_back_before_inference(
    auto: AutoSettings, monkeypatch: pytest.MonkeyPatch, corrupted: bool
) -> None:
    monkeypatch.setattr(llama_runtime, "detect_hardware", lambda: Hardware(7000))
    monkeypatch.setattr(llama_runtime, "local_port", lambda: 8088)
    launched = []
    if corrupted:
        path = auto.model_directory / llama_selection.HY_MT3_7B.filename
        path.write_bytes(b"X" * path.stat().st_size)

    @contextmanager
    def launch(
        auto: AutoSettings, settings: LlamaSettings, candidate: Candidate
    ) -> Iterator[LlamaSettings]:
        launched.append(settings.model)
        if settings.model == llama_selection.HY_MT3_7B.alias:
            raise ValueError("Échec du chargement simulé")
        yield settings

    monkeypatch.setattr(llama_runtime, "launch", launch)
    report: list[str] = []
    with llama_runtime.managed_client(auto, report.append) as provider:
        assert provider.model == llama_selection.HY_MT3_1_8B.alias
    assert launched == (
        [llama_selection.HY_MT3_1_8B.alias]
        if corrupted
        else [llama_selection.HY_MT3_7B.alias, llama_selection.HY_MT3_1_8B.alias]
    )
    assert any(("SHA" if corrupted else "Échec du chargement simulé") in line for line in report)


def test_inference_failure_releases_current_server_without_switching(
    auto: AutoSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llama_runtime, "detect_hardware", lambda: Hardware(7000))
    monkeypatch.setattr(llama_runtime, "local_port", lambda: 8088)
    events = []

    @contextmanager
    def launch(
        auto: AutoSettings, settings: LlamaSettings, candidate: Candidate
    ) -> Iterator[LlamaSettings]:
        events.append(("start", settings.model))
        try:
            yield settings
        finally:
            events.append(("stop", settings.model))

    monkeypatch.setattr(llama_runtime, "launch", launch)
    with (
        pytest.raises(ValueError, match="Génération interrompue"),
        llama_runtime.managed_client(auto, lambda message: None),
    ):
        raise ValueError("Génération interrompue")
    alias = llama_selection.HY_MT3_7B.alias
    assert events == [("start", alias), ("stop", alias)]


def test_run_uses_auto_and_records_profile(
    auto: AutoSettings, tmp_path: Path, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llama_runtime, "detect_hardware", lambda: Hardware(3000))
    monkeypatch.setattr(llama_runtime, "local_port", lambda: 8088)
    config = work.path("local.yaml")
    config.write_text(auto.model_dump_json())
    source = tmp_path / "source.txt"
    source.write_text("Море сегодня было очень тихим.", encoding="utf-8")
    metadata = tmp_path / "book.yaml"
    metadata.write_text("book_id: example\ntitle_ru: Море\ntitle_fr: La mer\nauthor: Fictif\n")
    events = []

    @contextmanager
    def launch(
        auto: AutoSettings, settings: LlamaSettings, candidate: Candidate
    ) -> Iterator[LlamaCppClient]:
        events.append("launch")
        try:
            yield LlamaCppClient(settings, verified_placement={"gpu_layers": 0})
        finally:
            events.append("stop")

    def request(self: LlamaCppClient, route: str, payload: object = None) -> object:
        if route == "/props":
            return {
                "build_info": self.settings.runtime_build + "-test",
                "model_path": str(self.settings.model_path),
                "default_generation_settings": {"n_ctx": self.settings.context_tokens},
            }
        events.append("translate")
        return {
            "model": self.settings.model,
            "choices": [
                {"message": {"content": "La mer était très calme."}, "finish_reason": "stop"}
            ],
        }

    monkeypatch.setattr(llama_runtime, "launch", launch)
    monkeypatch.setattr(LlamaCppClient, "request", request)
    args = [
        "--workspace",
        str(work.root),
        "run",
        str(source),
        str(metadata),
        "--preview",
        "--local-config",
        str(config),
    ]
    runner = CliRunner()
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.exception
    assert events == ["launch", "translate", "stop"]
    assert work.path("example-preview.epub").is_file()
    paragraph = next(workflow.current_book(work).paragraphs())
    assert paragraph.current is not None
    provenance = paragraph.current.provider_metadata
    assert provenance.model == llama_selection.HY_MT3_1_8B.alias
    assert provenance.configuration["gpu_layers"] == 0
    paths = list(work.path("llama-checkpoints").glob("request-*.json"))
    assert len(paths) == 1
    assert json.loads(paths[0].read_text())["metadata"]["configuration"]["gpu_layers"] == 0
    assert runner.invoke(app, args).exit_code == 0
    assert events == ["launch", "translate", "stop"]
