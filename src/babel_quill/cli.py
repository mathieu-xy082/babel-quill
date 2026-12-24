import os
from contextlib import nullcontext
from pathlib import Path
from typing import Annotated, NoReturn

import typer
import yaml
from pydantic import TypeAdapter

from babel_quill.config import Rules, yaml_data
from babel_quill.export.cases import CaseAnnotations
from babel_quill.export.epub import export
from babel_quill.export.segments import ReadingAlignment
from babel_quill.models.document import LEGACY_PAIR, Bibliography, Book, Pass
from babel_quill.pipeline import workflow
from babel_quill.storage.local import WORKSPACE_DIRECTORY, Workspace
from babel_quill.translation.budget import (
    BUDGET_FILE,
    USD,
    BookBudget,
    BudgetJournal,
    Rates,
    Volume,
    load_budget,
)
from babel_quill.translation.glossary_build import (
    GLOSSARY_FILE,
    GeneratedGlossary,
    build_glossary,
    with_generated_glossary,
)
from babel_quill.translation.jobs import Job, Results, plan
from babel_quill.translation.providers.llama_cpp import LlamaCppProvider, LlamaSettings
from babel_quill.translation.providers.llama_hardware import detect_hardware
from babel_quill.translation.providers.llama_runtime import managed_provider
from babel_quill.translation.providers.llama_selection import AutoSettings, select
from babel_quill.translation.providers.local import SyntheticProvider
from babel_quill.translation.providers.openai import Limits, OpenAIProvider, request_fingerprint
from babel_quill.translation.review import REVIEW_REPORT, review_book
from babel_quill.translation.review_alerts import scan_book
from babel_quill.translation.review_config import ReviewSettings
from babel_quill.translation.review_model import review_provider

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)


@app.callback()
def options(
    ctx: typer.Context,
    workspace: Annotated[
        Path,
        typer.Option(
            envvar=["BABEL_QUILL_WORKSPACE", "RUSLIT_WORKSPACE"],
            show_envvar=False,
            help="Dossier de travail. Peut aussi être défini par BABEL_QUILL_WORKSPACE.",
        ),
    ] = Path(WORKSPACE_DIRECTORY),
    rules: Path | None = None,
) -> None:
    work = Workspace(workspace)
    config = Rules.model_validate(yaml_data(rules)) if rules else Rules()
    ctx.with_resource(work.locked())
    ctx.obj = (work, config)


def state(ctx: typer.Context) -> tuple[Workspace, Rules]:
    work, rules = ctx.obj
    return work, rules


def bibliography(metadata: Path) -> Bibliography:
    return Bibliography.model_validate(yaml_data(metadata))


@app.command()
def extract(
    ctx: typer.Context, source: Path, ocr: bool = False, metadata: Path | None = None
) -> None:
    """Extraire un PDF, un TXT ou un EPUB en conservant la provenance."""
    work, rules = state(ctx)
    result = workflow.import_source(
        work, source, rules, ocr, bibliography(metadata) if metadata else None
    )
    count = (
        f"{len(result.epub.units)} unités EPUB" if result.epub else f"{len(result.pages)} page(s)"
    )
    typer.echo(f"{count} · SHA-256 {result.source_id}")


@app.command()
def normalize(ctx: typer.Context) -> None:
    """Nettoyer et reconstruire le texte extrait."""
    work, rules = state(ctx)
    result = workflow.clean_source(work, rules)
    typer.echo(f"{len(result.units)} unités · {len(result.audit)} entrées d’audit")


@app.command()
def segment(ctx: typer.Context, metadata: Path) -> None:
    """Former les chapitres, sections et paragraphes."""
    work, rules = state(ctx)
    book = workflow.build_book(work, bibliography(metadata), rules)
    typer.echo(f"{len(book.chapters)} chapitre(s)")


@app.command()
def chapters(ctx: typer.Context) -> None:
    """Afficher les identifiants utilisables pour sélectionner des chapitres."""
    work, _ = state(ctx)
    for i, chapter in enumerate(work.read(workflow.BOOK, Book).chapters, 1):
        typer.echo(f"{chapter.chapter_id}\t{chapter.heading.source_text if chapter.heading else i}")


def translation_job(
    ctx: typer.Context,
    stage: Pass,
    limit: int,
    batch_size: int,
    force: bool,
    chapter: list[str] | None,
    *,
    local_glossary: bool = False,
) -> tuple[Workspace, Book, Job]:
    work, rules = state(ctx)
    book = workflow.current_book(work)
    if local_glossary:
        rules = with_generated_glossary(work, book, rules)
    return (
        work,
        book,
        plan(
            book,
            rules,
            stage,
            limit,
            batch_size,
            force=force,
            chapters=set(chapter or []),
        ),
    )


@app.command("tasks")
def tasks(
    ctx: typer.Context,
    stage: Pass = "faithful",
    limit: int = 10000,
    batch_size: int = 8,
    force: bool = False,
    chapter: Annotated[list[str] | None, typer.Option()] = None,
) -> None:
    """Exporter les tâches JSON vers tasks.json dans l’espace de travail."""
    work, _, job = translation_job(ctx, stage, limit, batch_size, force, chapter)
    work.save("tasks.json", job)
    typer.echo(f"{len(job.batches)} lot(s) · {work.path('tasks.json')}")


@app.command("import-results")
def import_results(
    ctx: typer.Context,
    results: Path,
    label: str,
    assisted: Annotated[bool, typer.Option("--ai-assisted")] = False,
) -> None:
    """Importer toutes les réponses du dernier fichier tasks.json."""
    work, _ = state(ctx)
    book = workflow.current_book(work)
    job = work.read("tasks.json", Job)
    workflow.import_results(
        work,
        book,
        job,
        Results.model_validate_json(results.read_bytes()),
        label=label,
        assisted=assisted,
    )
    typer.echo("Résultats importés")


@app.command()
def approve(ctx: typer.Context, paragraph_id: str, french_text: Path) -> None:
    """Approuver une correction humaine contenue dans un fichier UTF-8."""
    work, _ = state(ctx)
    workflow.approve(work, paragraph_id, french_text)


def rates_for(
    previous: BookBudget | None,
    model: str,
    inbound: str | None,
    outbound: str | None,
) -> Rates | None:
    if inbound is not None or outbound is not None:
        if inbound is None or outbound is None:
            raise ValueError("Indiquer les deux tarifs en USD par million de tokens")
        return Rates.model_validate({"input_per_million": inbound, "output_per_million": outbound})
    return previous.rates if previous and previous.model == model else None


@app.command()
def translate(
    ctx: typer.Context,
    stage: Pass = "faithful",
    chapter: Annotated[list[str] | None, typer.Option()] = None,
    batch_size: int = 8,
    context_tokens: int = 16000,
    output_tokens: int = 2500,
    total_tokens: int = 25000,
    max_requests: int = 4,
    budget: str | None = None,
    input_per_million: str | None = None,
    output_per_million: str | None = None,
    model: str | None = None,
    allow_network: Annotated[bool, typer.Option("--allow-network")] = False,
    dry_run: bool = False,
    force: bool = False,
) -> None:
    """Estimer ou exécuter une passe de traduction OpenAI."""
    limits = Limits(
        requests=max_requests,
        context_tokens=context_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )
    work, book, job = translation_job(
        ctx,
        stage,
        context_tokens - output_tokens,
        batch_size,
        force,
        chapter,
    )
    book_id = book.metadata.book_id
    previous = load_budget(work, book_id)
    default_model = (
        previous.model
        if previous
        else os.getenv("BABEL_QUILL_OPENAI_MODEL") or os.getenv("RUSLIT_OPENAI_MODEL")
    )
    selected_model = model or default_model or ""
    rates = rates_for(previous, selected_model, input_per_million, output_per_million)
    cap = (
        TypeAdapter(USD).validate_python(budget)
        if budget is not None
        else (previous.cap_usd if previous else None)
    )
    journal = None
    if cap is not None and rates is not None:
        journal = BudgetJournal(
            work,
            BookBudget(
                book_id=book_id,
                cap_usd=cap,
                model=selected_model,
                rates=rates,
                attempts=previous.attempts if previous else [],
            ),
        )
    pending = [
        batch
        for batch in job.batches
        if not journal
        or not journal.read_checkpoint(
            request_fingerprint(batch, selected_model, output_tokens),
        )
    ]
    volume = Volume(
        input_tokens=sum(batch.volume() for batch in pending),
        output_tokens=len(pending) * output_tokens,
    )
    typer.echo(
        f"{len(pending)} requête(s) · estimation majorée "
        f"{volume.input_tokens} + {volume.output_tokens} tokens"
    )
    if cached := len(job.batches) - len(pending):
        typer.echo(f"{cached} lot(s) reçus et disponibles pour la reprise locale")
    if rates is not None:
        typer.echo(
            f"Estimation au tarif saisi : {rates.cost(volume):.6f} USD, hors nouvelles tentatives"
        )
    if cap is not None:
        spent = previous.accounted_usd if previous else 0
        typer.echo(
            f"Budget de l’ouvrage : {spent:.6f} USD comptabilisés sur {cap:.6f} USD "
            f"· solde {cap - spent:.6f} USD"
        )
    if dry_run or not job.batches:
        return
    if not allow_network:
        raise ValueError("L’API nécessite une autorisation explicite (--allow-network)")
    if cap is None:
        raise ValueError("Indiquer --budget en USD pour la première exécution de cet ouvrage")
    if journal is None:
        raise ValueError("Indiquer les deux tarifs de ce modèle en USD par million de tokens")
    provider = OpenAIProvider(limits, journal, allow_network=allow_network)
    if journal.state != previous:
        journal.persist()
    try:
        workflow.translate(work, book, job, provider)
    finally:
        if work.path(BUDGET_FILE).exists():
            typer.echo(
                f"Solde du budget : {journal.state.remaining_usd:.6f} USD "
                f"· {len(journal.state.attempts)} tentative(s) enregistrée(s)"
            )


@app.command()
def glossary_local(
    ctx: typer.Context, config: Path, limit: Annotated[int, typer.Option(min=1)] = 40
) -> None:
    """Construire le glossaire de l’ouvrage avec un modèle local."""
    settings = ReviewSettings.model_validate(yaml_data(config))
    work, rules = state(ctx)
    book = workflow.current_book(work)
    if book.metadata.pair != LEGACY_PAIR:
        raise ValueError("Le glossaire automatique est réservé au couple russe–français")
    with review_provider(work, settings) as provider:
        if provider is None:
            raise ValueError("Indiquer un modèle local pour fabriquer le glossaire")
        generated = build_glossary(work, book, rules, provider, limit)
    typer.echo(f"{len(generated.entries)} terme(s) · {len(generated.unresolved)} incertain(s)")


@app.command()
def translate_local(
    ctx: typer.Context,
    config: Path,
    chapter: Annotated[list[str] | None, typer.Option()] = None,
    limit: int = 12_000,
    force: bool = False,
    dry_run: bool = False,
) -> None:
    """Exécuter la première passe avec llama-server sur cette machine."""
    data = yaml_data(config)
    settings: LlamaSettings | AutoSettings
    if isinstance(data, dict) and data.get("mode") == "auto":
        settings = AutoSettings.model_validate(data)
    else:
        settings = LlamaSettings.model_validate(data)
    if dry_run:
        work, _ = state(ctx)
        if (
            work.path(workflow.BOOK).exists()
            and work.read(workflow.BOOK, Book).metadata.pair != LEGACY_PAIR
        ):
            raise ValueError("Le fournisseur Hy‑MT3 prend actuellement en charge le russe–français")
        if isinstance(settings, AutoSettings):
            selection = select(settings, detect_hardware())
            for reason in selection.reasons:
                typer.echo(reason)
            if not selection.candidates:
                raise ValueError(
                    "Aucun profil Hy‑MT3 utilisable avec les ressources et les poids locaux"
                )
            typer.echo(f"Profil prévu · {selection.candidates[0].describe()}")
        else:
            typer.echo(f"Profil configuré · {settings.model} · {settings.model_path}")
        return
    work, book, job = translation_job(
        ctx, "faithful", limit, 1, force, chapter, local_glossary=True
    )
    if book.metadata.pair != LEGACY_PAIR:
        raise ValueError("Le fournisseur Hy‑MT3 prend actuellement en charge le russe–français")
    try:
        if job.batches:
            server = (
                managed_provider(work, settings, typer.echo)
                if isinstance(settings, AutoSettings)
                else nullcontext(LlamaCppProvider(work, settings))
            )
            with server as provider:
                workflow.translate(work, book, job, provider)
    finally:
        current = workflow.current_book(work)
        _, rules = state(ctx)
        report = scan_book(current, with_generated_glossary(work, current, rules), chapter or [])
        work.save("local-alerts.json", report)
    typer.echo(f"{len(job.batches)} lot(s) de traduction locale traité(s)")


@app.command()
def review_local(
    ctx: typer.Context, config: Path, chapter: Annotated[list[str] | None, typer.Option()] = None
) -> None:
    """Relire les passages signalés avec des contrôles et un modèle local."""
    settings = ReviewSettings.model_validate(yaml_data(config))
    work, rules = state(ctx)
    before = workflow.current_book(work)
    book, report = review_book(work, before, rules, settings, chapter or [])
    work.save(REVIEW_REPORT, report)
    if book != before:
        work.save(workflow.BOOK, book)
    changed = sum(row.final != row.initial for row in report.passages)
    typer.echo(f"{changed} passage(s) retouché(s) · {work.path(REVIEW_REPORT)}")


@app.command()
def validate(ctx: typer.Context) -> None:
    """Contrôler l’intégralité et l’alignement de l’édition complète."""
    work, _ = state(ctx)
    _, report = workflow.validate(work)
    typer.echo(
        f"{report.untranslated}/{report.paragraphs} en attente · {work.path('validation.json')}"
    )
    if not report.valid:
        raise typer.Exit(1)


@app.command("export")
def export_book(
    ctx: typer.Context,
    preview: bool = False,
    cover: Path | None = None,
    chapter: Annotated[list[str] | None, typer.Option()] = None,
    enrich: bool = False,
    check_preview: bool = False,
    modified: str = "2000-01-01T00:00:00Z",
    segments: Annotated[
        Path | None, typer.Option(help="Alignement JSON des segments de lecture.")
    ] = None,
    case_colors: Annotated[
        Path | None, typer.Option(help="Annotations JSON des cas du russe.")
    ] = None,
) -> None:
    """Exporter un EPUB bilingue. Le mode complet exige EPUBCheck."""
    alignment = ReadingAlignment.model_validate_json(segments.read_bytes()) if segments else None
    cases = CaseAnnotations.model_validate_json(case_colors.read_bytes()) if case_colors else None
    work, _ = state(ctx)
    book, report = workflow.validate(work, preview=preview)
    typer.echo(
        export(
            work,
            book,
            report,
            preview=preview,
            chapter_ids=set(chapter or []),
            enrich=enrich,
            cover=cover,
            modified=modified,
            alignment=alignment,
            cases=cases,
            check_preview=check_preview,
        )
    )


@app.command()
def run(
    ctx: typer.Context,
    source: Path,
    metadata: Path,
    ocr: bool = False,
    preview: bool = False,
    synthetic: Annotated[bool, typer.Option("--synthetic")] = False,
    chapter: Annotated[list[str] | None, typer.Option()] = None,
    check_preview: bool = False,
    model: str | None = None,
    allow_network: Annotated[bool, typer.Option("--allow-network")] = False,
    max_requests: int = 4,
    total_tokens: int = 25000,
    budget: str | None = None,
    input_per_million: str | None = None,
    output_per_million: str | None = None,
    local_config: Path | None = None,
    local_review: Path | None = None,
) -> None:
    """Enchaîner import, normalisation, segmentation, validation et export."""
    if (model and not allow_network) or (synthetic and allow_network):
        raise ValueError("L’API nécessite --allow-network sans mode synthétique")
    if synthetic and not preview:
        raise ValueError("--synthetic nécessite --preview")
    if local_config and (synthetic or allow_network):
        raise ValueError("--local-config sélectionne à lui seul le fournisseur de traduction")
    if local_review and not local_config:
        raise ValueError("--local-review nécessite --local-config")
    work, rules = state(ctx)
    meta = bibliography(metadata)
    if local_config and meta.pair != LEGACY_PAIR:
        raise ValueError("Le fournisseur Hy‑MT3 prend actuellement en charge le russe–français")
    workflow.import_source(work, source, rules, ocr, meta)
    workflow.clean_source(work, rules)
    book = workflow.build_book(work, meta, rules)
    if local_review:
        review_settings = ReviewSettings.model_validate(yaml_data(local_review))
        if review_settings.glossary_limit and (
            not work.path(GLOSSARY_FILE).exists()
            or work.read(GLOSSARY_FILE, GeneratedGlossary).source_id != book.source_id
        ):
            glossary_local(ctx, local_review, review_settings.glossary_limit)
    if synthetic:
        job = plan(book, rules, "faithful", chapters=set(chapter or []), include_synthetic=True)
        workflow.translate(work, book, job, SyntheticProvider())
    if local_config:
        translate_local(ctx, local_config, chapter=chapter)
    if local_review:
        review_local(ctx, local_review, chapter=chapter)
    if allow_network:
        translate(
            ctx,
            model=model,
            allow_network=True,
            chapter=chapter,
            max_requests=max_requests,
            total_tokens=total_tokens,
            budget=budget,
            input_per_million=input_per_million,
            output_per_million=output_per_million,
        )
    export_book(ctx, preview=preview, chapter=chapter, check_preview=check_preview)


def fail(message: str, code: int = 1) -> NoReturn:
    typer.echo(message, err=True)
    raise SystemExit(code)


def main() -> None:
    try:
        app()
    except (ValueError, OSError, yaml.YAMLError) as exc:
        fail(str(exc))
    except (KeyboardInterrupt, typer.Abort):
        fail("Interrompu. Les lots déjà enregistrés sont conservés.", 130)


if __name__ == "__main__":
    main()
