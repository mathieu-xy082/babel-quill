from pathlib import Path
from typing import Annotated, NoReturn

import typer
import yaml

from ruslit.config import Rules, yaml_data
from ruslit.export.cases import CaseAnnotations
from ruslit.export.epub import export
from ruslit.export.segments import ReadingAlignment
from ruslit.models.document import Bibliography, Book, Pass
from ruslit.pipeline import workflow
from ruslit.storage.local import Workspace
from ruslit.translation.jobs import Job, Results, plan
from ruslit.translation.providers.local import SyntheticProvider
from ruslit.translation.providers.openai import Limits, OpenAIProvider

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)


@app.callback()
def options(
    ctx: typer.Context,
    workspace: Annotated[Path, typer.Option(envvar="RUSLIT_WORKSPACE")] = Path(".ruslit-work"),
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
def extract(ctx: typer.Context, source: Path, ocr: bool = False) -> None:
    """Extraire un PDF ou un TXT en conservant la provenance."""
    work, rules = state(ctx)
    result = workflow.import_source(work, source, rules, ocr)
    typer.echo(f"{len(result.pages)} page(s) · SHA-256 {result.source_id}")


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
        typer.echo(
            f"{chapter.chapter_id}\t{chapter.heading.source_text_ru if chapter.heading else i}"
        )


def translation_job(
    ctx: typer.Context,
    stage: Pass,
    limit: int,
    batch_size: int,
    force: bool,
    chapter: list[str] | None,
) -> tuple[Workspace, Book, Job]:
    work, rules = state(ctx)
    book = workflow.current_book(work)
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
    budget: float | None = None,
    input_per_million: float | None = None,
    output_per_million: float | None = None,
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
        budget=budget,
        input_per_million=input_per_million,
        output_per_million=output_per_million,
    )
    work, book, job = translation_job(
        ctx,
        stage,
        context_tokens - output_tokens,
        batch_size,
        force,
        chapter,
    )
    inbound = sum(batch.volume() for batch in job.batches)
    outbound = len(job.batches) * output_tokens
    typer.echo(f"{len(job.batches)} requête(s) · estimation majorée {inbound} + {outbound} tokens")
    if (cost := limits.cost(inbound, outbound)) is not None:
        typer.echo(f"Estimation au tarif saisi : {cost:.6f} USD, hors nouvelles tentatives")
    if dry_run or not job.batches:
        return
    provider = OpenAIProvider(model or "", limits, allow_network=allow_network)
    workflow.translate(work, book, job, provider)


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
) -> None:
    """Enchaîner import, normalisation, segmentation, validation et export."""
    if (model or allow_network) and not (model and allow_network) or (synthetic and allow_network):
        raise ValueError("L’API nécessite --model et --allow-network sans mode synthétique")
    if synthetic and not preview:
        raise ValueError("--synthetic nécessite --preview")
    work, rules = state(ctx)
    meta = bibliography(metadata)
    if (
        work.path(workflow.BOOK).exists()
        and work.read(workflow.BOOK, Book).metadata.book_id != meta.book_id
    ):
        raise ValueError("Utiliser un espace de travail distinct par ouvrage")
    workflow.import_source(work, source, rules, ocr)
    workflow.clean_source(work, rules)
    book = workflow.build_book(work, meta, rules)
    if synthetic:
        job = plan(book, rules, "faithful", chapters=set(chapter or []), include_synthetic=True)
        workflow.translate(work, book, job, SyntheticProvider())
    if allow_network:
        translate(
            ctx,
            model=model,
            allow_network=True,
            chapter=chapter,
            max_requests=max_requests,
            total_tokens=total_tokens,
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
