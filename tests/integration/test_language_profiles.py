import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from babel_quill.cli import app
from babel_quill.config import Rules
from babel_quill.models.document import Book, LanguagePair
from babel_quill.translation.jobs import Job, plan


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
