import json
import math
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import Field, SecretStr

from ruslit.models.document import Model, ProviderMetadata
from ruslit.translation.jobs import PROMPT_VERSION, Batch, Results, match


class NoRedirect(HTTPRedirectHandler):
    max_redirections = 0


class Limits(Model):
    requests: int = Field(gt=0)
    context_tokens: int = Field(default=16000, gt=0)
    output_tokens: int = Field(default=2500, gt=0)
    total_tokens: int = Field(default=25000, gt=0)
    timeout: float = Field(default=60, gt=0)
    attempts: int = Field(default=3, ge=1, le=5)
    budget: float | None = Field(default=None, gt=0)
    input_per_million: float | None = Field(default=None, ge=0)
    output_per_million: float | None = Field(default=None, ge=0)

    def cost(self, inbound: int, outbound: int) -> float | None:
        if self.input_per_million is None or self.output_per_million is None:
            return None
        return (inbound * self.input_per_million + outbound * self.output_per_million) / 1e6


class LimitReached(ValueError):
    pass


class ProviderError(ValueError):
    pass


class OpenAIProvider:
    def __init__(self, model: str, limits: Limits, *, allow_network: bool) -> None:
        if not allow_network:
            raise ValueError("L’API nécessite une autorisation explicite (--allow-network)")
        if not model.strip():
            raise ValueError("Un modèle OpenAI doit être configuré")
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ValueError("OPENAI_API_KEY absent")
        if limits.budget is not None and limits.cost(1, 1) is None:
            raise ValueError("Configurer les deux tarifs pour appliquer un budget")
        self.key = SecretStr(key)
        self.model = model
        self.limits = limits
        self.requests = 0
        self.reserved_input = 0
        self.reserved_output = 0

    def reserve(self, inbound: int) -> None:
        outbound = self.limits.output_tokens
        if inbound + outbound > self.limits.context_tokens:
            raise LimitReached("La requête dépasse la fenêtre de contexte configurée")
        next_in, next_out = self.reserved_input + inbound, self.reserved_output + outbound
        cost = self.limits.cost(next_in, next_out)
        if (
            self.requests >= self.limits.requests
            or next_in + next_out > self.limits.total_tokens
            or (
                cost is not None
                and self.limits.budget is not None
                and (cost > self.limits.budget and not math.isclose(cost, self.limits.budget))
            )
        ):
            raise LimitReached("Limite de requêtes, de tokens ou de budget atteinte")
        self.requests += 1
        self.reserved_input, self.reserved_output = next_in, next_out

    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        payload = {
            "model": self.model,
            "messages": batch.messages(),
            "max_completion_tokens": self.limits.output_tokens,
            "response_format": {"type": "json_object"},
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
        failure = "Échec de la requête"
        for attempt in range(self.limits.attempts):
            self.reserve(batch.volume())
            try:
                with build_opener(NoRedirect()).open(
                    request, timeout=self.limits.timeout
                ) as response:
                    envelope = json.load(response)
                    request_id = response.headers.get("x-request-id")
                choice = envelope["choices"][0]
                if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                    raise ValueError("Réponse interrompue ou refusée")
                results = Results.model_validate_json(choice["message"]["content"])
                match(batch.items, results)
                usage = envelope.get("usage") or {}
                return results, ProviderMetadata(
                    provider="openai",
                    model=envelope["model"],
                    ai_assisted=True,
                    prompt_version=PROMPT_VERSION,
                    input_hash=batch.fingerprint(),
                    configuration={
                        "requested_model": self.model,
                        **{
                            key: value
                            for key, value in self.limits.model_dump().items()
                            if value is not None
                        },
                    },
                    request_id=request_id,
                    input_tokens=usage.get("prompt_tokens"),
                    output_tokens=usage.get("completion_tokens"),
                )
            except HTTPError as exc:
                failure = f"API OpenAI : HTTP {exc.code}"
                if exc.code not in (408, 429) and not 500 <= exc.code < 600:
                    break
            except (TimeoutError, URLError, OSError):
                failure = "API OpenAI : erreur réseau ou délai dépassé"
            except (ValueError, KeyError, TypeError, IndexError):
                failure = "API OpenAI : réponse invalide, incomplète ou refusée"
            if attempt + 1 < self.limits.attempts:
                time.sleep(2**attempt)
        raise ProviderError(failure)
