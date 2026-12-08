import json
import runpy
import sys
from pathlib import Path

import pytest

from babel_quill.config import GlossaryEntry
from babel_quill.models.document import ProviderMetadata, Revision, digest
from babel_quill.translation.evaluation import ReportRow, Usage, cases_for, compare, load_report
from babel_quill.translation.jobs import Batch, Context, Item
from babel_quill.translation.providers.llama_cpp import completion_payload, matching_terms
from babel_quill.translation.reference_dataset import CHR_F, Corpus, ReferenceUnit


@pytest.fixture
def corpus() -> Corpus:
    sources = [
        (
            "chapter-a",
            "На улице шёл сильный дождь, пока дети ждали автобуса.",
            "Il pleuvait fort dans la rue pendant que les enfants attendaient le bus.",
        ),
        ("chapter-a", "Лена открыла окно.", "Léna a ouvert la fenêtre."),
        ("chapter-b", "На платформу прибыл поезд.", "Le train est arrivé au quai."),
    ]
    return Corpus(
        glossary=[GlossaryEntry(russian="Лена", preferred="Léna")],
        units=[
            ReferenceUnit(
                id=f"p-{i}",
                chapter_id=chapter,
                kind="paragraph",
                sequence_index=i,
                pages=[1],
                russian=source,
                revision=Revision(
                    stage="faithful",
                    status="translated",
                    text=reference,
                    provider_metadata=ProviderMetadata(
                        provider="imported",
                        model="Texte fictif",
                        prompt_version="1",
                        input_hash=digest(source),
                    ),
                ),
                glossary_references=[],
                note_references=[],
            )
            for i, (chapter, source, reference) in enumerate(sources)
        ],
    )


def test_evaluation_inputs_exclude_reference_and_cross_chapter_context(corpus: Corpus) -> None:
    cases = cases_for(corpus, ["p-1", "p-2"])
    assert cases[0].previous == corpus.units[0].russian
    assert cases[0].glossary == {"Лена": "Léna"}
    assert corpus.units[1].revision.text not in cases[0].model_dump_json()
    assert cases[1].previous == ""
    with pytest.raises(ValueError, match="hors ordre canonique"):
        cases_for(corpus, ["p-2", "p-1"])


def test_evaluation_glossary_aliases_match_word_boundaries(corpus: Corpus) -> None:
    aliases = {"ЛЕНА": "Léna", "поезд": "train", "при": "près"}
    cases = cases_for(corpus, ["p-1", "p-2"], aliases)
    assert cases[0].glossary == {"Лена": "Léna"}
    assert cases[1].glossary == {"поезд": "train"}


def test_local_provider_and_benchmark_select_the_same_glossary_forms(corpus: Corpus) -> None:
    entries = [
        GlossaryEntry(russian="Ленин", preferred="Lénine", forms=["Ленина"]),
        GlossaryEntry(russian="поезда", preferred="train", forms=["поезд", "ПЗ"]),
    ]
    unit = corpus.units[2]
    source = unit.russian
    corpus = corpus.model_copy(update={"glossary": entries})
    batch = Batch(
        stage="faithful",
        context=Context(glossary=[entry.model_dump() for entry in entries]),
        items=[
            Item(
                id=unit.id,
                paragraph_id=unit.id,
                source_hash=digest(source),
                history_hash=digest(""),
                part=1,
                parts=1,
                russian=source,
            )
        ],
    )
    assert (
        matching_terms(batch, source)
        == cases_for(corpus, [unit.id])[0].glossary
        == {"поезд": "train"}
    )
    assert "forms" not in GlossaryEntry(russian="Лена", preferred="Léna").model_dump()


def test_comparison_scores_common_complete_units_only(corpus: Corpus) -> None:
    pytest.importorskip("sacrebleu")
    cases = cases_for(corpus, ["p-0", "p-1"])
    reference = {
        unit.id: ReportRow(
            id=unit.id,
            french=unit.revision.text,
            finish_reason="stop",
            seconds=1,
            usage=Usage(prompt_tokens=20, completion_tokens=10),
        )
        for unit in corpus.units[:2]
    }
    truncated = ReportRow(
        id="p-1",
        french="Léna a",
        finish_reason="length",
        seconds=8,
        usage=Usage(prompt_tokens=12, completion_tokens=8),
    )
    result = compare(
        corpus,
        cases,
        {"reference": reference, "variant": {"p-0": reference["p-0"], "p-1": truncated}},
        CHR_F,
    )
    assert result["common_complete"] == 1
    assert result["reports"]["variant"]["truncated"] == 1
    assert result["reports"]["variant"]["complete"] == 1
    assert result["reports"]["variant"]["prompt_tokens"] == 32
    assert result["reports"]["variant"]["completion_tokens"] == 18
    assert result["reports"]["variant"]["median_seconds_on_complete"] == 1
    assert result["reports"]["reference"]["chrf2_on_common"] == 100
    assert result["reports"]["variant"]["chrf2_on_common"] == 100


def test_evaluation_rejects_duplicate_and_mixed_reports(tmp_path: Path) -> None:
    report = tmp_path / "report.jsonl"
    a = ReportRow(id="p-a", french="Oui.", finish_reason="stop", run_hash="one")
    b = ReportRow(id="p-b", french="Non.", finish_reason="stop", run_hash="two")
    report.write_text(f"{a.model_dump_json()}\n{a.model_dump_json()}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dupliqué"):
        load_report(report, {"p-a"})
    report.write_text(f"{a.model_dump_json()}\n{b.model_dump_json()}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="plusieurs exécutions"):
        load_report(report, {"p-a", "p-b"})


def test_comparison_flags_likely_previous_paragraph_copy(corpus: Corpus) -> None:
    pytest.importorskip("sacrebleu")
    cases = cases_for(corpus, ["p-1"])
    row = ReportRow(id="p-1", french=corpus.units[0].revision.text, finish_reason="stop")
    result = compare(corpus, cases, {"variant": {"p-1": row}}, CHR_F)
    assert result["reports"]["variant"]["previous_echo_candidates"] == ["p-1"]


def test_experimental_prompts_keep_baseline_settings(corpus: Corpus) -> None:
    script = Path(__file__).resolve().parents[2] / "benchmarks" / "local_translation.py"
    request_for = runpy.run_path(str(script))["request_for"]
    case = cases_for(corpus, ["p-1"])[0].model_dump()
    baseline = request_for("test", 768, case, "baseline")
    assert baseline == completion_payload("test", 768, case["russian"], case["glossary"])
    assert request_for("test", 768, case, "low-temperature") == {**baseline, "temperature": 0.2}
    previous = request_for("test", 768, case, "previous")
    assert {**previous, "messages": baseline["messages"]} == baseline
    content = previous["messages"][0]["content"]
    assert content.count(case["previous"]) == 1
    assert content.endswith(baseline["messages"][0]["content"])


def test_parallel_benchmark_resumes_only_with_the_same_concurrency(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    script = Path(__file__).resolve().parents[2] / "benchmarks" / "local_translation.py"
    main = runpy.run_path(str(script))["main"]
    cases = cases_for(corpus, ["p-0", "p-1", "p-2"])
    inputs = tmp_path / "cases.json"
    report = tmp_path / "report.jsonl"
    inputs.write_text(json.dumps([case.model_dump() for case in cases]), encoding="utf-8")

    def translate(
        port: int, case_id: str, request: dict[str, object], timeout: float
    ) -> dict[str, object]:
        return {"id": case_id, "finish_reason": "stop", "french": "Texte fictif."}

    monkeypatch.setitem(main.__globals__, "translate", translate)
    argv = [str(script), str(inputs), str(report), "--concurrency", "2"]
    monkeypatch.setattr(sys, "argv", argv)
    main()
    original = report.read_text(encoding="utf-8")
    assert [json.loads(line)["id"] for line in original.splitlines()] == [case.id for case in cases]
    monkeypatch.setattr(sys, "argv", [*argv, "--resume"])
    main()
    assert report.read_text(encoding="utf-8") == original

    monkeypatch.setattr(sys, "argv", [*argv[:-1], "1", "--resume"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    assert report.read_text(encoding="utf-8") == original
