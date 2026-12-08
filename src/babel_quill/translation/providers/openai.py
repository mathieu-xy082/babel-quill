import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import Field, SecretStr

from babel_quill.models.document import Model, ProviderMetadata, digest
from babel_quill.translation.budget import BudgetJournal, Checkpoint, LimitReached, Volume
from babel_quill.translation.jobs import PROMPT_VERSION, Batch, Results, match

SERVICE_TIER = "default"


class NoRedirect(HTTPRedirectHandler):
    max_redirections = 0


class Limits(Model):
    requests: int = Field(gt=0)
    context_tokens: int = Field(default=16000, gt=0)
    output_tokens: int = Field(default=2500, gt=0)
    total_tokens: int = Field(default=25000, gt=0)
    timeout: float = Field(default=60, gt=0)
    attempts: int = Field(default=3, ge=1, le=5)


class ProviderError(ValueError):
    pass


def reported_usage(inbound: object, outbound: object) -> Volume | None:
    if type(inbound) is int and type(outbound) is int and min(inbound, outbound) >= 0:
        return Volume(input_tokens=inbound, output_tokens=outbound)
    return None


def request_fingerprint(batch: Batch, model: str, output_tokens: int) -> str:
    return digest(json.dumps([batch.fingerprint(), model, output_tokens, SERVICE_TIER]))


class OpenAIProvider:
    def __init__(
        self,
        limits: Limits,
        journal: BudgetJournal,
        *,
        allow_network: bool,
    ) -> None:
        if not allow_network:
            raise ValueError("L’API nécessite une autorisation explicite (--allow-network)")
        if not journal.state.model.strip():
            raise ValueError("Un modèle OpenAI doit être configuré")
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not key:
            raise ValueError("OPENAI_API_KEY absent")
        self.key = SecretStr(key)
        self.model = journal.state.model
        self.journal = journal
        self.limits = limits
        self.requests = 0
        self.reserved_tokens = 0

    def reserve(self, request_hash: str, volume: Volume) -> int:
        tokens = volume.input_tokens + volume.output_tokens
        if tokens > self.limits.context_tokens:
            raise LimitReached("La requête dépasse la fenêtre de contexte configurée")
        if self.requests >= self.limits.requests or (
            self.reserved_tokens + tokens > self.limits.total_tokens
        ):
            raise LimitReached("Limite de requêtes ou de tokens de cette invocation atteinte")
        index = self.journal.reserve(request_hash, volume)
        self.requests += 1
        self.reserved_tokens += tokens
        return index

    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        fingerprint = request_fingerprint(batch, self.model, self.limits.output_tokens)
        if saved := self.journal.read_checkpoint(fingerprint):
            match(batch.items, saved.results)
            metadata = saved.metadata
            if metadata.input_hash != batch.fingerprint():
                raise ValueError("Point de reprise OpenAI incohérent avec le lot")
            self.journal.finish(
                saved.attempt_index,
                "completed",
                reported_usage(metadata.input_tokens, metadata.output_tokens),
                metadata.request_id,
            )
            return saved.results, metadata

        payload = {
            "model": self.model,
            "messages": batch.messages(),
            "max_completion_tokens": self.limits.output_tokens,
            "response_format": {"type": "json_object"},
            "service_tier": SERVICE_TIER,
            "store": False,
        }
        request = Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.key.get_secret_value()}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        volume = Volume(input_tokens=batch.volume(), output_tokens=self.limits.output_tokens)
        failure = "Échec de la requête"
        for attempt in range(self.limits.attempts):
            index = self.reserve(fingerprint, volume)
            usage = None
            request_id = None
            retry = True
            try:
                with build_opener(NoRedirect()).open(
                    request, timeout=self.limits.timeout
                ) as response:
                    request_id = response.headers.get("x-request-id")
                    envelope = json.load(response)
                if not isinstance(envelope, dict):
                    raise ValueError("Réponse inattendue")
                raw_usage = envelope.get("usage")
                if isinstance(raw_usage, dict):
                    usage = reported_usage(
                        raw_usage.get("prompt_tokens"),
                        raw_usage.get("completion_tokens"),
                    )
                choice = envelope["choices"][0]
                if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                    raise ValueError("Réponse interrompue ou refusée")
                results = Results.model_validate_json(choice["message"]["content"])
                match(batch.items, results)
                metadata = ProviderMetadata(
                    provider="openai",
                    model=envelope["model"],
                    ai_assisted=True,
                    prompt_version=PROMPT_VERSION,
                    input_hash=batch.fingerprint(),
                    configuration={
                        "requested_model": self.model,
                        "service_tier": SERVICE_TIER,
                        **self.limits.model_dump(),
                    },
                    request_id=request_id,
                    input_tokens=usage.input_tokens if usage else None,
                    output_tokens=usage.output_tokens if usage else None,
                )
            except HTTPError as exc:
                request_id = exc.headers.get("x-request-id") if exc.headers else None
                exc.close()
                failure = f"API OpenAI : HTTP {exc.code}"
                retry = exc.code in (408, 429) or 500 <= exc.code < 600
            except (TimeoutError, URLError, OSError):
                failure = "API OpenAI : erreur réseau ou délai dépassé"
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                failure = "API OpenAI : réponse invalide, incomplète ou refusée"
            else:
                self.journal.checkpoint(
                    fingerprint,
                    Checkpoint(attempt_index=index, results=results, metadata=metadata),
                )
                self.journal.finish(index, "completed", usage, request_id)
                return results, metadata

            self.journal.finish(index, "failed", usage, request_id)
            if not retry:
                break
            if attempt + 1 < self.limits.attempts:
                time.sleep(2**attempt)
        raise ProviderError(failure)
