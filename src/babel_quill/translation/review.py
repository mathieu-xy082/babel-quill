import json
import time
from collections.abc import Iterable
from contextlib import ExitStack
from typing import Literal

from pydantic import Field

from babel_quill.config import Rules
from babel_quill.models.document import (
    LEGACY_PAIR,
    Book,
    Hash,
    Identifier,
    Issue,
    Model,
    ProviderMetadata,
    Revision,
    digest,
)
from babel_quill.storage.local import Workspace
from babel_quill.translation.glossary import select_terms
from babel_quill.translation.glossary_build import with_generated_glossary
from babel_quill.translation.jobs import replace_paragraphs
from babel_quill.translation.providers.llama_cpp import SAMPLING, LlamaCppProvider
from babel_quill.translation.review_alerts import Alert, alerts_for, repair_percent
from babel_quill.translation.review_config import ReviewSettings
from babel_quill.translation.review_model import (
    REVIEW_PROMPT,
    Decision,
    InvalidReview,
    propose,
    review_provider,
)

REVIEW_REPORT = "local-review.json"


class ReviewStep(Model):
    decision: Decision
    metadata: ProviderMetadata
    seconds: float = Field(ge=0)


class ReviewOutcome(Model):
    id: Identifier
    source_hash: Hash
    translation_model: str = ""
    initial: str | None = None
    initial_alerts: list[Alert]
    deterministic: str | None = None
    corrected: str | None = None
    final: str | None = None
    open_alerts: list[Alert]
    correction: ReviewStep | None = None
    verification: ReviewStep | None = None


class ReviewReport(Model):
    book_id: Identifier
    passages: list[ReviewOutcome]


def check_stage(
    checkpoints: Workspace,
    provider: LlamaCppProvider,
    stage: Literal["correct", "verify"],
    russian: str,
    french: str,
    alerts: list[Alert],
    terms: dict[str, str],
    previous: str,
) -> ReviewStep:
    config = {key: value for key, value in provider.configuration.items() if key not in SAMPLING}
    config.update({"temperature": 0.0, "seed": 42, "stage": stage})
    key = digest(
        json.dumps(
            [
                REVIEW_PROMPT,
                provider.settings.model,
                config,
                russian,
                french,
                previous,
                [alert.model_dump() for alert in alerts],
                terms,
            ],
            ensure_ascii=False,
        )
    )
    checkpoint = f"{key}.json"
    if checkpoints.path(checkpoint).exists():
        saved = checkpoints.read(checkpoint, ReviewStep)
        if saved.metadata.input_hash != key:
            raise ValueError("Point de reprise de relecture incohérent")
        return saved
    start = time.monotonic()
    try:
        answer, completion = propose(
            provider,
            stage=stage,
            russian=russian,
            french=french,
            previous_french=previous,
            alerts=[alert.detail for alert in alerts],
            terms=terms,
        )
    except InvalidReview as error:
        answer = Decision(action="uncertain", before="", after="", reason=str(error))
        completion = None
    step = ReviewStep(
        decision=answer,
        seconds=time.monotonic() - start,
        metadata=ProviderMetadata(
            provider="llama-cpp-review",
            model=provider.settings.model,
            ai_assisted=True,
            prompt_version=REVIEW_PROMPT,
            input_hash=key,
            configuration=config,
            request_id=completion.id if completion else None,
            input_tokens=completion.usage.prompt_tokens
            if completion and completion.usage
            else None,
            output_tokens=completion.usage.completion_tokens
            if completion and completion.usage
            else None,
        ),
    )
    checkpoints.save(checkpoint, step)
    return step


def apply_checked(
    step: ReviewStep,
    russian: str,
    french: str,
    current: list[Alert],
    terms: dict[str, str],
    verse: bool,
) -> tuple[str, list[Alert]]:
    try:
        changed = step.decision.apply(french)
    except ValueError:
        return french, current
    if french == changed:
        return french, [] if step.decision.action == "keep" else current
    updated = alerts_for(russian, changed, terms, verse=verse)
    known = {(alert.kind, alert.russian) for alert in current}
    if len(updated) >= len(current) or any(
        (alert.kind, alert.russian) not in known for alert in updated
    ):
        return french, current
    return changed, updated


def review_passage(
    checkpoints: Workspace,
    provider: LlamaCppProvider | None,
    *,
    identifier: str,
    russian: str,
    french: str | None,
    terms: dict[str, str],
    model: str = "",
    verse: bool = False,
) -> ReviewOutcome:
    initial = alerts_for(russian, french, terms, verse=verse)
    outcome = ReviewOutcome(
        id=identifier,
        source_hash=digest(russian),
        translation_model=model,
        initial=french,
        initial_alerts=initial,
        final=french,
        open_alerts=initial,
    )
    if not french or not french.strip() or not initial:
        return outcome
    deterministic = repair_percent(russian, french)
    current = alerts_for(russian, deterministic, terms, verse=verse)
    corrected = deterministic
    correction = verification = None
    if provider is not None and current:
        correction = check_stage(
            checkpoints,
            provider,
            "correct",
            russian,
            deterministic,
            current,
            terms,
            french,
        )
        corrected, current = apply_checked(
            correction, russian, deterministic, current, terms, verse
        )
    final = corrected
    if provider is not None and (corrected != french or current):
        verification = check_stage(
            checkpoints,
            provider,
            "verify",
            russian,
            corrected,
            current,
            terms,
            french,
        )
        final, current = apply_checked(verification, russian, corrected, current, terms, verse)
        if verification.decision.action != "keep" and corrected != french and final == corrected:
            final, current = french, initial
    return outcome.model_copy(
        update={
            "deterministic": deterministic,
            "corrected": corrected,
            "final": final,
            "open_alerts": current,
            "correction": correction,
            "verification": verification,
        }
    )


def review_book(
    work: Workspace,
    book: Book,
    rules: Rules,
    settings: ReviewSettings,
    chapters: Iterable[str] = (),
) -> tuple[Book, ReviewReport]:
    if book.metadata.pair != LEGACY_PAIR:
        raise ValueError("La relecture locale est réservée au couple russe–français")
    scope = set(chapters)
    if scope - {chapter.chapter_id for chapter in book.chapters}:
        raise ValueError("Chapitre inconnu")
    rules = with_generated_glossary(work, book, rules)
    units = [
        p
        for p in book.paragraphs()
        if (not scope or p.chapter_id in scope) and p.translation_status != "approved"
    ]
    checkpoints = Workspace(work.path("review-checkpoints"))
    updates = {}
    outcomes = []
    with ExitStack() as servers:
        provider = None
        for paragraph in units:
            base = next(
                (
                    revision
                    for revision in reversed(paragraph.translation_revision)
                    if revision.text
                    and revision.provider_metadata.provider != "llama-cpp-review"
                    and revision.provider_metadata.provider != "deterministic-review"
                ),
                None,
            )
            russian = paragraph.source_text
            french = base.text if base and paragraph.translation_status != "failed" else None
            terms = select_terms(russian, rules.glossary)
            verse = paragraph.paragraph_type == "verse"
            if (
                provider is None
                and settings.reviewer is not None
                and french
                and alerts_for(russian, french, terms, verse=verse)
            ):
                provider = servers.enter_context(review_provider(work, settings))
            result = review_passage(
                checkpoints,
                provider,
                identifier=paragraph.paragraph_id,
                russian=russian,
                french=french,
                terms=terms,
                model=base.provider_metadata.model if base else "",
                verse=verse,
            )
            outcomes.append(result)
            if not result.final or result.final == paragraph.translation_text:
                continue
            verification = result.verification
            step = verification or result.correction
            if step is None:
                metadata = ProviderMetadata(
                    provider="deterministic-review",
                    model="numeric-rules",
                    prompt_version="1",
                    input_hash=digest(russian + "\0" + (result.initial or "")),
                )
            else:
                metadata = step.metadata
            revision = Revision(
                stage="verify" if verification else "literary",
                status="verified" if verification and not result.open_alerts else "revised",
                text=result.final,
                provider_metadata=metadata,
                issues=[
                    Issue(code=f"review_{a.kind}", message=a.detail) for a in result.open_alerts
                ],
            )
            updates[paragraph.paragraph_id] = paragraph.model_copy(
                update={
                    "translation_revision": [*paragraph.translation_revision, revision],
                    "validation_status": "pending",
                    "validation_issues": [],
                }
            )
    return replace_paragraphs(book, updates), ReviewReport(
        book_id=book.metadata.book_id,
        passages=outcomes,
    )
