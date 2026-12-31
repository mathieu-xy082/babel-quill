"""Well-formed BCP 47 tags, independent of the installed language profiles."""

import re
from typing import Annotated

from pydantic import AfterValidator

from babel_quill.contracts.profile import PROFILE

LANGTAG = re.compile(PROFILE["language_tag_regex"])
PRIVATE_USE = re.compile(PROFILE["private_use_regex"])
GRANDFATHERED = frozenset(PROFILE["grandfathered"])


def language_tag(value: str) -> str:
    if not value.isascii():
        raise ValueError(f"Balise de langue BCP 47 invalide : {value}")
    tag = value.lower()
    if tag in GRANDFATHERED or PRIVATE_USE.fullmatch(tag):
        return tag
    match = LANGTAG.fullmatch(tag)
    if match is None:
        raise ValueError(f"Balise de langue BCP 47 invalide : {value}")
    variants = match["variants"].split("-")[1:]
    extensions = [part for part in match["extensions"].split("-") if len(part) == 1]
    if len(variants) != len(set(variants)) or len(extensions) != len(set(extensions)):
        raise ValueError(f"Sous-balise BCP 47 dupliquée : {value}")
    for group, case in (("script", str.title), ("region", str.upper)):
        start, end = match.span(group)
        if start != -1:
            tag = tag[:start] + case(tag[start:end]) + tag[end:]
    return tag


LanguageTag = Annotated[str, AfterValidator(language_tag)]
