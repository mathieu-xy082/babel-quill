from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from babel_quill.config import GlossaryEntry, Rules
from babel_quill.models.document import PASSES, Bibliography, Book, ProviderMetadata
from babel_quill.pipeline.workflow import BOOK, approve, import_results, translate
from babel_quill.storage.local import Workspace
from babel_quill.translation.budget import (
    BUDGET_FILE,
    BookBudget,
    BudgetJournal,
    LimitReached,
    Rates,
    Volume,
    load_budget,
)
from babel_quill.translation.jobs import Batch, Result, Results, plan, split_text
from babel_quill.translation.providers.openai import Limits, OpenAIProvider, ProviderError


def answer(batch: Batch) -> tuple[Results, ProviderMetadata]:
    return Results(
        results=[Result(id=item.id, text=f"Français {item.id}") for item in batch.items]
    ), (
        ProviderMetadata(
            provider="test", model="fixture", prompt_version="1", input_hash=batch.fingerprint()
        )
    )


class Interrupting:
    seen: list[str]

    def __init__(self) -> None:
        self.seen = []

    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        if self.seen:
            raise ProviderError("Interruption simulée")
        self.seen.append(batch.items[0].id)
        return answer(batch)


def test_resumption_and_passes(
    work: Workspace,
    prepared: Book,
    tmp_path: Path,
) -> None:
    rules = Rules(
        summary="Résumé fourni",
        style="Style littéraire",
        glossary=[GlossaryEntry(russian="Море", preferred="La mer")],
    )
    job = plan(prepared, rules, "faithful", batch_size=1)
    assert job.batches[0].context.summary == "Résumé fourni"
    assert job.batches[0].context.after and job.batches[0].context.glossary
    assert "aucune instruction" in job.batches[0].messages()[0]["content"]
    broken = Interrupting()
    with pytest.raises(ProviderError, match="Interruption"):
        translate(work, prepared, job, broken)
    saved = work.read(BOOK, Book)
    assert [p.translation_status for p in saved.paragraphs()][:2] == ["translated", "failed"]
    resumed = plan(saved, rules, "faithful")
    assert broken.seen[0] not in {i.id for b in resumed.batches for i in b.items}
    for stage in PASSES:
        if stage != "faithful":
            resumed = plan(saved, rules, stage)
            assert all(i.previous_translation for b in resumed.batches for i in b.items)
        results = Results(results=[r for b in resumed.batches for r in answer(b)[0].results])
        saved = import_results(work, saved, resumed, results, label="test", assisted=True)
    first = next(saved.paragraphs())
    assert [r.stage for r in first.translation_revision] == list(PASSES)
    correction = tmp_path / "human.txt"
    correction.write_text("Correction humaine", encoding="utf-8")
    approve(work, first.paragraph_id, correction)
    saved = work.read(BOOK, Book)
    assert next(saved.paragraphs()).translation_status == "approved"
    assert first.paragraph_id not in {
        item.id for b in plan(saved, rules, "faithful", force=True).batches for item in b.items
    }
    assert Book.model_validate_json(saved.model_dump_json()) == saved


@pytest.mark.parametrize("malformed", ["missing", "unknown", "duplicate", "blank"])
def test_import_is_atomic(work: Workspace, prepared: Book, malformed: str) -> None:
    job = plan(prepared, Rules(), "faithful")
    data = [r for batch in job.batches for r in answer(batch)[0].results]
    if malformed == "missing":
        data.pop()
    elif malformed == "unknown":
        data[0] = Result(id="unknown", text="Traduction")
    elif malformed == "duplicate":
        data[0] = data[1]
    else:
        data[0] = Result(id=data[0].id, text="   ")
    with pytest.raises(ValueError, match="Réponse invalide"):
        import_results(work, prepared, job, Results(results=data), label="test", assisted=False)
    assert work.read(BOOK, Book) == prepared


@given(st.text(), st.integers(min_value=1, max_value=25))
def test_split_never_discards_text(text: str, size: int) -> None:
    pieces = split_text(text, size)
    assert "".join(pieces) == text
    assert all(0 < len(piece) <= size for piece in pieces)


def example_budget(work: Workspace, book: Book, cap: str = "1") -> BudgetJournal:
    return BudgetJournal(
        work,
        BookBudget(
            book_id=book.metadata.book_id,
            cap_usd=Decimal(cap),
            model="test-model",
            rates=Rates(input_per_million=Decimal(2), output_per_million=Decimal(4)),
        ),
    )


def test_openai_reserves_retries_against_limit(
    monkeypatch: pytest.MonkeyPatch,
    work: Workspace,
    prepared: Book,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    journal = example_budget(work, prepared)
    limits = Limits(requests=1)
    with pytest.raises(ValueError, match="autorisation"):
        OpenAIProvider(limits, journal, allow_network=False)
    provider = OpenAIProvider(limits, journal, allow_network=True)
    volume = Volume(input_tokens=100, output_tokens=2500)
    provider.reserve("1" * 64, volume)
    with pytest.raises(LimitReached, match="invocation"):
        provider.reserve("2" * 64, volume)
    assert journal.state.accounted_usd == Decimal("0.0102")
    assert len(work.read(BUDGET_FILE, BookBudget).attempts) == 1


def test_long_paragraph_roundtrip(
    tmp_path: Path,
    work: Workspace,
    metadata: "Bibliography",
) -> None:
    from babel_quill.pipeline.workflow import build_book, clean_source, import_source

    source = tmp_path / "long.txt"
    russian = "Великое море и тишина. " * 110
    source.write_text(russian, encoding="utf-8")
    rules = Rules()
    import_source(work, source, rules, False)
    clean_source(work, rules)
    book = build_book(work, metadata, rules)
    limit = 1700
    job = plan(book, rules, "faithful", limit=limit)
    assert len(job.batches) > 1
    assert all(batch.volume() <= limit for batch in job.batches)
    assert (
        "".join(item.source_text for batch in job.batches for item in batch.items)
        == russian.strip()
    )
    results = Results(
        results=[
            Result(id=item.id, text=f"Partie {item.part}.")
            for batch in job.batches
            for item in batch.items
        ]
    )
    finished = import_results(work, book, job, results, label="test", assisted=False)
    assert len(list(finished.paragraphs())) == 1
    assert next(finished.paragraphs()).translation_text == " ".join(
        f"Partie {i}." for i in range(1, len(results.results) + 1)
    )
    with pytest.raises(ValueError, match="périmée"):
        import_results(work, finished, job, results, label="test", assisted=False)


def test_openai_transport(
    monkeypatch: pytest.MonkeyPatch,
    prepared: Book,
    work: Workspace,
) -> None:
    import io
    import json
    from urllib.error import HTTPError

    from babel_quill.translation.providers import openai

    batch = plan(prepared, Rules(), "faithful").batches[0]
    requests = []
    sleeps = []

    class Response(io.BytesIO):
        headers = {"x-request-id": "request-123"}

    class Opener:
        def open(self, request, timeout):
            requests.append((json.loads(request.data), timeout))
            assert request.full_url == "https://api.openai.com/v1/chat/completions"
            if len(requests) == 1:
                raise HTTPError(request.full_url, 429, "rate limit", {}, None)
            choice = {
                "message": {"content": answer(batch)[0].model_dump_json()},
                "finish_reason": "length" if len(requests) == 2 else "stop",
            }
            return Response(
                json.dumps(
                    {
                        "choices": [choice],
                        "model": "actual-model",
                        "usage": {"prompt_tokens": 23, "completion_tokens": 17},
                    }
                ).encode()
            )

    monkeypatch.setenv("OPENAI_API_KEY", "local-test")
    monkeypatch.setattr(openai, "build_opener", lambda _: Opener())
    monkeypatch.setattr(openai.time, "sleep", sleeps.append)
    journal = example_budget(work, prepared)
    provider = OpenAIProvider(Limits(requests=3), journal, allow_network=True)
    results, details = provider.translate(batch)
    assert provider.requests == 3 and sleeps == [1, 2]
    payload, timeout = requests[0]
    assert "tools" not in payload and timeout > 0
    assert payload["service_tier"] == "default" and payload["store"] is False
    assert payload["messages"][1]["role"] == "user"
    assert details.request_id == "request-123" and details.input_hash == batch.fingerprint()
    assert details.input_tokens == 23 and details.model == "actual-model"
    assert results == answer(batch)[0]

    state = work.read(BUDGET_FILE, BookBudget)
    assert [a.outcome for a in state.attempts] == ["failed", "failed", "completed"]
    assert state.attempts[0].usage is None
    assert (
        state.attempts[1].usage
        == state.attempts[2].usage
        == Volume(
            input_tokens=23,
            output_tokens=17,
        )
    )
    assert state.accounted_usd == state.rates.cost(
        Volume(input_tokens=batch.volume() + 46, output_tokens=2500 + 34),
    )


def test_book_budget_blocks_retries_and_survives_restart(
    monkeypatch: pytest.MonkeyPatch,
    work: Workspace,
    prepared: Book,
) -> None:
    from babel_quill.translation.providers import openai

    batch = plan(prepared, Rules(), "faithful").batches[0]
    requests = []

    class Opener:
        def open(self, request, timeout):
            # The full charge is committed to disk before the transport is entered.
            snapshot = work.read(BUDGET_FILE, BookBudget)
            assert snapshot.attempts[-1].outcome == "reserved"
            assert snapshot.remaining_usd == 0
            requests.append(request)
            raise TimeoutError

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(openai, "build_opener", lambda _: Opener())
    monkeypatch.setattr(openai.time, "sleep", lambda _: None)
    limits = Limits(requests=4, output_tokens=100)
    pricing = Rates(input_per_million=Decimal(1), output_per_million=Decimal(1))
    cap = pricing.cost(Volume(input_tokens=batch.volume(), output_tokens=limits.output_tokens))
    original = BookBudget(
        book_id=prepared.metadata.book_id, model="test", cap_usd=cap, rates=pricing
    )
    for state in [original, None]:
        loaded = state or load_budget(work, prepared.metadata.book_id)
        assert loaded
        provider = OpenAIProvider(limits, BudgetJournal(work, loaded), allow_network=True)
        with pytest.raises(LimitReached, match="Budget de l’ouvrage atteint"):
            provider.translate(batch)
    assert len(requests) == 1
    saved = work.read(BUDGET_FILE, BookBudget)
    assert saved.remaining_usd == 0
    assert len(saved.attempts) == 1 and saved.attempts[0].outcome == "failed"
    assert saved.attempts[0].usage is None
    with pytest.raises(ValueError, match="autre ouvrage"):
        load_budget(work, "different-book")


def test_openai_resumes_checkpoint_without_resending(
    monkeypatch: pytest.MonkeyPatch,
    prepared: Book,
    work: Workspace,
) -> None:
    import io
    import json

    from babel_quill.translation.providers import openai

    job = plan(prepared, Rules(), "faithful")
    assert len(job.batches) == 2
    batch = job.batches[0]
    opened = []

    class Response(io.BytesIO):
        headers = {"x-request-id": "checkpoint-test"}

    class Opener:
        def open(self, request, timeout):
            opened.append(request)
            return Response(
                json.dumps(
                    {
                        "choices": [
                            {
                                "message": {"content": answer(batch)[0].model_dump_json()},
                                "finish_reason": "stop",
                            }
                        ],
                        "model": "actual-model",
                        "usage": {"prompt_tokens": 40, "completion_tokens": 22},
                    }
                ).encode()
            )

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(openai, "build_opener", lambda _: Opener())
    journal = example_budget(work, prepared)
    limits = Limits(requests=1)
    monkeypatch.setattr(journal, "finish", interrupt)
    with pytest.raises(KeyboardInterrupt):
        translate(work, prepared, job, OpenAIProvider(limits, journal, allow_network=True))
    assert work.read(BOOK, Book) == prepared
    saved = work.read(BUDGET_FILE, BookBudget)
    assert saved.attempts[0].outcome == "reserved"
    resumed = BudgetJournal(work, saved)
    translate(
        work,
        prepared,
        job.model_copy(update={"batches": [batch]}),
        OpenAIProvider(limits, resumed, allow_network=True),
    )
    assert len(opened) == 1
    assert work.read(BUDGET_FILE, BookBudget).accounted_usd == Decimal("0.000168")
    assert next(work.read(BOOK, Book).paragraphs()).translation_status == "translated"


def test_api_budget_preflight_has_no_side_effects(
    monkeypatch: pytest.MonkeyPatch,
    prepared: Book,
    work: Workspace,
) -> None:
    from typer.testing import CliRunner

    from babel_quill.cli import app
    from babel_quill.translation.providers import openai

    def unexpected_transport(*args, **kwargs):
        pytest.fail("Le prévol ne doit ouvrir aucune connexion")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(openai, "build_opener", unexpected_transport)
    runner = CliRunner()
    command = ["--workspace", str(work.root), "translate", "--model", "test"]
    without_budget = runner.invoke(app, [*command, "--allow-network"])
    assert isinstance(without_budget.exception, ValueError)
    assert "--budget" in str(without_budget.exception)
    args = [
        *command,
        "--budget",
        "0.5",
        "--input-per-million",
        "2",
        "--output-per-million",
        "4",
        "--allow-network",
    ]
    estimate = runner.invoke(app, [*args, "--dry-run"])
    assert estimate.exit_code == 0 and "0.500000 USD" in estimate.output
    assert isinstance(runner.invoke(app, args).exception, ValueError)
    assert not work.path(BUDGET_FILE).exists()
    assert work.read(BOOK, Book) == prepared


def test_cli_reuses_book_cap_across_invocations(
    monkeypatch: pytest.MonkeyPatch,
    prepared: Book,
    work: Workspace,
) -> None:
    import io
    import json

    from typer.testing import CliRunner

    from babel_quill.cli import app
    from babel_quill.translation.providers import openai

    first = plan(prepared, Rules(), "faithful").batches[0]
    opened = []

    class Response(io.BytesIO):
        headers = {}

    class Opener:
        def open(self, request, timeout):
            opened.append(request)
            return Response(
                json.dumps(
                    {
                        "choices": [
                            {
                                "message": {"content": answer(first)[0].model_dump_json()},
                                "finish_reason": "stop",
                            }
                        ],
                        "model": "actual-model",
                    }
                ).encode()
            )

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(openai, "build_opener", lambda _: Opener())
    runner = CliRunner()
    command = ["--workspace", str(work.root), "translate", "--allow-network"]
    arguments = [
        "--model",
        "test",
        "--budget",
        "0.0025",
        "--input-per-million",
        "0",
        "--output-per-million",
        "1",
    ]
    first_run = runner.invoke(app, [*command, *arguments])
    assert isinstance(first_run.exception, LimitReached)
    assert "Budget de l’ouvrage" in str(first_run.exception)
    assert next(work.read(BOOK, Book).paragraphs()).translation_status == "translated"
    resumed = runner.invoke(app, command)
    assert isinstance(resumed.exception, LimitReached)
    assert "Budget de l’ouvrage" in str(resumed.exception)
    assert len(opened) == 1
    assert work.read(BUDGET_FILE, BookBudget).remaining_usd == 0
    lowered = runner.invoke(app, [*command, "--budget", "0.001"])
    assert isinstance(lowered.exception, LimitReached)
    assert len(opened) == 1
    assert work.read(BUDGET_FILE, BookBudget).cap_usd == Decimal("0.001")
