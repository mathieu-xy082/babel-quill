"""Source-language rules for extraction and normalization."""

from dataclasses import dataclass

from babel_quill.contracts.profile import PROFILE
from babel_quill.models.language import LANGTAG


@dataclass(frozen=True)
class LanguageProfile:
    script: str | None
    ocr_model: str | None
    chapter_pattern: str
    section_pattern: str
    dialogue_pattern: str = r"^[—–]\s*"
    dialogue_break: str = r"[—–]\s"
    word_separator: str = " "
    join_pages: bool = True
    min_letters: int = 12


PROFILES = {tag: LanguageProfile(**data) for tag, data in PROFILE["source_profiles"].items()}
RUSSIAN = PROFILES["ru"]
GENERIC_TEXT = LanguageProfile(**PROFILE["generic_text"])


def profile_for(tag: str, *, generic_text: bool = False) -> LanguageProfile:
    if tag in PROFILES:
        return PROFILES[tag]
    profile = PROFILES.get(tag.split("-", 1)[0])
    match = LANGTAG.fullmatch(tag.lower())
    if profile and profile.script and match and match["script"] in (None, profile.script.lower()):
        return profile
    if generic_text:
        return GENERIC_TEXT
    raise ValueError(f"Profil de langue source indisponible : {tag}")
