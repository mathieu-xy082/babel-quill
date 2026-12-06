from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ruslit.config import GlossaryEntry, Rules
from ruslit.models.document import PASSES, Bibliography, Book, ProviderMetadata
from ruslit.pipeline.workflow import BOOK, approve, import_results, translate
from ruslit.storage.local import Workspace
from ruslit.translation.jobs import Batch, Result, Results, plan, split_text
from ruslit.translation.providers.openai import LimitReached, Limits, OpenAIProvider, ProviderError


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
            assert all(i.previous_french for b in resumed.batches for i in b.items)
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


def test_openai_reserves_retries_against_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    limits = Limits(requests=1, input_per_million=2, output_per_million=4)
    with pytest.raises(ValueError, match="autorisation"):
        OpenAIProvider("test", limits, allow_network=False)
    provider = OpenAIProvider("test", limits, allow_network=True)
    provider.reserve(100)
    with pytest.raises(LimitReached):
        provider.reserve(100)
    assert limits.cost(100, 2500) == 0.0102


def test_long_paragraph_roundtrip(
    tmp_path: Path,
    work: Workspace,
    metadata: "Bibliography",
) -> None:
    from ruslit.pipeline.workflow import build_book, clean_source, import_source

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
    assert "".join(item.russian for batch in job.batches for item in batch.items) == russian.strip()
    results = Results(
        results=[
            Result(id=item.id, text=f"Partie {item.part}.")
            for batch in job.batches
            for item in batch.items
        ]
    )
    finished = import_results(work, book, job, results, label="test", assisted=False)
    assert len(list(finished.paragraphs())) == 1
    assert next(finished.paragraphs()).translation_fr == " ".join(
        f"Partie {i}." for i in range(1, len(results.results) + 1)
    )
    with pytest.raises(ValueError, match="périmée"):
        import_results(work, finished, job, results, label="test", assisted=False)


def test_openai_transport(monkeypatch: pytest.MonkeyPatch, prepared: Book) -> None:
    import io
    import json
    from urllib.error import HTTPError

    from ruslit.translation.providers import openai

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
    provider = OpenAIProvider("test-model", Limits(requests=3), allow_network=True)
    results, details = provider.translate(batch)
    assert provider.requests == 3 and sleeps == [1, 2]
    payload, timeout = requests[0]
    assert "tools" not in payload and timeout > 0
    assert payload["messages"][1]["role"] == "user"
    assert details.request_id == "request-123" and details.input_hash == batch.fingerprint()
    assert details.input_tokens == 23 and details.model == "actual-model"
    assert results == answer(batch)[0]
