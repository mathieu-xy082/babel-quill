"""Single versioned resource for the desktop and JVM Hy-MT3 contract."""

import json
from importlib.resources import files
from typing import Final, TypedDict


class SourceProfile(TypedDict):
    script: str | None
    ocr_model: str | None
    chapter_pattern: str
    section_pattern: str
    dialogue_pattern: str
    dialogue_break: str
    word_separator: str
    join_pages: bool
    min_letters: int


class GenerationProfile(TypedDict):
    legacy_pair: list[str]
    legacy_prompt_version: str
    multilingual_prompt_version: str
    sampling: dict[str, int | float]
    cache_prompt: bool
    role: str
    translation: str
    glossary_header: str
    glossary_entry: str


class ContractProfile(TypedDict):
    profile_version: int
    book_format: str
    book_version: int
    language_tag_regex: str
    private_use_regex: str
    grandfathered: list[str]
    language_names: dict[str, str]
    script_defaults: dict[str, str]
    profile_scripts: dict[str, str]
    unspaced_languages: list[str]
    source_profiles: dict[str, SourceProfile]
    generic_text: SourceProfile
    generation: GenerationProfile


PROFILE: Final[ContractProfile] = json.loads(
    files("babel_quill.contracts").joinpath("data", "m03-v1.json").read_text(encoding="utf-8")
)
if PROFILE["profile_version"] != 1:
    raise ValueError("Unsupported M03 profile version")
