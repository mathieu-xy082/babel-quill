import hashlib
import json
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from babel_quill.config import GlossaryEntry
from babel_quill.models.document import (
    LEGACY_PAIR,
    Hash,
    Identifier,
    LanguagePair,
    Model,
    NonEmpty,
    ProviderMetadata,
    digest,
)
from babel_quill.models.language import LANGTAG
from babel_quill.storage.local import Workspace
from babel_quill.translation.glossary import select_terms
from babel_quill.translation.jobs import Batch, Result, Results, match

PROMPT_VERSION = "hy-mt3-faithful-1"
MULTILINGUAL_PROMPT_VERSION = "hy-mt3-faithful-2"
SAMPLING = {"temperature": 0.7, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05, "seed": 42}
SUPPORTED_PAIRS = {
    ("ru", "fr"): ("Russian", "French"),
    ("de", "en"): ("German", "English"),
    ("ja", "en"): ("Japanese", "English"),
}
SCRIPTS = {"ru": "cyrl", "fr": "latn", "de": "latn", "en": "latn", "ja": "jpan"}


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


class Checkpoint(Model):
    results: Results
    metadata: ProviderMetadata


def hymt_languages(pair: LanguagePair) -> tuple[str, str]:
    source, target = pair.source_language, pair.target_language
    bases = source.split("-", 1)[0], target.split("-", 1)[0]
    names = SUPPORTED_PAIRS.get(bases)
    if names and all(
        (match := LANGTAG.fullmatch(tag.lower())) and match["script"] in (None, SCRIPTS[base])
        for tag, base in zip((source, target), bases, strict=True)
    ):
        return names
    supported = ", ".join(f"{src} → {dst}" for src, dst in SUPPORTED_PAIRS)
    raise ValueError(f"Couple Hy‑MT3 indisponible : {source} → {target} · Couples : {supported}")


def completion_payload(
    model: str,
    max_tokens: int,
    source_text: str,
    glossary: dict[str, str],
    *,
    pair: LanguagePair = LEGACY_PAIR,
) -> dict[str, object]:
    source, target = hymt_languages(pair)
    # Keep glossary instructions before the source, as in Tencent's terminology prompt.
    prompt = f"Translate the following {source} text into {target}. Return only the translation."
    if glossary:
        terms = "\n".join(
            f"{term} translates to {translation}" for term, translation in glossary.items()
        )
        prompt = f"Reference the following translations:\n{terms}\n\n{prompt}"
    return {
        "model": model,
        "messages": [{"role": "user", "content": f"{prompt}\n\n{source_text}"}],
        "max_tokens": max_tokens,
        **SAMPLING,
        "cache_prompt": False,
    }


def matching_terms(batch: Batch, source_text: str) -> dict[str, str]:
    entries = (
        GlossaryEntry.model_validate(entry)
        for entry in batch.context.glossary
        if isinstance(entry.get("source_term", entry.get("russian")), str)
        and isinstance(entry.get("preferred"), str)
    )
    japanese = batch.pair.source_language.split("-", 1)[0] == "ja"
    return select_terms(source_text, entries, standalone_forms=not japanese)


def verify_weights(settings: LlamaSettings) -> None:
    with settings.model_path.expanduser().open("rb") as model:
        if hashlib.file_digest(model, "sha256").hexdigest() != settings.model_sha256:
            raise ValueError("L’empreinte SHA‑256 des poids GGUF diffère de la configuration")


class LlamaCppProvider:
    def __init__(
        self,
        work: Workspace,
        settings: LlamaSettings,
        *,
        api_key: str | None = None,
        verified_placement: dict[str, int | str] | None = None,
    ) -> None:
        self.settings = settings
        self.api_key = api_key
        self.checkpoints = Workspace(work.path("llama-checkpoints"))
        if verified_placement is None:
            verify_weights(settings)
        server = ServerProperties.model_validate(self.request("/props"))
        if server.build_info.split("-", 1)[0] != settings.runtime_build:
            raise ValueError(f"Version de llama-server inattendue : {server.build_info}")
        if server.model_path.resolve() != settings.model_path.expanduser().resolve():
            raise ValueError("Le fichier GGUF chargé par llama-server diffère de la configuration")
        if server.default_generation_settings.n_ctx != settings.context_tokens:
            raise ValueError("Le contexte de llama-server diffère de la configuration")
        self.configuration: dict[str, int | float | str] = {
            "runtime": server.build_info,
            "model_sha256": settings.model_sha256,
            "context_tokens": settings.context_tokens,
            "output_tokens": settings.output_tokens,
            **SAMPLING,
            **(verified_placement or {}),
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

    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        if batch.stage != "faithful" or len(batch.items) != 1:
            raise ValueError("Le fournisseur local attend une seule unité de première passe")
        item = batch.items[0]
        pair = batch.pair
        payload = completion_payload(
            self.settings.model,
            self.settings.output_tokens,
            item.source_text,
            matching_terms(batch, item.source_text),
            pair=pair,
        )
        prompt_version = PROMPT_VERSION if pair == LEGACY_PAIR else MULTILINGUAL_PROMPT_VERSION
        configuration = self.configuration
        if pair != LEGACY_PAIR:
            configuration = {
                **configuration,
                "source_language": pair.source_language,
                "target_language": pair.target_language,
            }
        key = digest(
            json.dumps([prompt_version, batch.fingerprint(), self.settings.model, configuration])
        )
        name = f"request-{key}.json"
        if self.checkpoints.path(name).exists():
            saved = self.checkpoints.read(name, Checkpoint)
            match(batch.items, saved.results)
            if saved.metadata.input_hash != batch.fingerprint():
                raise ValueError("Point de reprise llama.cpp incohérent avec le lot")
            return saved.results, saved.metadata

        try:
            completion = Completion.model_validate(self.request("/v1/chat/completions", payload))
            choice = completion.choices[0]
            if completion.model != self.settings.model:
                raise ValueError("Le serveur a répondu avec un autre alias de modèle")
            if choice.finish_reason != "stop":
                raise ValueError(f"Génération tronquée ou interrompue ({choice.finish_reason})")
            text = (choice.message.content or "").strip()
            if not text:
                raise ValueError("Traduction vide")
        except ValueError as exc:
            raise ValueError(f"{item.id} : {exc}") from exc

        issues = []
        words = len(item.source_text.split())
        if (
            pair.source_language.split("-", 1)[0] != "ja"
            and words >= 20
            and len(text.split()) * 4 < words
        ):
            issues.append("Traduction très courte par rapport à la source. Vérifier les omissions.")
        results = Results(results=[Result(id=item.id, text=text, issues=issues)])
        metadata = ProviderMetadata(
            provider="llama-cpp",
            model=completion.model,
            ai_assisted=True,
            prompt_version=prompt_version,
            input_hash=batch.fingerprint(),
            configuration=configuration,
            request_id=completion.id,
            input_tokens=completion.usage.prompt_tokens if completion.usage else None,
            output_tokens=completion.usage.completion_tokens if completion.usage else None,
        )
        self.checkpoints.save(name, Checkpoint(results=results, metadata=metadata))
        return results, metadata
