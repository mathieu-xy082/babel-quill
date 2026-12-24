import re
from collections.abc import Iterable

from babel_quill.config import GlossaryEntry


def select_terms(
    source_text: str,
    entries: Iterable[GlossaryEntry],
    aliases: dict[str, str] | None = None,
    *,
    standalone_forms: bool = True,
) -> dict[str, str]:
    source = source_text.casefold()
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
        and (
            re.search(rf"(?<!\w){re.escape(term)}(?!\w)", source_text, re.IGNORECASE)
            if standalone_forms
            else term.casefold() in source
        )
    }
    return {**canonical, **additional}
