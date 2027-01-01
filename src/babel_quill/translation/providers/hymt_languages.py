"""Language names used in Hy-MT3 prompts for the catalog published by Tencent."""

from babel_quill.contracts.profile import PROFILE
from babel_quill.models.document import LanguagePair
from babel_quill.models.language import LANGTAG

# Same catalog as the desktop before M03 (Tencent's Hy-MT3 GGUF model cards).
LANGUAGE_NAMES = PROFILE["language_names"]
SCRIPT_DEFAULTS = PROFILE["script_defaults"]
PROFILE_SCRIPTS = PROFILE["profile_scripts"]
UNSPACED_LANGUAGES = frozenset(PROFILE["unspaced_languages"])


def prompt_language(tag: str) -> str:
    folded = tag.lower()
    match = LANGTAG.fullmatch(folded)
    parts = folded.split("-")
    base = parts[0]
    if match is None:
        raise ValueError(f"Langue Hy‑MT3 indisponible : {tag}")
    # Recognize the extended Chinese tags and the spelling used by Tencent for Filipino.
    if len(parts) > 1 and len(parts[1]) == 3 and parts[1].isalpha():
        base = parts[1] if base == "zh" and parts[1] in {"cmn", "yue"} else ""
    base = {"cmn": "zh", "tl": "fil"}.get(base, base)
    script = match["script"]
    if base in SCRIPT_DEFAULTS:
        default = SCRIPT_DEFAULTS[base]
        if base == "zh" and match["region"] in {"tw", "hk", "mo"}:
            default = "Hant"
        key = f"{base}-{script.title() if script else default}"
    else:
        key = base if script in (None, PROFILE_SCRIPTS.get(base, script)) else ""
    if (name := LANGUAGE_NAMES.get(key)) is None:
        raise ValueError(f"Langue Hy‑MT3 indisponible : {tag}")
    return name


def hymt_languages(pair: LanguagePair) -> tuple[str, str]:
    source = prompt_language(pair.source_language)
    target = prompt_language(pair.target_language)
    if source == target:
        raise ValueError(f"Hy‑MT3 attend deux langues ou écritures distinctes : {source}")
    return source, target


def uses_word_spaces(tag: str) -> bool:
    return tag.split("-", 1)[0].lower() not in UNSPACED_LANGUAGES
