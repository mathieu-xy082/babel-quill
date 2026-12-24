"""Source-language rules for extraction and normalization."""

from dataclasses import dataclass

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


RUSSIAN = LanguageProfile("Cyrl", "rus", r"(?i)^(глава\s+.+|пролог|эпилог)$", r"(?i)^часть\s+.+$")
GENERIC_TEXT = LanguageProfile(
    None, None, r"(?!)", r"(?!)", word_separator="\n", join_pages=False, min_letters=6
)
PROFILES = {
    "ru": RUSSIAN,
    "de": LanguageProfile(
        "Latn",
        "deu",
        r"(?i)^(kapitel\s+.+|prolog|epilog)$",
        r"(?i)^teil\s+.+$",
        dialogue_pattern=r"^(?:[—–]\s*|[„»])",
        dialogue_break=r"(?:[—–]\s|[„»])",
    ),
    "ja": LanguageProfile(
        "Jpan",
        "jpn",
        r"^(?:第[0-9０-９一二三四五六七八九十百千〇零]+章(?:\s*.*)?|序章|終章)$",
        r"^第[0-9０-９一二三四五六七八九十百千〇零]+[部節](?:\s*.*)?$",
        dialogue_pattern=r"^[「『]",
        dialogue_break=r"[「『]",
        word_separator="",
        join_pages=False,
        min_letters=6,
    ),
}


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
