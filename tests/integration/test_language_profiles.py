import json
import subprocess
from pathlib import Path

import pymupdf
import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.config import Rules
from babel_quill.extraction import readers
from babel_quill.language_profiles import profile_for
from babel_quill.models.document import Book, LanguagePair
from babel_quill.preprocessing.normalize import kind_for, normalize
from babel_quill.translation.jobs import Job, plan
from babel_quill.translation.review_alerts import scan_book


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("ZH-hant-HK", "zh-Hant-HK"),
        ("de-de", "de-DE"),
        ("en-US-u-ca-gregory", "en-US-u-ca-gregory"),
    ],
)
def test_language_tags_preserve_subtags(raw: str, canonical: str) -> None:
    assert LanguagePair(source_language=raw, target_language="en").source_language == canonical


@pytest.mark.parametrize("tag", ["de_DE", "e", "en-x", "en-US-US", "en-u-ca-u-co", "KR"])
def test_invalid_language_tags(tag: str) -> None:
    with pytest.raises(ValueError, match="BCP 47"):
        LanguagePair(source_language=tag, target_language="en")


def test_pipeline_binds_languages_before_writing(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("Am Morgen war der Hafen still.", encoding="utf-8")
    metadata = tmp_path / "metadata.yaml"
    data = {
        "book_id": "harbor",
        "source_title": "Der Hafen",
        "target_title": "The harbor",
        "author": "Fictif",
        "source_language": "de",
        "target_language": "en",
    }
    metadata.write_text(json.dumps(data))
    work = tmp_path / "work"
    runner = CliRunner()
    args = ["--workspace", str(work)]

    def cli(*command: str):
        response = runner.invoke(app, [*args, *command])
        assert response.exit_code == 0, response.exception

    cli("extract", str(source), "--metadata", str(metadata))
    cli("normalize")
    cli("segment", str(metadata))
    cli("tasks")
    before = {path.name: path.read_bytes() for path in work.glob("*.json")}
    book = Book.model_validate_json(before["book.json"])
    job = Job.model_validate_json(before["tasks.json"])
    assert job.schema_version == 2 and job.pair == book.metadata.pair
    assert job.batches[0].items[0].source_text == "Am Morgen war der Hafen still."
    assert scan_book(book, Rules()).passages[0].alerts[0].kind == "generation"
    assert "Langue source de, langue cible en" in job.batches[0].messages()[0]["content"]
    other_pair = LanguagePair(source_language="de", target_language="fr")
    other = book.model_copy(
        update={
            "metadata": book.metadata.model_copy(
                update={"target_language": other_pair.target_language}
            )
        }
    )
    assert plan(other, Rules(), "faithful").batches[0].fingerprint() != job.batches[0].fingerprint()
    metadata.write_text(json.dumps({**data, "target_language": "fr"}))
    for command in [
        ("run", str(source), str(metadata), "--preview"),
        ("extract", str(source), "--metadata", str(metadata)),
        ("segment", str(metadata)),
    ]:
        rejected = runner.invoke(app, [*args, *command])
        assert rejected.exit_code != 0
        assert "couple de langues" in str(rejected.exception)
        assert {path.name: path.read_bytes() for path in work.glob("*.json")} == before


@pytest.mark.parametrize(
    ("tag", "model", "words", "expected"),
    [
        ("de-Latn-DE", "deu", ("der", "Hafen"), "der Hafen"),
        ("ja-Jpan-JP", "jpn", ("港", "が静か。"), "港が静か。"),
    ],
)
def test_ocr_uses_source_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tag: str,
    model: str,
    words: tuple[str, str],
    expected: str,
) -> None:
    source = tmp_path / "source.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().draw_rect(pymupdf.Rect(20, 20, 60, 60))
        pdf.save(source)
    metadata = tmp_path / "metadata.yaml"
    metadata.write_text(
        json.dumps(
            {
                "book_id": "harbor",
                "source_title": "Source",
                "target_title": "The harbor",
                "author": "Fictif",
                "source_language": tag,
                "target_language": "en",
            }
        )
    )
    work = tmp_path / "work"
    args = ["--workspace", str(work), "extract", str(source), "--metadata", str(metadata), "--ocr"]
    tsv = "level\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    tsv += f"5\t1\t1\t1\t10\t20\t30\t10\t92\t{words[0]}\n"
    tsv += f"5\t1\t1\t1\t45\t20\t32\t10\t87\t{words[1]}\n"

    def recognize(command: list[str], **_kwargs):
        assert command == ["tesseract", "stdin", "stdout", "-l", model, "tsv"]
        return subprocess.CompletedProcess(command, 0, stdout=tsv.encode())

    monkeypatch.setattr(readers.subprocess, "run", recognize)
    response = CliRunner().invoke(app, args)
    assert response.exit_code == 0, response.exception
    before = (work / "extracted.json").read_bytes()
    block = json.loads(before)["pages"][0]["blocks"][0]
    assert block["text"] == expected
    assert block["location"]["confidence"] == 87

    def missing_model(command: list[str], **_kwargs):
        raise subprocess.CalledProcessError(1, command, stderr=b"Failed loading language")

    monkeypatch.setattr(readers.subprocess, "run", missing_model)
    failure = CliRunner().invoke(app, args)
    assert failure.exit_code != 0
    assert f"modèle {model}" in str(failure.exception)
    assert (work / "extracted.json").read_bytes() == before


def test_source_profile_and_editorial_rules() -> None:
    japanese = profile_for("ja-Jpan-JP")
    assert kind_for("第一章　波", Rules(), japanese) == "chapter"
    assert kind_for("「海へ行こう。」", Rules(), japanese) == "dialogue"
    assert kind_for("第一章　波", Rules(chapter_pattern="Introduction"), japanese) == "paragraph"
    assert kind_for("Introduction", Rules(chapter_pattern="Introduction"), japanese) == "chapter"
    assert kind_for("Kapitel 2", Rules(), profile_for("de")) == "chapter"
    with pytest.raises(ValueError, match="Profil de langue source indisponible"):
        profile_for("ja-Latn")


def test_native_pdf_without_specialized_language_profile(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    sentence = "El puerto estaba tranquilo."
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((42, 100), sentence)
        pdf.save(source)
    pair = LanguagePair(source_language="es-ES", target_language="fr")
    rules = Rules(chapter_pattern=r"El puerto estaba tranquilo\.")
    extracted = readers.extract(source, rules, pair=pair)
    document = normalize(extracted, rules)
    assert document.pair == pair and not document.issues
    assert [(unit.source_text, unit.paragraph_type) for unit in document.units] == [
        (sentence, "chapter")
    ]
