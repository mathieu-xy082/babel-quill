"""Language names used in Hy-MT3 prompts for the catalog published by Tencent."""

from babel_quill.models.document import LanguagePair
from babel_quill.models.language import LANGTAG

# Both official Hy-MT3 GGUF model cards publish this catalog.
# https://huggingface.co/tencent/Hy-MT3-7B-GGUF#supported-languages
LANGUAGE_NAMES = {
    "af": "Afrikaans",
    "am": "Amharic",
    "ar": "Arabic",
    "as": "Assamese",
    "az": "Azerbaijani",
    "ba": "Bashkir",
    "be": "Belarusian",
    "bg": "Bulgarian",
    "bn": "Bengali",
    "bo": "Tibetan",
    "ca": "Catalan",
    "ceb": "Cebuano",
    "ckb": "Central Kurdish",
    "cs": "Czech",
    "cy": "Welsh",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "eo": "Esperanto",
    "es": "Spanish",
    "et": "Estonian",
    "eu": "Basque",
    "fa": "Persian",
    "fi": "Finnish",
    "fil": "Filipino",
    "fr": "French",
    "ga": "Irish",
    "gd": "Scottish Gaelic",
    "gl": "Galician",
    "gu": "Gujarati",
    "he": "Hebrew",
    "hi": "Hindi",
    "hr": "Croatian",
    "ht": "Haitian Creole",
    "hu": "Hungarian",
    "hy": "Armenian",
    "id": "Indonesian",
    "is": "Icelandic",
    "it": "Italian",
    "ja": "Japanese",
    "jv": "Javanese",
    "ka": "Georgian",
    "kk-Arab": "Arabic Kazakh",
    "kk-Cyrl": "Cyrillic Kazakh",
    "km": "Khmer",
    "kn": "Kannada",
    "ko": "Korean",
    "ku": "Kurdish",
    "ky": "Kyrgyz",
    "lb": "Luxembourgish",
    "lo": "Lao",
    "lt": "Lithuanian",
    "lv": "Latvian",
    "mg": "Malagasy",
    "mk": "Macedonian",
    "ml": "Malayalam",
    "mn-Cyrl": "Cyrillic Mongolian",
    "mn-Mong": "Traditional Mongolian",
    "mr": "Marathi",
    "ms": "Malay",
    "mt": "Maltese",
    "my": "Burmese",
    "nb": "Norwegian Bokmål",
    "ne": "Nepali",
    "nl": "Dutch",
    "nn": "Norwegian Nynorsk",
    "or": "Odia",
    "pa": "Punjabi",
    "pl": "Polish",
    "ps": "Pashto",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sa": "Sanskrit",
    "sd": "Sindhi",
    "si": "Sinhala",
    "sk": "Slovak",
    "sl": "Slovenian",
    "so": "Somali",
    "sq": "Albanian",
    "sr": "Serbian",
    "su": "Sundanese",
    "sv": "Swedish",
    "sw": "Swahili",
    "ta": "Tamil",
    "te": "Telugu",
    "tg": "Tajik",
    "th": "Thai",
    "tk": "Turkmen",
    "tr": "Turkish",
    "tt": "Tatar",
    "ug": "Uyghur",
    "uk": "Ukrainian",
    "ur": "Urdu",
    "uz": "Uzbek",
    "vi": "Vietnamese",
    "war": "Waray",
    "yi": "Yiddish",
    "yue": "Cantonese",
    "zh-Hans": "Simplified Chinese",
    "zh-Hant": "Traditional Chinese",
}
SCRIPT_DEFAULTS = {"zh": "Hans", "kk": "Arab", "mn": "Mong"}
PROFILE_SCRIPTS = {"ru": "cyrl", "fr": "latn", "de": "latn", "en": "latn", "ja": "jpan"}
UNSPACED_LANGUAGES = {"bo", "cmn", "ja", "km", "lo", "my", "th", "yue", "zh"}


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
