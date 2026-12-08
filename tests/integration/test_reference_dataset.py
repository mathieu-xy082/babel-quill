import argparse
import json
from pathlib import Path

import pytest

from babel_quill.config import Rules
from babel_quill.export.epub import export
from babel_quill.models.document import Bibliography
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import Result, Results, plan
from babel_quill.translation.reference_dataset import (
    CORPUS,
    SPLITS,
    Corpus,
    Splits,
    freeze,
    neighbors,
    verify,
)


def test_reference_dataset_fixes_splits_and_checks_integrity(
    tmp_path: Path, work: Workspace, metadata: Bibliography
) -> None:
    source = tmp_path / "example.txt"
    source.write_text(
        "\n\n".join(f"Утром на станции увидели поезд номер {i}." for i in range(720)),
        encoding="utf-8",
    )
    rules = Rules()
    workflow.import_source(work, source, rules, False)
    workflow.clean_source(work, rules)
    book = workflow.build_book(work, metadata, rules)
    job = plan(book, rules, "faithful")
    items = [item for batch in job.batches for item in batch.items]
    workflow.import_results(
        work,
        book,
        job,
        Results(
            results=[
                Result(id=item.id, text=f"Le matin, le train numéro {i} est passé à la gare.")
                for i, item in enumerate(items)
            ],
        ),
        label="Corpus fictif",
        assisted=False,
    )
    book, report = workflow.validate(work, preview=True)
    epub = export(work, book, report, preview=True)
    ids = [p.paragraph_id for p in book.paragraphs()]
    seen = tmp_path / "seen.json"
    seen.write_text(json.dumps([ids[45], ids[205]]), encoding="utf-8")
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text("{}", encoding="utf-8")
    dataset = Workspace(tmp_path / "reference")
    args = argparse.Namespace(
        book=work.path(workflow.BOOK),
        epub=epub,
        rules=rules_path,
        seen=seen,
        size=200,
        seed=42,
        version="v1",
        workspace=dataset.root,
        manifest=tmp_path / "manifest.json",
    )

    freeze(args)
    manifest = args.manifest.read_bytes()
    assert "Утром".encode() not in manifest and b"Le matin" not in manifest
    verify(args)
    corpus = dataset.read(CORPUS, Corpus)
    splits = dataset.read(SPLITS, Splits)
    assert [unit.id for unit in corpus.units] == ids
    assert len(splits.tuning) == 120 and len(splits.evaluation) == 200
    assert set(splits.tuning).issuperset(neighbors(corpus.units, {ids[45], ids[205]}))
    assert set(splits.tuning).isdisjoint(neighbors(corpus.units, set(splits.evaluation)))
    freeze(args)
    assert args.manifest.read_bytes() == manifest
    args.seed = 43
    with pytest.raises(ValueError, match="nouvelle version"):
        freeze(args)
    dataset.path(SPLITS).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Empreinte invalide"):
        verify(args)
