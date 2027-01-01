import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from babel_quill.config import Rules
from babel_quill.contracts.portable import PortableBook, project_txt_book, xml_text
from babel_quill.extraction.readers import extract
from babel_quill.language_profiles import profile_for
from babel_quill.models.document import Bibliography, Book, LanguagePair, clean_text, digest
from babel_quill.preprocessing.normalize import kind_for, normalize
from babel_quill.segmentation.segment import segment
from babel_quill.translation.providers.hymt import completion_payload, prompt_version_for
from babel_quill.translation.providers.hymt_languages import uses_word_spaces

FIXTURES = Path(__file__).parents[1] / "fixtures" / "portable-v1"
VECTORS = json.loads((FIXTURES / "vectors.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda case: case["name"])
def test_desktop_projection_and_generation(case, tmp_path):
    golden = case["book"]
    metadata = Bibliography.model_validate(golden["metadata"])
    source = tmp_path / "sample.txt"
    source.write_bytes(case["raw_source"].encode("utf-8"))
    # Exercise what the desktop actually writes and reads, including the legacy aliases.
    extracted = extract(source, Rules(), pair=metadata.pair)
    normalized = normalize(extracted, Rules())
    book = segment(normalized, metadata)
    baseline = case["desktop_baseline"]
    assert digest(extracted.model_dump_json()) == baseline["extracted"]
    assert digest(normalized.model_dump_json()) == baseline["normalized"]
    assert digest(book.model_dump_json()) == baseline["book"]
    snapshot = json.loads(book.model_dump_json())
    assert snapshot["schema_version"] == case["desktop_version"]
    para = snapshot["chapters"][0]["sections"][0]["paragraphs"][0]
    if case["desktop_version"] == 1:
        assert "title_ru" in snapshot["metadata"] and "source_language" in snapshot["metadata"]
        assert "source_text_ru" in para and "source_text" not in para
    else:
        assert "source_title" in snapshot["metadata"] and "source_text" in para
    provider = dict(
        provider="fixture", model="fixture", prompt_version="fixture", input_hash=digest("fixture")
    )
    paragraphs = [
        p for ch in snapshot["chapters"] for sec in ch["sections"] for p in sec["paragraphs"]
    ]
    for raw, unit in zip(paragraphs, golden["units"], strict=True):
        if unit["translation_revision"]:
            raw["translation_revision"] = [
                dict(
                    revision,
                    provider_metadata=provider,
                    issues=[dict(code="synthetic", message="Échec fictif")]
                    if revision["status"] == "failed"
                    else [],
                )
                for revision in unit["translation_revision"]
            ]
            raw["validation_status"] = unit["validation_status"]
    assert project_txt_book(Book.model_validate(snapshot)).model_dump(mode="json") == golden
    portable = PortableBook.model_validate_json(json.dumps(golden, ensure_ascii=True))
    assert portable.model_dump(mode="json") == golden
    sample = portable.units[case["sample_index"]]
    assert sample.translation_text == case["sample_translation_text"]
    assert sample.translation_status == case["sample_translation_status"]
    first_text = sample.source_text
    assert xml_text(first_text) == case["xml_text"]
    assert uses_word_spaces(metadata.source_language) == case["source_word_spaces"]
    assert prompt_version_for(metadata.pair) == case["prompt_version"]
    payload = completion_payload(
        "fixture-model", 64, first_text, dict(case["glossary"]), pair=metadata.pair
    )
    assert payload == case["payload"]
    assert digest(json.dumps(payload)) == baseline["request"]


def _mutated_book(case):
    value = json.loads(json.dumps(VECTORS["cases"][0]["book"]))
    path = case["path"]
    target = value
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = case["value"]
    return value


@pytest.mark.parametrize("case", VECTORS["invalid"], ids=lambda case: case["name"])
def test_rejects_incompatible_portable_books(case):
    with pytest.raises(ValidationError, match=case["error"]):
        PortableBook.model_validate(_mutated_book(case))


def test_preserves_multiple_locations_in_given_order():
    book = _mutated_book(VECTORS["multi_location"])
    assert PortableBook.model_validate(book).model_dump(mode="json") == book


@pytest.mark.parametrize("case", VECTORS["text"], ids=lambda case: case["name"])
def test_text_vectors(case):
    assert clean_text(case["raw"]) == case["nfc"]
    assert xml_text(case["nfc"]) == case["xml"]


@pytest.mark.parametrize("case", VECTORS["languages"], ids=lambda case: case["source"])
def test_language_resolution_vectors(case):
    pair = LanguagePair(source_language=case["source"], target_language=case["target"])
    assert [pair.source_language, pair.target_language] == case["canonical"]
    if case["message"] is None:
        with pytest.raises(ValueError):
            completion_payload("fixture-model", 64, "x", {}, pair=pair)
    else:
        assert completion_payload("fixture-model", 64, "x", {}, pair=pair)["messages"] == [
            {"role": "user", "content": case["message"]}
        ]


@pytest.mark.parametrize("case", VECTORS["source_profiles"], ids=lambda case: case["tag"])
def test_source_profiles_match_shared_vectors(case):
    tag = LanguagePair(source_language=case["tag"], target_language="fr").source_language
    profile = profile_for(tag, generic_text=True)
    assert bool(re.fullmatch(profile.chapter_pattern, case["text"])) == case["chapter"]
    assert bool(re.match(profile.dialogue_pattern, case["text"])) == case["dialogue"]
    assert profile.word_separator == case["separator"]


@pytest.mark.parametrize(
    "template", VECTORS["heading_separators"]["templates"], ids=lambda item: item["tag"]
)
@pytest.mark.parametrize(
    "separator", VECTORS["heading_separators"]["separators"], ids=lambda item: item["name"]
)
def test_desktop_heading_line_terminators(template, separator):
    profile = profile_for(template["tag"])
    char = separator["text"]
    for kind in ("chapter", "section"):
        prefix = template[kind]
        expected = "paragraph" if separator["is_line_end"] else kind
        assert kind_for(f"{prefix}{char}B", Rules(), profile) == expected
    assert (re.search(r"^A$", "A" + char) is not None) == separator["is_line_end"]


def test_source_and_glossary_are_opaque_data():
    case = VECTORS["opaque_prompt"]
    pair = LanguagePair(source_language="de", target_language="en")
    payload = completion_payload(
        "fixture-model", 64, case["source"], dict(case["glossary"]), pair=pair
    )
    assert payload["messages"] == [{"role": "user", "content": case["message"]}]
    assert "tools" not in payload and "system" not in payload


def test_txt_projection_refuses_desktop_pdf(tmp_path):
    import pymupdf

    source = tmp_path / "sample.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 100), "Das Licht am Hafen wird heller.")
        pdf.save(source)
    metadata = Bibliography.model_validate(VECTORS["cases"][1]["book"]["metadata"])
    book = segment(normalize(extract(source, Rules(), pair=metadata.pair), Rules()), metadata)
    assert book.schema_version == 2
    with pytest.raises(ValueError, match="Only desktop v1/v2 TXT"):
        project_txt_book(book)
