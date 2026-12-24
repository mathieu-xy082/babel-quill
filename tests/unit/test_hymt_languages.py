import pytest

from babel_quill.models.document import LanguagePair
from babel_quill.translation.providers.hymt_languages import LANGUAGE_NAMES, hymt_languages


@pytest.mark.parametrize(
    ("source", "target", "names"),
    [
        ("de-DE", "fr-CA", ("German", "French")),
        ("es-ES", "zh-Hant-HK", ("Spanish", "Traditional Chinese")),
        ("zh-TW", "zh-Hans-HK", ("Traditional Chinese", "Simplified Chinese")),
        ("zh-yue-Hant", "hi", ("Cantonese", "Hindi")),
        ("kk-Arab", "kk-Cyrl-KZ", ("Arabic Kazakh", "Cyrillic Kazakh")),
        ("mn-Cyrl-MN", "mn-Mong-CN", ("Cyrillic Mongolian", "Traditional Mongolian")),
        ("ceb", "tl-PH", ("Cebuano", "Filipino")),
    ],
)
def test_hymt_resolves_languages_and_scripts(
    source: str, target: str, names: tuple[str, str]
) -> None:
    assert hymt_languages(LanguagePair(source_language=source, target_language=target)) == names


def test_catalog_is_available_as_source_and_target() -> None:
    assert len(LANGUAGE_NAMES) == 102
    for tag, name in LANGUAGE_NAMES.items():
        if tag != "en":
            assert hymt_languages(LanguagePair(source_language=tag, target_language="en")) == (
                name,
                "English",
            )
            assert hymt_languages(LanguagePair(source_language="en", target_language=tag)) == (
                "English",
                name,
            )


@pytest.mark.parametrize(
    ("source", "target", "message"),
    [
        ("fr", "tlh", "indisponible"),
        ("ja-Latn", "en", "indisponible"),
        ("zh-Latn", "fr", "indisponible"),
        ("en-US", "en-GB", "distinctes"),
    ],
)
def test_hymt_rejects_unknown_languages_and_same_prompt_language(
    source: str, target: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        hymt_languages(LanguagePair(source_language=source, target_language=target))
