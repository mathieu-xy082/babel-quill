import hashlib
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.budget import BUDGET_FILE
from babel_quill.translation.providers.llama_cpp import LlamaCppProvider, LlamaSettings

FIXTURE = Path(__file__).parents[1] / "fixtures" / "workspace-v050"


def test_v050_workspace_resumes_existing_local_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = Workspace(tmp_path / "work")
    shutil.copytree(FIXTURE, work.root, dirs_exist_ok=True)
    original = list(workflow.current_book(work).paragraphs())
    assert [paragraph.translation_status for paragraph in original] == [
        "approved",
        "translated",
        "pending",
    ]
    budget = work.path(BUDGET_FILE).read_bytes()
    runner = CliRunner()
    args = ["--workspace", str(work.root)]
    reopened = runner.invoke(
        app,
        [*args, "run", str(work.path("source.txt")), str(work.path("metadata.yaml")), "--preview"],
    )
    assert reopened.exit_code == 0, reopened.output
    restored = list(workflow.current_book(work).paragraphs())
    assert [p.paragraph_id for p in restored] == [p.paragraph_id for p in original]
    assert [p.translation_revision for p in restored] == [p.translation_revision for p in original]

    weights = b"synthetic model weights"
    model = work.path("model.gguf")
    model.write_bytes(weights)
    settings = LlamaSettings(model_path=model, model_sha256=hashlib.sha256(weights).hexdigest())
    config = work.path("settings.yaml")
    config.write_text(settings.model_dump_json(), encoding="utf-8")

    def request(self, route, payload=None):
        assert route == "/props", "A stored response should avoid a new completion"
        return {
            "build_info": settings.runtime_build + "-test",
            "model_path": str(model),
            "default_generation_settings": {"n_ctx": settings.context_tokens},
        }

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    resumed = runner.invoke(app, [*args, "translate-local", str(config)])
    assert resumed.exit_code == 0, resumed.exception
    final = list(workflow.current_book(work).paragraphs())
    assert [p.paragraph_id for p in final] == [p.paragraph_id for p in original]
    assert [p.translation_revision for p in final[:2]] == [
        p.translation_revision for p in original[:2]
    ]
    assert final[-1].current is not None
    assert final[-1].current.text == "La barque oscillait près du rivage."
    assert work.path(BUDGET_FILE).read_bytes() == budget
