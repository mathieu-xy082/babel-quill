"""Hy-MT3 prompts, first-pass translation and resumable model responses."""

import json

from babel_quill.config import GlossaryEntry
from babel_quill.contracts.profile import PROFILE
from babel_quill.models.document import LEGACY_PAIR, LanguagePair, Model, ProviderMetadata, digest
from babel_quill.storage.local import Workspace
from babel_quill.translation.glossary import select_terms
from babel_quill.translation.jobs import Batch, Result, Results, match
from babel_quill.translation.providers.hymt_languages import hymt_languages, uses_word_spaces
from babel_quill.translation.providers.llama_cpp import LlamaCppClient

GENERATION = PROFILE["generation"]
PROMPT_VERSION = GENERATION["legacy_prompt_version"]
MULTILINGUAL_PROMPT_VERSION = GENERATION["multilingual_prompt_version"]
SAMPLING = GENERATION["sampling"]


def prompt_version_for(pair: LanguagePair) -> str:
    tags = [pair.source_language, pair.target_language]
    return PROMPT_VERSION if tags == GENERATION["legacy_pair"] else MULTILINGUAL_PROMPT_VERSION


class Checkpoint(Model):
    results: Results
    metadata: ProviderMetadata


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
    prompt = GENERATION["translation"].format(source=source, target=target)
    if glossary:
        terms = "\n".join(
            GENERATION["glossary_entry"].format(term=term, translation=translation)
            for term, translation in glossary.items()
        )
        prompt = f"{GENERATION['glossary_header']}\n{terms}\n\n{prompt}"
    return {
        "model": model,
        "messages": [{"role": GENERATION["role"], "content": f"{prompt}\n\n{source_text}"}],
        "max_tokens": max_tokens,
        **SAMPLING,
        "cache_prompt": GENERATION["cache_prompt"],
    }


def matching_terms(batch: Batch, source_text: str) -> dict[str, str]:
    entries = (
        GlossaryEntry.model_validate(entry)
        for entry in batch.context.glossary
        if isinstance(entry.get("source_term", entry.get("russian")), str)
        and isinstance(entry.get("preferred"), str)
    )
    return select_terms(
        source_text, entries, standalone_forms=uses_word_spaces(batch.pair.source_language)
    )


class HyMTProvider:
    def __init__(self, work: Workspace, client: LlamaCppClient) -> None:
        self.client = client
        self.checkpoints = Workspace(work.path("llama-checkpoints"))
        # Preserve the serialization order used by existing checkpoint keys.
        self.configuration = {**client.server_configuration, **SAMPLING, **client.placement}

    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        if batch.stage != "faithful" or len(batch.items) != 1:
            raise ValueError("Le fournisseur local attend une seule unité de première passe")
        item = batch.items[0]
        pair = batch.pair
        payload = completion_payload(
            self.client.settings.model,
            self.client.settings.output_tokens,
            item.source_text,
            matching_terms(batch, item.source_text),
            pair=pair,
        )
        prompt_version = prompt_version_for(pair)
        configuration = self.configuration
        if pair != LEGACY_PAIR:
            configuration = {
                **configuration,
                "source_language": pair.source_language,
                "target_language": pair.target_language,
            }
        key = digest(
            json.dumps(
                [prompt_version, batch.fingerprint(), self.client.settings.model, configuration]
            )
        )
        name = f"request-{key}.json"
        if self.checkpoints.path(name).exists():
            saved = self.checkpoints.read(name, Checkpoint)
            match(batch.items, saved.results)
            if saved.metadata.input_hash != batch.fingerprint():
                raise ValueError("Point de reprise llama.cpp incohérent avec le lot")
            return saved.results, saved.metadata

        try:
            completion = self.client.complete(payload)
            choice = completion.choices[0]
            if completion.model != self.client.settings.model:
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
            uses_word_spaces(pair.source_language)
            and uses_word_spaces(pair.target_language)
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
