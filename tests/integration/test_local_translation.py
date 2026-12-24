import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.config import Rules
from babel_quill.models.document import Book, digest
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import plan
from babel_quill.translation.providers.llama_cpp import LlamaCppProvider, LlamaSettings


@pytest.fixture
def settings(tmp_path: Path) -> LlamaSettings:
    model = tmp_path / "fake.gguf"
    weights = b"fictitious model"
    model.write_bytes(weights)
    return LlamaSettings(model_path=model, model_sha256=hashlib.sha256(weights).hexdigest())


def properties(settings: LlamaSettings) -> dict[str, object]:
    return {
        "build_info": settings.runtime_build + "-test",
        "model_path": str(settings.model_path),
        "default_generation_settings": {"n_ctx": settings.context_tokens},
    }


def response(settings: LlamaSettings, text: str, reason: str = "stop") -> dict[str, object]:
    return {
        "model": settings.model,
        "id": "test-call",
        "choices": [{"message": {"content": text}, "finish_reason": reason}],
        "usage": {"prompt_tokens": 21, "completion_tokens": 6},
    }


@pytest.mark.parametrize("failure", ["length", "unavailable"])
def test_local_cli_resume_preserves_approval_and_reuses_checkpoint(
    monkeypatch: pytest.MonkeyPatch,
    prepared: Book,
    work: Workspace,
    settings: LlamaSettings,
    failure: str,
) -> None:
    calls = []

    def request(self, route, payload=None):
        if route == "/props":
            return properties(settings)
        assert route == "/v1/chat/completions"
        prompt = payload["messages"][0]["content"]
        calls.append(prompt)
        assert "tools" not in payload and "items" not in payload
        if len(calls) == 2:
            if failure == "unavailable":
                raise ValueError("Échange impossible avec llama-server")
            return response(settings, "Phrase interrompue", "length")
        return response(settings, "Une phrase fictive.")

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    config = work.path("llama.yaml")
    config.write_text(settings.model_dump_json(), encoding="utf-8")
    approved_path = work.path("editorial.txt")
    approved_path.write_text("Prologue", encoding="utf-8")
    first = next(prepared.paragraphs())
    workflow.approve(work, first.paragraph_id, approved_path)
    before = workflow.current_book(work)
    rules_data = {"glossary": [{"russian": "Ёж", "preferred": "hérisson"}]}
    rules_path = work.path("rules.yaml")
    rules_path.write_text(json.dumps(rules_data, ensure_ascii=False), encoding="utf-8")
    rules = Rules.model_validate(rules_data)
    job = plan(before, rules, "faithful", 12_000, 1, force=True)
    LlamaCppProvider(work, settings).translate(job.batches[0])

    runner = CliRunner()
    args = [
        "--workspace",
        str(work.root),
        "--rules",
        str(rules_path),
        "translate-local",
        str(config),
    ]
    failed = runner.invoke(app, [*args, "--force"])
    assert isinstance(failed.exception, ValueError)
    diagnostic = "tronquée" if failure == "length" else "Échange impossible"
    assert diagnostic in str(failed.exception)
    assert len(calls) == 2 and "Ёж translates to hérisson" in calls[0]
    assert "Пролог" not in calls[0]
    partial = list(workflow.current_book(work).paragraphs())
    assert partial[0].translation_status == "approved"
    assert partial[1].translation_status == "translated"
    assert partial[2].translation_status == "pending"
    assert (
        partial[1].current.provider_metadata.configuration["model_sha256"] == settings.model_sha256
    )

    resumed = runner.invoke(app, args)
    assert resumed.exit_code == 0, resumed.exception
    assert calls.count(calls[0]) == 1
    final = list(workflow.current_book(work).paragraphs())
    assert final[0].translation_revision == partial[0].translation_revision
    assert all(p.translation_text for p in final)
    assert all(p.current.provider_metadata.ai_assisted for p in final[1:])
    assert not work.path("openai-budget.json").exists()


def test_local_provider_checks_weights_before_connecting(
    monkeypatch: pytest.MonkeyPatch, work: Workspace, settings: LlamaSettings
) -> None:
    def request(*args):
        pytest.fail("Des poids modifiés doivent être détectés avant la connexion")

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    settings.model_path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA"):
        LlamaCppProvider(work, settings)


def test_local_provider_rejects_empty_response(
    monkeypatch: pytest.MonkeyPatch, prepared: Book, work: Workspace, settings: LlamaSettings
) -> None:
    def request(self, route, payload=None):
        return properties(settings) if route == "/props" else response(settings, "  ")

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    provider = LlamaCppProvider(work, settings)
    batch = plan(prepared, Rules(), "faithful", batch_size=1).batches[0]
    with pytest.raises(ValueError, match="Traduction vide"):
        provider.translate(batch)
    assert not list(provider.checkpoints.root.glob("request-*.json"))
    assert workflow.current_book(work) == prepared


def test_local_provider_flags_abnormally_short_output(
    monkeypatch: pytest.MonkeyPatch, prepared: Book, work: Workspace, settings: LlamaSettings
) -> None:
    def request(self, route, payload=None):
        return properties(settings) if route == "/props" else response(settings, "Un nom.")

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    batch = plan(prepared, Rules(), "faithful", batch_size=1).batches[0]
    item = batch.items[0]
    russian = ("Ветер шумел в ветвях. " * 7).strip()
    changed = item.model_copy(update={"source_text": russian, "source_hash": digest(russian)})
    batch = batch.model_copy(update={"items": [changed]})
    result, metadata = LlamaCppProvider(work, settings).translate(batch)
    assert result.results[0].id == item.id
    assert result.results[0].issues
    assert metadata.provider == "llama-cpp" and metadata.output_tokens == 6


def test_run_uses_configured_local_provider(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, work: Workspace, settings: LlamaSettings
) -> None:
    def request(self, route, payload=None):
        return properties(settings) if route == "/props" else response(settings, "Une phrase.")

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    config = tmp_path / "llama.yaml"
    config.write_text(settings.model_dump_json(), encoding="utf-8")
    source = tmp_path / "source.txt"
    source.write_text("Море сегодня было очень тихим.", encoding="utf-8")
    metadata = tmp_path / "book.yaml"
    metadata.write_text("book_id: example\ntitle_ru: Море\ntitle_fr: La mer\nauthor: Fictif\n")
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
    conflict = runner.invoke(app, [*args, "--allow-network"])
    assert isinstance(conflict.exception, ValueError)
    assert not work.path(workflow.BOOK).exists()
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.exception
    assert work.path("example-preview.epub").is_file()
    assert next(workflow.current_book(work).paragraphs()).current.provider_metadata.provider == (
        "llama-cpp"
    )
