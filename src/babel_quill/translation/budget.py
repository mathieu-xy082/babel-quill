"""A durable USD budget for the OpenAI requests of one local book."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from babel_quill.models.document import Hash, Identifier, Model, ProviderMetadata, Text
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import Results

BUDGET_FILE = "openai-budget.json"

USD = Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=6)]
Rate = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=6)]
Tokens = Annotated[int, Field(ge=0, strict=True)]


class LimitReached(ValueError):
    pass


class Volume(Model):
    input_tokens: Tokens
    output_tokens: Tokens


class Rates(Model):
    input_per_million: Rate
    output_per_million: Rate

    def cost(self, volume: Volume) -> Decimal:
        return (
            self.input_per_million * volume.input_tokens
            + self.output_per_million * volume.output_tokens
        ) / Decimal(1_000_000)


class Attempt(Model):
    request_hash: Hash
    model: Text
    rates: Rates
    reserved: Volume
    started_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    outcome: Literal["reserved", "failed", "completed"] = "reserved"
    usage: Volume | None = None
    request_id: Text | None = None

    @property
    def accounted_usd(self) -> Decimal:
        return self.rates.cost(self.usage or self.reserved)


class BookBudget(Model):
    schema_version: Literal[1] = 1
    book_id: Identifier
    cap_usd: USD
    model: Text
    rates: Rates
    attempts: list[Attempt] = Field(default_factory=list)

    @property
    def accounted_usd(self) -> Decimal:
        return sum((attempt.accounted_usd for attempt in self.attempts), Decimal(0))

    @property
    def remaining_usd(self) -> Decimal:
        return self.cap_usd - self.accounted_usd


class Checkpoint(Model):
    schema_version: Literal[1] = 1
    attempt_index: int = Field(ge=0)
    results: Results
    metadata: ProviderMetadata


def load_budget(work: Workspace, book_id: str) -> BookBudget | None:
    if not work.path(BUDGET_FILE).exists():
        return None
    state = work.read(BUDGET_FILE, BookBudget)
    if state.book_id != book_id:
        raise ValueError("Le budget OpenAI appartient à un autre ouvrage")
    return state


class BudgetJournal:
    """The CLI holds the workspace lock during reads, reservations and updates."""

    def __init__(self, work: Workspace, state: BookBudget) -> None:
        self.work = work
        self.state = state

    def persist(self) -> None:
        self.work.save(BUDGET_FILE, self.state)

    def _save(self, attempts: list[Attempt]) -> None:
        state = self.state.model_copy(update={"attempts": attempts})
        self.work.save(BUDGET_FILE, state)
        self.state = state

    def reserve(self, request_hash: str, volume: Volume) -> int:
        cost = self.state.rates.cost(volume)
        if cost > self.state.remaining_usd:
            raise LimitReached(
                f"Budget de l’ouvrage atteint : {self.state.remaining_usd:.6f} USD disponibles, "
                f"{cost:.6f} USD à réserver"
            )
        index = len(self.state.attempts)
        attempt = Attempt(
            request_hash=request_hash,
            model=self.state.model,
            rates=self.state.rates,
            reserved=volume,
        )
        self._save([*self.state.attempts, attempt])
        return index

    def finish(
        self,
        index: int,
        outcome: Literal["failed", "completed"],
        usage: Volume | None,
        request_id: str | None,
    ) -> None:
        attempts = self.state.attempts.copy()
        attempt = attempts[index]
        attempts[index] = attempt.model_copy(
            update={
                "outcome": outcome,
                "usage": usage,
                "request_id": request_id,
            }
        )
        if attempts[index] != attempt:
            self._save(attempts)

    def checkpoint(self, request_hash: str, checkpoint: Checkpoint) -> None:
        self.work.save(self._result_name(request_hash), checkpoint)

    def read_checkpoint(self, request_hash: str) -> Checkpoint | None:
        name = self._result_name(request_hash)
        if not self.work.path(name).exists():
            return None
        saved = self.work.read(name, Checkpoint)
        index = saved.attempt_index
        if (
            index >= len(self.state.attempts)
            or self.state.attempts[index].request_hash != request_hash
            or self.state.attempts[index].outcome == "failed"
        ):
            raise ValueError("Point de reprise OpenAI incohérent avec le journal du budget")
        return saved

    @staticmethod
    def _result_name(request_hash: str) -> str:
        return f"openai-result-{request_hash}.json"
