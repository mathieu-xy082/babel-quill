import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.config import Rules
from babel_quill.export.epub import XHTML
from babel_quill.models.document import Book, LanguagePair, digest
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import plan
from babel_quill.translation.providers.hymt import HyMTProvider
from babel_quill.translation.providers.llama_cpp import LlamaCppClient, LlamaSettings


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

    monkeypatch.setattr(LlamaCppClient, "request", request)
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
    HyMTProvider(work, LlamaCppClient(settings)).translate(job.batches[0])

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
    monkeypatch: pytest.MonkeyPatch, settings: LlamaSettings
) -> None:
    def request(*args):
        pytest.fail("Des poids modifiés doivent être détectés avant la connexion")

    monkeypatch.setattr(LlamaCppClient, "request", request)
    settings.model_path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA"):
        LlamaCppClient(settings)


def test_local_provider_rejects_empty_response(
    monkeypatch: pytest.MonkeyPatch, prepared: Book, work: Workspace, settings: LlamaSettings
) -> None:
    def request(self, route, payload=None):
        return properties(settings) if route == "/props" else response(settings, "  ")

    monkeypatch.setattr(LlamaCppClient, "request", request)
    provider = HyMTProvider(work, LlamaCppClient(settings))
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

    monkeypatch.setattr(LlamaCppClient, "request", request)
    batch = plan(prepared, Rules(), "faithful", batch_size=1).batches[0]
    item = batch.items[0]
    russian = ("Ветер шумел в ветвях. " * 7).strip()
    changed = item.model_copy(update={"source_text": russian, "source_hash": digest(russian)})
    batch = batch.model_copy(update={"items": [changed]})
    result, metadata = HyMTProvider(work, LlamaCppClient(settings)).translate(batch)
    assert result.results[0].id == item.id
    assert result.results[0].issues
    assert metadata.provider == "llama-cpp" and metadata.output_tokens == 6


def test_run_uses_configured_local_provider(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, work: Workspace, settings: LlamaSettings
) -> None:
    def request(self, route, payload=None):
        return properties(settings) if route == "/props" else response(settings, "Une phrase.")

    monkeypatch.setattr(LlamaCppClient, "request", request)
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


@pytest.mark.parametrize(
    ("source_language", "target_language", "language_names", "paragraphs", "term", "form"),
    [
        (
            "de-DE",
            "en-GB",
            "German text into English",
            (
                "Der Hafen war heute still.",
                "Am Nordufer flüsterte sie.",
                "Dann ging sie zurück.",
            ),
            "Tannenufer",
            "Nordufer",
        ),
        (
            "ja-Jpan-JP",
            "en-GB",
            "Japanese text into English",
            (
                "夜明けの港は静かだった。",
                "月影に着いたとき雨はやんでいた。",
                "橋の下には水の音が残っていた。",
            ),
            "月影町",
            "月影",
        ),
        (
            "ar",
            "zh-Hant-TW",
            "Arabic text into Traditional Chinese",
            ("كان الميناء هادئا.", "وصلت القوارب إلى الشاطئ.", "بقي الماء هادئا بعد الظهر."),
            "قارب",
            "القوارب",
        ),
    ],
)
def test_multilingual_local_run_resumes_with_glossary_and_approval(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    work: Workspace,
    settings: LlamaSettings,
    source_language: str,
    target_language: str,
    language_names: str,
    paragraphs: tuple[str, str, str],
    term: str,
    form: str,
) -> None:
    config = tmp_path / "llama.yaml"
    config.write_text(settings.model_dump_json())
    source = tmp_path / "passages.txt"
    source.write_text("\n\n".join(paragraphs), encoding="utf-8")
    metadata = tmp_path / "book.yaml"
    metadata.write_text(
        json.dumps(
            {
                "book_id": "harbor",
                "source_title": paragraphs[0],
                "target_title": "The harbour",
                "author": "Fictif",
                "source_language": source_language,
                "target_language": target_language,
            }
        )
    )
    rules_data = {
        "glossary": [
            {"source_term": term, "preferred": "Riverbank", "forms": [form]},
            {"source_term": "absent", "preferred": "unrelated"},
        ]
    }
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(json.dumps(rules_data))
    rules = Rules.model_validate(rules_data)
    runner = CliRunner()
    options = ["--workspace", str(work.root), "--rules", str(rules_path)]
    run = [*options, "run", str(source), str(metadata), "--preview"]
    prepared = runner.invoke(app, run)
    assert prepared.exit_code == 0, prepared.exception
    approved_file = tmp_path / "approved.txt"
    translations = (
        ("港口很安靜。", "小船抵達岸邊。", "午後水面依然平靜。")
        if target_language == "zh-Hant-TW"
        else ("The harbour was quiet.", "She reached Riverbank at dawn.", "The water was still.")
    )
    approved_file.write_text(translations[0])
    first = next(workflow.current_book(work).paragraphs())
    workflow.approve(work, first.paragraph_id, approved_file)
    approved = next(workflow.current_book(work).paragraphs())
    prompts = []

    def request(self, route, payload=None):
        if route == "/props":
            return properties(settings)
        assert route == "/v1/chat/completions"
        assert "tools" not in payload and len(payload["messages"]) == 1
        prompt = payload["messages"][0]["content"]
        prompts.append(prompt)
        assert language_names in prompt
        assert paragraphs[0] not in prompt
        if prompt.endswith(paragraphs[1]):
            assert f"{form} translates to Riverbank" in prompt and "unrelated" not in prompt
            return response(settings, translations[1])
        assert prompt.endswith(paragraphs[2])
        if len(prompts) == 2:
            return response(settings, "Incomplete", "length")
        return response(settings, translations[2])

    monkeypatch.setattr(LlamaCppClient, "request", request)
    book = workflow.current_book(work)
    job = plan(book, rules, "faithful", 12000, 1)
    HyMTProvider(work, LlamaCppClient(settings)).translate(job.batches[0])

    incomplete = runner.invoke(app, [*run, "--local-config", str(config)])
    assert "tronquée" in str(incomplete.exception)
    assert len(prompts) == 2
    assert [p.translation_status for p in workflow.current_book(work).paragraphs()] == [
        "approved",
        "translated",
        "pending",
    ]
    resumed = runner.invoke(app, [*run, "--local-config", str(config)])
    assert resumed.exit_code == 0, resumed.exception
    assert len(prompts) == 3 and prompts[1] == prompts[2]
    book = workflow.current_book(work)
    final = list(book.paragraphs())
    assert final[0].translation_revision == approved.translation_revision
    assert len(final[1].translation_revision) == len(final[2].translation_revision) == 1
    provenance = final[1].current.provider_metadata
    assert provenance.configuration["source_language"] == source_language
    assert provenance.configuration["target_language"] == target_language
    assert provenance.prompt_version == "hy-mt3-faithful-2"
    assert runner.invoke(app, [*options, "validate"]).exit_code == 0
    with ZipFile(work.path("harbor-preview.epub")) as archive:
        chapter = ET.fromstring(archive.read(f"EPUB/{book.chapters[0].chapter_id}.xhtml"))
    assert chapter.get("lang") == source_language
    assert [p.text for p in chapter.findall(f".//{{{XHTML}}}p[@lang='{target_language}']")] == list(
        translations
    )
    assert all(
        p.get("dir") == "auto"
        for p in chapter.findall(f".//{{{XHTML}}}p[@lang='{source_language}']")
    )


def test_multilingual_local_checkpoints_are_separate_for_full_language_pairs(
    monkeypatch: pytest.MonkeyPatch, prepared: Book, work: Workspace, settings: LlamaSettings
) -> None:
    batch = plan(prepared, Rules(), "faithful", batch_size=1).batches[0]
    calls = []

    def request(self, route, payload=None):
        if route == "/props":
            return properties(settings)
        calls.append(payload["messages"][0]["content"])
        return response(settings, f"Result {len(calls)}")

    monkeypatch.setattr(LlamaCppClient, "request", request)
    provider = HyMTProvider(work, LlamaCppClient(settings))
    german_british = batch.model_copy(
        update={"languages": LanguagePair(source_language="de", target_language="en-GB")}
    )
    german_american = batch.model_copy(
        update={"languages": LanguagePair(source_language="de", target_language="en-US")}
    )
    japanese = batch.model_copy(
        update={"languages": LanguagePair(source_language="ja", target_language="en-GB")}
    )
    british = provider.translate(german_british)
    assert provider.translate(german_american) != british
    assert provider.translate(japanese) != british
    assert provider.translate(german_british) == british
    assert len(calls) == 3 and calls[0] == calls[1] and calls[2] != calls[0]


def test_local_run_rejects_unsupported_pair_and_review_before_extraction(
    tmp_path: Path, work: Workspace, settings: LlamaSettings
) -> None:
    source = tmp_path / "passages.txt"
    source.write_text("Der Hafen war heute still.")
    config = tmp_path / "llama.yaml"
    config.write_text(settings.model_dump_json())
    metadata = tmp_path / "book.yaml"
    data = {
        "book_id": "harbor",
        "source_title": "Der Hafen",
        "target_title": "The harbour",
        "author": "Fictif",
        "source_language": "de",
        "target_language": "tlh",
    }
    runner = CliRunner()
    run = [
        "--workspace",
        str(work.root),
        "run",
        str(source),
        str(metadata),
        "--local-config",
        str(config),
        "--preview",
    ]
    metadata.write_text(json.dumps(data))
    unsupported = runner.invoke(app, run)
    assert "Langue Hy‑MT3 indisponible : tlh" in str(unsupported.exception)
    assert not work.path(workflow.EXTRACTED).exists()
    metadata.write_text(json.dumps({**data, "target_language": "en"}))
    unsupported_review = runner.invoke(app, [*run, "--local-review", str(tmp_path / "review.yaml")])
    assert "relecture locale est réservée" in str(unsupported_review.exception)
    assert not work.path(workflow.EXTRACTED).exists()
