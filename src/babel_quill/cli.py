from pathlib import Path
from typing import Annotated, NoReturn

import typer
import yaml

from babel_quill.config import Rules, yaml_data
from babel_quill.export.cases import CaseAnnotations
from babel_quill.export.segments import ReadingAlignment
from babel_quill.models.document import Bibliography, Book, Pass
from babel_quill.pipeline import application, workflow
from babel_quill.storage.local import WORKSPACE_DIRECTORY, Workspace
from babel_quill.translation.jobs import Job, Results, plan
from babel_quill.translation.providers.openai import Limits
from babel_quill.translation.review_config import ReviewSettings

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
    work, rules = state(ctx)
    job = plan(
        workflow.current_book(work),
        rules,
        stage,
        limit,
        batch_size,
        force=force,
        chapters=set(chapter or ()),
    )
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
    budget: str | None = None,
    input_per_million: str | None = None,
    output_per_million: str | None = None,
    model: str | None = None,
    allow_network: Annotated[bool, typer.Option("--allow-network")] = False,
    dry_run: bool = False,
    force: bool = False,
) -> None:
    """Estimer ou exécuter une passe de traduction OpenAI."""
    work, rules = state(ctx)
    application.translate_openai(
        work,
        rules,
        application.OpenAIOptions(
            limits=Limits(
                requests=max_requests,
                context_tokens=context_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
            ),
            model=model,
            budget=budget,
            input_per_million=input_per_million,
            output_per_million=output_per_million,
        ),
        stage=stage,
        chapters=chapter or (),
        batch_size=batch_size,
        allow_network=allow_network,
        dry_run=dry_run,
        force=force,
        progress=typer.echo,
    )


@app.command()
def glossary_local(
    ctx: typer.Context, config: Path, limit: Annotated[int, typer.Option(min=1)] = 40
) -> None:
    """Construire le glossaire de l’ouvrage avec un modèle local."""
    work, rules = state(ctx)
    application.glossary_local(
        work, rules, ReviewSettings.model_validate(yaml_data(config)), limit, progress=typer.echo
    )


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
    work, rules = state(ctx)
    application.translate_local(
        work,
        rules,
        application.load_local_settings(config),
        chapters=chapter or (),
        limit=limit,
        force=force,
        dry_run=dry_run,
        progress=typer.echo,
    )


@app.command()
def review_local(
    ctx: typer.Context, config: Path, chapter: Annotated[list[str] | None, typer.Option()] = None
) -> None:
    """Relire les passages signalés avec des contrôles et un modèle local."""
    work, rules = state(ctx)
    application.review_local(
        work,
        rules,
        ReviewSettings.model_validate(yaml_data(config)),
        chapters=chapter or (),
        progress=typer.echo,
    )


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
    typer.echo(
        application.export_book(
            work,
            preview=preview,
            chapters=chapter or (),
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
    work, rules = state(ctx)
    remote = (
        application.OpenAIOptions(
            limits=Limits(requests=max_requests, total_tokens=total_tokens),
            model=model,
            budget=budget,
            input_per_million=input_per_million,
            output_per_million=output_per_million,
        )
        if allow_network or model
        else None
    )
    typer.echo(
        application.run_book(
            work,
            rules,
            source,
            metadata,
            ocr=ocr,
            preview=preview,
            synthetic=synthetic,
            chapters=chapter or (),
            check_preview=check_preview,
            remote=remote,
            allow_network=allow_network,
            local_config=local_config,
            local_review=local_review,
            progress=typer.echo,
        )
    )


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
