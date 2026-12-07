"""Prepare local benchmark inputs and compare paired translation reports."""

import argparse
import hashlib
import importlib
import json
import re
import statistics
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, TypeAdapter

from ruslit.models.document import Identifier, Model, clean_text
from ruslit.storage.local import Workspace, atomic_bytes
from ruslit.translation.reference_dataset import CORPUS, SPLITS, Corpus, Manifest, Splits, verse

GlossaryForm = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(clean_text)
]


class BenchmarkCase(Model):
    id: Identifier
    russian: str
    glossary: dict[str, str]
    previous: str


class Usage(BaseModel):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)


class ReportRow(Model):
    id: Identifier
    french: str | None = None
    finish_reason: str | None = None
    http_status: int | None = None
    seconds: float | None = Field(default=None, ge=0)
    usage: Usage | None = None
    timings: dict[str, float] | None = None
    run_hash: str | None = None

    @property
    def complete(self) -> bool:
        return self.finish_reason == "stop" and bool(self.french and self.french.strip())


def load_dataset(path: Path, manifest_file: Path) -> tuple[Corpus, Splits, Manifest]:
    work = Workspace(path)
    manifest = Manifest.model_validate_json(manifest_file.read_bytes())
    with work.locked():
        corpus_bytes = work.path(CORPUS).read_bytes()
        splits_bytes = work.path(SPLITS).read_bytes()
    actual = {
        CORPUS: hashlib.sha256(corpus_bytes).hexdigest(),
        SPLITS: hashlib.sha256(splits_bytes).hexdigest(),
    }
    if actual != manifest.files:
        raise ValueError("Le corpus ou les sélections diffèrent du manifeste")
    return (
        Corpus.model_validate_json(corpus_bytes),
        Splits.model_validate_json(splits_bytes),
        manifest,
    )


def cases_for(
    corpus: Corpus, identifiers: list[str], aliases: dict[str, str] | None = None
) -> list[BenchmarkCase]:
    selected = set(identifiers)
    patterns = [
        (term, translation, re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE))
        for term, translation in (aliases or {}).items()
    ]
    cases = []
    previous = ""
    chapter = ""
    for unit in corpus.units:
        if unit.chapter_id != chapter:
            previous = ""
        if unit.id in selected:
            source = unit.russian.casefold()
            glossary = {
                term.russian: term.preferred
                for term in corpus.glossary
                if term.russian.strip() and term.russian.casefold() in source
            }
            additional = {
                term: translation
                for term, translation, pattern in patterns
                if translation not in glossary.values() and pattern.search(unit.russian)
            }
            cases.append(
                BenchmarkCase(
                    id=unit.id,
                    russian=unit.russian,
                    glossary={**glossary, **additional},
                    previous=previous,
                )
            )
        previous, chapter = unit.russian, unit.chapter_id
    if [case.id for case in cases] != identifiers:
        raise ValueError("Identifiants inconnus, dupliqués ou hors ordre canonique")
    return cases


def load_report(path: Path, ids: set[str]) -> dict[str, ReportRow]:
    rows = [ReportRow.model_validate_json(line) for line in path.read_bytes().splitlines()]
    by_id = {row.id: row for row in rows}
    if len(by_id) != len(rows) or by_id.keys() - ids:
        raise ValueError(f"{path.name} : identifiant inattendu ou dupliqué")
    if len({row.run_hash for row in rows}) > 1:
        raise ValueError(f"{path.name} : requêtes de plusieurs exécutions")
    return by_id


def summarize(
    corpus: Corpus, cases: list[BenchmarkCase], rows: dict[str, ReportRow]
) -> dict[str, int | float | None]:
    complete = {row.id: row for row in rows.values() if row.complete}
    units = {unit.id: unit for unit in corpus.units}
    words = {case.id: len(case.russian.split()) for case in cases}
    verses = [unit for unit in units.values() if unit.id in complete and verse(unit)]
    speeds = [
        row.timings["predicted_per_second"]
        for row in complete.values()
        if row.timings and "predicted_per_second" in row.timings
    ]
    latencies = [row.seconds for row in complete.values() if row.seconds is not None]
    usage = [row.usage for row in rows.values() if row.usage is not None]
    return {
        "requested": len(cases),
        "complete": len(complete),
        "missing": len(cases) - len(rows),
        "truncated": sum(row.finish_reason == "length" for row in rows.values()),
        "empty": sum(row.finish_reason == "stop" and not row.complete for row in rows.values()),
        "http_errors": sum(row.http_status is not None for row in rows.values()),
        "very_short": sum(
            words[id] >= 20 and len((row.french or "").split()) * 4 < words[id]
            for id, row in complete.items()
        ),
        "terms_requested_on_complete": sum(
            len(case.glossary) for case in cases if case.id in complete
        ),
        "terms_found_on_complete": sum(
            term.casefold() in (complete[case.id].french or "").casefold()
            for case in cases
            if case.id in complete
            for term in case.glossary.values()
        ),
        "verse_units_complete": len(verses),
        "verse_line_counts_preserved": sum(
            len(unit.russian.splitlines())
            == len((complete[unit.id].french or "").strip().splitlines())
            for unit in verses
        ),
        "prompt_tokens": sum(item.prompt_tokens for item in usage) if usage else None,
        "completion_tokens": sum(item.completion_tokens for item in usage) if usage else None,
        "median_seconds_on_complete": statistics.median(latencies) if latencies else None,
        "median_generated_tokens_per_second": statistics.median(speeds) if speeds else None,
    }


def compare(
    corpus: Corpus,
    cases: list[BenchmarkCase],
    reports: dict[str, dict[str, ReportRow]],
    expected_signature: str,
) -> dict[str, object]:
    try:
        metrics = importlib.import_module("sacrebleu.metrics")
    except ModuleNotFoundError as error:
        raise ValueError("Installer le groupe PDM benchmark pour calculer chrF2") from error
    common = [
        case.id
        for case in cases
        if all(case.id in rows and rows[case.id].complete for rows in reports.values())
    ]
    if not common:
        raise ValueError("Les rapports ne partagent aucune traduction complète")
    references = {unit.id: unit.revision.text or "" for unit in corpus.units}
    previous_references = {
        right.id: references[left.id]
        for left, right in zip(corpus.units, corpus.units[1:], strict=False)
        if left.chapter_id == right.chapter_id
    }
    reference = [" ".join(references[id].split()) for id in common]
    scores = {}
    metric = metrics.CHRF()
    for name, rows in reports.items():
        hypothesis = [" ".join((rows[id].french or "").split()) for id in common]
        score = metric.corpus_score(hypothesis, [reference]).score
        echo_candidates = []
        for id, row in rows.items():
            earlier = previous_references.get(id)
            if row.complete and earlier and len(earlier.split()) >= 8:
                text = " ".join((row.french or "").split())
                previous_score = metric.sentence_score(text, [" ".join(earlier.split())]).score
                current_score = metric.sentence_score(
                    text, [" ".join(references[id].split())]
                ).score
                if previous_score >= 55 and previous_score - current_score >= 15:
                    echo_candidates.append(id)
        scores[name] = {
            **summarize(corpus, cases, rows),
            "chrf2_on_common": round(score, 4),
            "previous_echo_candidates": echo_candidates,
        }
    signature = str(metric.get_signature())
    if signature != expected_signature:
        raise ValueError(f"Signature de SacreBLEU inattendue : {signature}")
    return {"common_complete": len(common), "chrf_signature": signature, "reports": scores}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--out", type=Path, required=True)
    score = commands.add_parser("compare")
    score.add_argument("reports", type=Path, nargs="+")
    for command in (prepare, score):
        command.add_argument("--workspace", type=Path, required=True)
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--split", choices=("tuning", "evaluation", "all"), required=True)
        command.add_argument("--glossary-aliases", type=Path)
    args = parser.parse_args()
    try:
        corpus, splits, manifest = load_dataset(args.workspace, args.manifest)
        ids = {
            "tuning": splits.tuning,
            "evaluation": splits.evaluation,
            "all": [unit.id for unit in corpus.units],
        }[args.split]
        aliases = (
            TypeAdapter(dict[GlossaryForm, GlossaryForm]).validate_json(
                args.glossary_aliases.read_bytes()
            )
            if args.glossary_aliases
            else None
        )
        cases = cases_for(corpus, ids, aliases)
        if args.command == "prepare":
            output = Workspace(args.out.parent).path(args.out.name)
            if output.exists():
                raise ValueError(f"Le fichier de sortie existe déjà : {output}")
            data = [case.model_dump(mode="json") for case in cases]
            atomic_bytes(output, (json.dumps(data, ensure_ascii=False) + "\n").encode())
            print(f"{len(cases)} unités · {output}")
        else:
            reports = {path.stem: load_report(path, set(ids)) for path in args.reports}
            if len(reports) != len(args.reports):
                raise ValueError("Les noms de fichiers des rapports doivent être distincts")
            result = compare(corpus, cases, reports, manifest.chrf_signature)
            print(
                json.dumps({"dataset": manifest.version, "split": args.split, **result}, indent=2)
            )
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
