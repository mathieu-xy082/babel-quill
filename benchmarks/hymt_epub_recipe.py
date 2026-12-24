"""Run a fixed synthetic EPUB recipe with exactly one installed Hy-MT3 model."""

import argparse
import json
import resource
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from babel_quill.config import Rules, yaml_data
from babel_quill.models.document import Bibliography
from babel_quill.pipeline import application, workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import plan
from babel_quill.translation.providers.hymt import HyMTProvider
from babel_quill.translation.providers.llama_hardware import detect_hardware
from babel_quill.translation.providers.llama_profiles import HY_MT3_1_8B, HY_MT3_7B
from babel_quill.translation.providers.llama_runtime import managed_client
from babel_quill.translation.providers.llama_selection import AutoSettings, select

FIXTURE = Path(__file__).with_name("fixtures") / "hymt-epub-recipe.yaml"
MODELS = {"7b": HY_MT3_7B, "1.8b": HY_MT3_1_8B}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = AutoSettings.model_validate(yaml_data(args.config))
    profile = MODELS[args.model]
    weights = (settings.model_directory / profile.filename).resolve(strict=True)
    hardware = detect_hardware()
    selection = select(settings, hardware)
    for reason in selection.reasons:
        print(reason, flush=True)
    if not any(candidate.model == profile for candidate in selection.candidates):
        parser.exit(2, f"{profile.alias} indisponible avec les ressources actuelles.\n")

    root = args.output.resolve()
    root.mkdir(mode=0o700, parents=True)
    books = []
    for case in yaml_data(FIXTURE):
        metadata = Bibliography.model_validate(case["metadata"])
        rules = Rules.model_validate(case.get("rules", {}))
        work = Workspace(root / metadata.book_id)
        source = work.path("source.txt")
        passages = case["passages"]
        source.write_text("\n\n".join(passage["text"] for passage in passages), encoding="utf-8")
        with work.locked():
            workflow.import_source(work, source, rules, False, metadata)
            workflow.clean_source(work, rules)
            workflow.build_book(work, metadata, rules)
        books.append((work, rules, passages))

    measurements = []
    with TemporaryDirectory(prefix="babel-quill-recipe-model-") as directory:
        model_directory = Path(directory)
        (model_directory / profile.filename).symlink_to(weights)
        single_model = settings.model_copy(update={"model_directory": model_directory})
        started = perf_counter()
        with managed_client(single_model, print) as client:
            load_seconds = perf_counter() - started
            placement = client.placement
            runtime = client.server_configuration
            for work, rules, passages in books:
                with work.locked():
                    book = workflow.current_book(work)
                    before = perf_counter()
                    book = workflow.translate(
                        work,
                        book,
                        plan(book, rules, "faithful", 12_000, batch_size=1),
                        HyMTProvider(work, client),
                    )
                    seconds = perf_counter() - before
                    results = []
                    for paragraph, passage in zip(book.paragraphs(), passages, strict=True):
                        revision = paragraph.current
                        if revision is None:
                            raise ValueError(f"Traduction manquante : {paragraph.paragraph_id}")
                        results.append(
                            {
                                "source": paragraph.source_text,
                                "translation": revision.text,
                                "check": passage["check"],
                                "output_tokens": revision.provider_metadata.output_tokens,
                            }
                        )
                    measurements.append(
                        {
                            "book_id": book.metadata.book_id,
                            "languages": book.metadata.pair.model_dump(),
                            "seconds": seconds,
                            "passages": results,
                        }
                    )
    peak_rss_kib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    for (work, _, _), measurement in zip(books, measurements, strict=True):
        with work.locked():
            measurement["epub"] = str(application.export_book(work))
    report = {
        "model": profile.alias,
        "placement": placement,
        "runtime": runtime,
        "settings": settings.model_dump(mode="json"),
        "available_ram_mib": hardware.ram_mib,
        "available_vram_mib": [gpu.available_mib for gpu in hardware.gpus],
        "load_seconds": load_seconds,
        "peak_child_rss_kib": peak_rss_kib,
        "books": measurements,
    }
    path = root / "report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
