"""Freeze and verify the local bilingual reference corpus."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import zip_longest
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from pydantic import Field, TypeAdapter

from babel_quill.config import GlossaryEntry, Rules, yaml_data
from babel_quill.export.epub import XHTML
from babel_quill.models.document import (
    LEGACY_PAIR,
    Book,
    Hash,
    Identifier,
    Kind,
    Location,
    Model,
    Revision,
    Text,
    digest,
)
from babel_quill.storage.local import Workspace, atomic_bytes

CORPUS = "corpus.json"
SPLITS = "splits.json"
CHR_F = "nrefs:1|case:mixed|eff:yes|nc:6|nw:0|space:no|version:2.6.0"


class ReferenceUnit(Model):
    id: Identifier
    chapter_id: Identifier
    kind: Kind
    sequence_index: int
    pages: list[int] = Field(min_length=1)
    russian: Text
    revision: Revision
    glossary_references: list[Text]
    note_references: list[Identifier]


class Corpus(Model):
    schema_version: Literal[1] = 1
    units: list[ReferenceUnit] = Field(min_length=1)
    glossary: list[GlossaryEntry]


class Splits(Model):
    schema_version: Literal[1] = 1
    seed: int
    previously_seen: list[Identifier]
    tuning: list[Identifier]
    evaluation: list[Identifier]


class Manifest(Model):
    schema_version: Literal[1] = 1
    version: Identifier
    book_id: Identifier
    source_sha256: Hash
    epub_sha256: Hash
    chapters: list[Identifier]
    first_page: int
    last_page: int
    pairs: int
    russian_words: int
    kinds: dict[Kind, int]
    statuses: dict[str, int]
    split_seed: int
    previously_seen: list[Identifier]
    tuning_units: int
    evaluation_units: int
    chrf_signature: str = CHR_F
    files: dict[str, Hash]


def load_corpus(book: Book, epub: Path, rules: Rules) -> tuple[Corpus, list[str]]:
    if book.metadata.pair != LEGACY_PAIR:
        raise ValueError("Le corpus de référence v1 est réservé au couple russe–français")
    if book.epub_toc is not None:
        raise ValueError("Le corpus de référence v1 requiert une provenance paginée")
    ns = {"x": XHTML}
    chapters = {chapter.chapter_id + ".xhtml": chapter for chapter in book.chapters}
    units = []
    selected = []
    with ZipFile(epub) as archive:
        nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
        for link in nav.findall(".//x:nav/x:ol/x:li/x:a", ns):
            href = link.get("href", "")
            if href not in chapters:
                raise ValueError(f"Chapitre d’EPUB absent du livre : {href}")
            chapter = chapters[href]
            selected.append(chapter.chapter_id)
            root = ET.fromstring(archive.read("EPUB/" + href))
            pairs = [
                node
                for node in root.findall(".//x:div", ns)
                if "pair" in node.get("class", "").split()
            ]
            expected = [p for section in chapter.sections for p in section.paragraphs]
            if [node.get("id") for node in pairs] != [p.paragraph_id for p in expected]:
                raise ValueError(f"Les identifiants de {href} diffèrent du livre de référence")
            for node, paragraph in zip(pairs, expected, strict=True):
                revision = paragraph.current
                if (
                    revision is None
                    or revision.text is None
                    or revision.provider_metadata.synthetic
                ):
                    raise ValueError(f"Référence manquante : {paragraph.paragraph_id}")
                for lang, role, text in (
                    ("ru", "source", paragraph.source_text),
                    ("fr", "translation", revision.text),
                ):
                    words = " ".join(
                        "".join(child.itertext())
                        for child in node
                        if child.get("lang") == lang
                        and {lang, role}.intersection(child.get("class", "").split())
                    ).split()
                    if words != text.split():
                        raise ValueError(f"Différence de texte {lang} : {paragraph.paragraph_id}")
                units.append(
                    ReferenceUnit(
                        id=paragraph.paragraph_id,
                        chapter_id=chapter.chapter_id,
                        kind=paragraph.paragraph_type,
                        sequence_index=paragraph.sequence_index,
                        pages=sorted(
                            {
                                loc.page
                                for loc in paragraph.source_locations
                                if isinstance(loc, Location)
                            }
                        ),
                        russian=paragraph.source_text,
                        revision=revision,
                        glossary_references=paragraph.glossary_references,
                        note_references=paragraph.note_references,
                    )
                )
    if len(set(selected)) != len(selected):
        raise ValueError("Le sommaire de l’EPUB contient un chapitre en double")
    return Corpus(units=units, glossary=rules.glossary), selected


def neighbors(units: list[ReferenceUnit], ids: set[str]) -> set[str]:
    adjacent = set(ids)
    for left, right in zip(units, units[1:], strict=False):
        if left.chapter_id == right.chapter_id:
            if left.id in ids:
                adjacent.add(right.id)
            if right.id in ids:
                adjacent.add(left.id)
    return adjacent


def verse(unit: ReferenceUnit) -> bool:
    return unit.kind == "verse" or (
        unit.kind in ("paragraph", "quote") and unit.russian.count("\n") >= 2
    )


def stratified(units: list[ReferenceUnit], size: int, seed: int) -> set[str]:
    buckets: dict[tuple[str, str, int, bool], list[str]] = defaultdict(list)
    for unit in units:
        words = len(unit.russian.split())
        length = 0 if words < 30 else 1 if words < 80 else 2
        kind = "verse" if verse(unit) else unit.kind
        buckets[(unit.chapter_id, kind, length, bool(unit.glossary_references))].append(unit.id)
    ordered = [
        sorted(buckets[key], key=lambda item: digest(f"{seed}:{item}"))
        for key in sorted(buckets, key=lambda group: digest(f"{seed}:{group}"))
    ]
    candidates = [item for row in zip_longest(*ordered) for item in row if item is not None]
    return set(candidates[:size])


def make_splits(
    units: list[ReferenceUnit], seen: set[str], evaluation_size: int, seed: int
) -> Splits:
    order = [unit.id for unit in units]
    if seen - set(order):
        raise ValueError("Le jeu déjà vu contient un identifiant absent du corpus")
    exposed = neighbors(units, seen)
    # Keep one unit of separation so contextual inputs cannot draw from the other split.
    blocked = neighbors(units, exposed)
    eligible = [u for u in units if u.id not in blocked]
    if not 200 <= evaluation_size <= 300 or len(eligible) < evaluation_size:
        raise ValueError("Le jeu d’évaluation doit contenir 200 à 300 unités éligibles")
    rare = {u.id for u in eligible if u.kind == "note" or verse(u)}
    if len(rare) > evaluation_size:
        raise ValueError("Les notes et vers éligibles dépassent la taille du jeu réservé")
    evaluation = rare | stratified(
        [u for u in eligible if u.id not in rare], evaluation_size - len(rare), seed
    )
    excluded = exposed | neighbors(units, evaluation)
    available = [u for u in units if u.id not in excluded]
    tuning = exposed | stratified(available, max(0, 120 - len(exposed)), seed)
    return Splits(
        seed=seed,
        previously_seen=[item for item in order if item in seen],
        tuning=[item for item in order if item in tuning],
        evaluation=[item for item in order if item in evaluation],
    )


def payload(model: Model) -> bytes:
    return (model.model_dump_json(indent=2) + "\n").encode("utf-8")


def freeze(args: argparse.Namespace) -> None:
    book = Book.model_validate_json(args.book.read_bytes())
    rules = Rules.model_validate(yaml_data(args.rules))
    seen = set(TypeAdapter(list[str]).validate_python(json.loads(args.seen.read_bytes())))
    corpus, chapters = load_corpus(book, args.epub, rules)
    splits = make_splits(corpus.units, seen, args.size, args.seed)
    pages = [page for unit in corpus.units for page in unit.pages]
    files = {CORPUS: payload(corpus), SPLITS: payload(splits)}
    with args.epub.open("rb") as epub:
        epub_sha256 = hashlib.file_digest(epub, "sha256").hexdigest()
    manifest = Manifest(
        version=args.version,
        book_id=book.metadata.book_id,
        source_sha256=book.source_id,
        epub_sha256=epub_sha256,
        chapters=chapters,
        first_page=min(pages),
        last_page=max(pages),
        pairs=len(corpus.units),
        russian_words=sum(len(unit.russian.split()) for unit in corpus.units),
        kinds=dict(Counter(unit.kind for unit in corpus.units)),
        statuses=dict(Counter(unit.revision.status for unit in corpus.units)),
        split_seed=splits.seed,
        previously_seen=splits.previously_seen,
        tuning_units=len(splits.tuning),
        evaluation_units=len(splits.evaluation),
        files={name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    )
    work = Workspace(args.workspace)
    with work.locked():
        outputs = {work.path(name): data for name, data in files.items()}
        if args.manifest.resolve() in outputs:
            raise ValueError("Le manifeste doit être distinct des fichiers locaux du corpus")
        outputs[args.manifest] = payload(manifest)
        if any(path.exists() and path.read_bytes() != data for path, data in outputs.items()):
            raise ValueError("Le contenu a changé. Créer une nouvelle version du corpus.")
        for path, data in outputs.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                atomic_bytes(path, data)
    print(
        f"{manifest.book_id}/{manifest.version} · "
        f"{manifest.pairs} paires · {manifest.evaluation_units} réservées"
    )


def verify(args: argparse.Namespace) -> None:
    manifest = Manifest.model_validate_json(args.manifest.read_bytes())
    work = Workspace(args.workspace)
    with work.locked():
        if set(manifest.files) != {CORPUS, SPLITS}:
            raise ValueError("Fichiers du manifeste inattendus")
        for name, expected in manifest.files.items():
            with work.path(name).open("rb") as file:
                actual = hashlib.file_digest(file, "sha256").hexdigest()
            if actual != expected:
                raise ValueError(f"Empreinte invalide pour {name}")
    print(f"Empreintes vérifiées pour {manifest.book_id}/{manifest.version}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("freeze")
    create.add_argument("--book", type=Path, required=True)
    create.add_argument("--epub", type=Path, required=True)
    create.add_argument("--rules", type=Path, required=True)
    create.add_argument("--seen", type=Path, required=True)
    create.add_argument("--version", default="v1")
    create.add_argument("--size", type=int, default=240)
    create.add_argument("--seed", type=int, default=42)
    check = commands.add_parser("verify")
    for command in (create, check):
        command.add_argument("--workspace", type=Path, required=True)
        command.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "freeze":
            freeze(args)
        else:
            verify(args)
    except (ValueError, KeyError, OSError, BadZipFile, ET.ParseError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
