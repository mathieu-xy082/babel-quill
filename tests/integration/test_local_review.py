import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.providers.llama_cpp import LlamaCppProvider, LlamaSettings
from babel_quill.translation.review import REVIEW_REPORT, ReviewReport
from babel_quill.translation.review_alerts import alerts_for, repair_percent
from babel_quill.translation.review_config import ReviewSettings
from babel_quill.translation.review_model import Decision


@pytest.mark.parametrize(
    ("russian", "french"),
    [
        ("У неё было двадцать три книги.", "Elle avait vingt-trois livres."),
        ("Поправка 1,5 процента.", "Correction de 1,5 %."),
        ("Они привезли восемьдесят один ящик.", "Ils ont apporté quatre-vingt-un cartons."),
        ("Три четверти банки.", "Trois quarts du bocal."),
        ("В третьем доме.", "Dans la troisième maison."),
        ("Они были там 12 мая 2025 года.", "Ils étaient là le 12 mai 2025."),
        ("Они были там 12.05.2025.", "Ils étaient là le 12 mai 2025."),
        ("В комнате стояли два или три стула.", "Il y avait deux ou trois chaises."),
        ("Осталось не больше получаса.", "Il reste au plus une demi-heure."),
        ("Они ждали полтора часа.", "Ils ont attendu une heure et demie."),
    ],
)
def test_review_accepts_equivalent_quantities(russian: str, french: str) -> None:
    assert alerts_for(russian, french, {}) == []


def test_review_reports_quantity_glossary_structure_and_missing_text() -> None:
    alerts = alerts_for(
        "Две книги Лены.\nЧетвертый день.",
        "Trois livres. Premier jour.",
        {"Лены": "Léna"},
        verse=True,
    )
    assert {alert.kind for alert in alerts} == {"number", "glossary", "structure"}
    assert alerts_for("Две книги Лены.", None, {})[0].kind == "generation"


def test_review_distinguishes_a_half_hour_from_approximate_ten_minutes() -> None:
    alerts = alerts_for("Осталось не больше получаса.", "Il reste une dizaine de minutes.", {})
    quantity = next(alert for alert in alerts if alert.kind == "number")
    assert "30 (minutes)" in quantity.russian
    assert "10 (minutes)" in quantity.french


def test_review_signals_a_different_month_and_inverted_names() -> None:
    (alert,) = alerts_for("Двенадцать книг с 12 мая.", "Douze livres depuis le 12 mars.", {})
    assert alert.kind == "number"
    (alert,) = alerts_for(
        "Анна встретила Бориса.", "Boris a rencontré Anna.", {"Анна": "Anna", "Бориса": "Boris"}
    )
    assert alert.kind == "roles"


def test_deterministic_repair_changes_only_an_unambiguous_printed_percentage() -> None:
    assert repair_percent("Рост 17 %.", "Hausse de 14 %.") == "Hausse de 17 %."
    assert repair_percent("Рост 17 % и 7 кг.", "Hausse de 14 % et 5 kg.") == (
        "Hausse de 14 % et 5 kg."
    )


def test_reviewer_edit_needs_a_unique_literal_anchor() -> None:
    edit = Decision(action="edit", before="deux", after="trois", reason="Quantité")
    assert edit.apply("Il y en a deux.") == "Il y en a trois."
    with pytest.raises(ValueError, match="ancrage unique"):
        edit.apply("Il y en a deux ici et deux là.")


def test_local_run_reviews_only_alerts_and_resumes_without_duplicate_revisions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, work: Workspace
) -> None:
    weights = tmp_path / "fake.gguf"
    weights.write_bytes(b"fictitious")
    settings = LlamaSettings(
        model_path=weights, model_sha256=hashlib.sha256(weights.read_bytes()).hexdigest()
    )
    first = tmp_path / "translation.yaml"
    first.write_text(settings.model_dump_json())
    reviewer = settings.model_copy(update={"model": "fictitious-reviewer", "port": 9000})
    review = tmp_path / "review.yaml"
    review.write_text(ReviewSettings(reviewer=reviewer).model_dump_json())
    calls = []

    def request(self: LlamaCppProvider, route: str, payload=None):
        if route == "/props":
            return {
                "build_info": self.settings.runtime_build + "-test",
                "model_path": str(weights),
                "default_generation_settings": {"n_ctx": self.settings.context_tokens},
            }
        calls.append(self.settings.model)
        if self.settings.model == settings.model:
            prompt = payload["messages"][0]["content"]
            answer = "Léna a acheté deux pommes." if "яблока" in prompt else "La mer était calme."
        elif len(calls) == 3:
            answer = json.dumps(
                {
                    "action": "edit",
                    "before": "deux pommes",
                    "after": "trois pommes",
                    "reason": "La source indique trois pommes.",
                }
            )
        else:
            answer = json.dumps(
                {"action": "keep", "before": "", "after": "", "reason": "Quantité vérifiée."}
            )
        return {
            "model": self.settings.model,
            "choices": [{"message": {"content": answer}, "finish_reason": "stop"}],
        }

    monkeypatch.setattr(LlamaCppProvider, "request", request)
    source = tmp_path / "source.txt"
    source.write_text("Лена купила три яблока.\n\nМоре было спокойным.", encoding="utf-8")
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
        str(first),
        "--local-review",
        str(review),
    ]
    runner = CliRunner()
    result = runner.invoke(app, args)
    assert result.exit_code == 0, (result.exception, result.output)
    book = workflow.current_book(work)
    changed, unchanged = book.paragraphs()
    assert changed.translation_text == "Léna a acheté trois pommes."
    assert unchanged.translation_text == "La mer était calme."
    assert len(changed.translation_revision) == 2
    assert len(unchanged.translation_revision) == 1
    assert calls == [settings.model, settings.model, reviewer.model, reviewer.model]
    outcome = work.read(REVIEW_REPORT, ReviewReport).passages[0]
    assert outcome.correction and outcome.verification and outcome.open_alerts == []
    assert work.path("example-preview.epub").is_file()
    second = runner.invoke(app, args)
    assert second.exit_code == 0, (second.exception, second.output)
    assert len(calls) == 4
    assert workflow.current_book(work) == book

    approved_file = tmp_path / "approved.txt"
    approved_file.write_text("Version choisie manuellement.")
    workflow.approve(work, changed.paragraph_id, approved_file)
    manual = workflow.current_book(work)
    third = runner.invoke(app, ["--workspace", str(work.root), "review-local", str(review)])
    assert third.exit_code == 0, (third.exception, third.output)
    assert workflow.current_book(work) == manual
    assert len(calls) == 4
