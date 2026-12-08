import re
from collections.abc import Iterable

from babel_quill.config import GlossaryEntry


def select_terms(
    russian: str, entries: Iterable[GlossaryEntry], aliases: dict[str, str] | None = None
) -> dict[str, str]:
    source = russian.casefold()
    canonical = {}
    forms = {}
    for entry in entries:
        if entry.russian.strip() and entry.russian.casefold() in source:
            canonical[entry.russian] = entry.preferred
        forms.update(dict.fromkeys(entry.forms, entry.preferred))
    forms.update(aliases or {})
    additional = {
        term: preferred
        for term, preferred in forms.items()
        if term.strip()
        and preferred not in canonical.values()
        and re.search(rf"(?<!\w){re.escape(term)}(?!\w)", russian, re.IGNORECASE)
    }
    return {**canonical, **additional}
