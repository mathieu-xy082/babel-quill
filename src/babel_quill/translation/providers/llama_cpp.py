"""HTTP client for a llama.cpp server on the loopback interface."""

import hashlib
import json
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from babel_quill.models.document import Hash, Identifier, Model, NonEmpty


class LlamaSettings(Model):
    model: NonEmpty = "hy-mt3-1.8b-q4-k-m"
    model_path: Path
    model_sha256: Hash
    runtime_build: Identifier = "b12977"
    port: int = Field(default=8080, ge=1, le=65535)
    context_tokens: int = Field(default=2048, gt=0)
    output_tokens: int = Field(default=768, gt=0)
    timeout: float = Field(default=120, gt=0)

    @model_validator(mode="after")
    def check_context(self) -> "LlamaSettings":
        if self.output_tokens >= self.context_tokens:
            raise ValueError("Réserver une partie du contexte au texte d’entrée")
        return self


class GenerationSettings(BaseModel):
    n_ctx: int


class ServerProperties(BaseModel):
    model_path: Path
    build_info: str
    default_generation_settings: GenerationSettings


class Message(BaseModel):
    content: str | None = None


class Choice(BaseModel):
    message: Message
    finish_reason: str


class Usage(BaseModel):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)


class Completion(BaseModel):
    model: str
    id: str | None = None
    choices: list[Choice] = Field(min_length=1, max_length=1)
    usage: Usage | None = None


class ModelIntegrityError(ValueError):
    pass


def verify_weights(settings: LlamaSettings) -> None:
    with settings.model_path.expanduser().open("rb") as model:
        if hashlib.file_digest(model, "sha256").hexdigest() != settings.model_sha256:
            raise ModelIntegrityError(
                "L’empreinte SHA‑256 des poids GGUF diffère de la configuration"
            )


class LlamaCppClient:
    def __init__(
        self,
        settings: LlamaSettings,
        *,
        api_key: str | None = None,
        verified_placement: dict[str, int | str] | None = None,
    ) -> None:
        self.settings = settings
        self.api_key = api_key
        self.placement = dict(verified_placement or {})
        if verified_placement is None:
            verify_weights(settings)
        server = ServerProperties.model_validate(self.request("/props"))
        if server.build_info.split("-", 1)[0] != settings.runtime_build:
            raise ValueError(f"Version de llama-server inattendue : {server.build_info}")
        if server.model_path.resolve() != settings.model_path.expanduser().resolve():
            raise ValueError("Le fichier GGUF chargé par llama-server diffère de la configuration")
        if server.default_generation_settings.n_ctx != settings.context_tokens:
            raise ValueError("Le contexte de llama-server diffère de la configuration")
        self.server_configuration: dict[str, int | float | str] = {
            "runtime": server.build_info,
            "model_sha256": settings.model_sha256,
            "context_tokens": settings.context_tokens,
            "output_tokens": settings.output_tokens,
        }

    def request(self, route: str, payload: dict[str, object] | None = None) -> object:
        # A fixed loopback address also bypasses environment proxies and redirects.
        connection = HTTPConnection("127.0.0.1", self.settings.port, timeout=self.settings.timeout)
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            if payload is None:
                connection.request("GET", route, headers=headers)
            else:
                connection.request(
                    "POST",
                    route,
                    body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={**headers, "Content-Type": "application/json"},
                )
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(f"llama-server a renvoyé le statut HTTP {response.status}")
            return json.load(response)
        except (OSError, HTTPException, json.JSONDecodeError, UnicodeError) as exc:
            raise ValueError(
                f"Échange impossible avec llama-server sur le port {self.settings.port}"
            ) from exc
        finally:
            connection.close()

    def complete(self, payload: dict[str, object]) -> Completion:
        return Completion.model_validate(self.request("/v1/chat/completions", payload))
