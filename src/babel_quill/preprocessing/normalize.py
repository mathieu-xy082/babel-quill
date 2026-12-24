import re
from collections import Counter
from collections.abc import Callable

from babel_quill.config import BlockAddress, Rules
from babel_quill.extraction.readers import typical_line_height
from babel_quill.language_profiles import RUSSIAN, LanguageProfile, profile_for
from babel_quill.models.document import (
    Audit,
    Block,
    Extracted,
    Issue,
    Kind,
    Location,
    Normalized,
    Page,
    Unit,
    digest,
    nfc,
)

HYPHEN = re.compile(r"([^\W\d_]+)([-‐])\n([^\W\d_]+)")


def normalize_text(text: str) -> str:
    return nfc(text.replace("\r\n", "\n").replace("\r", "\n")).strip()


def margin(page: Page, block: Block) -> str | None:
    box = block.location.bbox
    if not page.height or box is None or "\n" in block.text.strip():
        return None
    if box[3] <= page.height * 0.09:
        return "top"
    if box[1] >= page.height * 0.91:
        return "bottom"
    return None


def kind_for(text: str, rules: Rules, profile: LanguageProfile = RUSSIAN) -> Kind:
    chapter = (
        rules.chapter_pattern if rules.chapter_pattern is not None else profile.chapter_pattern
    )
    section = (
        rules.section_pattern if rules.section_pattern is not None else profile.section_pattern
    )
    if re.fullmatch(chapter, text):
        return "chapter"
    if re.fullmatch(section, text):
        return "section"
    if re.fullmatch(rules.separator_pattern, text):
        return "separator"
    if re.match(profile.dialogue_pattern, text):
        return "dialogue"
    return "paragraph"


def normalize(document: Extracted, rules: Rules) -> Normalized:
    if document.epub:
        if rules.block_order or rules.boundaries or rules.note_links:
            raise ValueError("Les corrections par page ne s’appliquent pas à une source EPUB")
        return Normalized(
            schema_version=3,
            languages=document.languages,
            source_id=document.source_id,
            extraction_hash=digest(document.model_dump_json()),
            units=document.epub.units,
            audit=[],
            issues=document.epub.issues,
            epub_toc=document.epub.toc,
        )
    profile = profile_for(document.pair.source_language, generic_text=True)
    repeated: Counter[tuple[str, str]] = Counter()
    page_numbers: Counter[tuple[str, int]] = Counter()
    for page in document.pages:
        margin_text = {
            (edge, block.text.strip())
            for block in page.blocks
            if (edge := margin(page, block))
            and kind_for(block.text.strip(), rules, profile) == "paragraph"
        }
        repeated.update({(edge, text.casefold()) for edge, text in margin_text})
        page_numbers.update(
            {
                (edge, int(text) - page.number)
                for edge, text in margin_text
                if re.fullmatch(r"[0-9]{1,6}", text)
            }
        )
    corrections = {(item.page, item.order): item for item in rules.boundaries}
    if len(corrections) != len(rules.boundaries):
        raise ValueError("Corrections de frontières dupliquées")
    issues = [issue for page in document.pages for issue in page.issues]
    audit: list[Audit] = []
    units: list[Unit] = []
    previous_page: Page | None = None
    foreign_pages = rules.block_order.keys() - {page.number for page in document.pages}
    if foreign_pages:
        raise ValueError(f"Ordre de blocs fourni pour des pages absentes : {sorted(foreign_pages)}")
    for page in document.pages:
        first_retained = True
        for block in ordered_blocks(page, rules.block_order.get(page.number), audit):
            location = block.location
            correction = corrections.pop((location.page, location.order), None)
            text = normalize_text(block.text)
            edge = margin(page, block)
            if (
                correction is None
                and edge
                and (
                    repeated[edge, text.casefold()] >= 3
                    or (
                        re.fullmatch(r"[0-9]{1,6}", text)
                        and page_numbers[edge, int(text) - page.number] >= 3
                    )
                )
            ):
                audit.append(
                    Audit(action="margin_removed", source_locations=[location], before=block.text)
                )
                continue

            def hyphen(match: re.Match[str]) -> str:
                word = match[1] + "-" + match[3]
                if word not in rules.dehyphenations:
                    issues.append(
                        Issue(
                            code="ambiguous_hyphen",
                            message=f"Page {location.page}, bloc {location.order} : {word}",
                        )
                    )
                return rules.dehyphenations.get(word, match[1] + match[2] + match[3])

            parts = re.split(rf"\n[ \t]*\n+|\n(?={profile.dialogue_break})", text)
            if correction and correction.keep_together:
                parts = [text]
            if correction and correction.split_lines:
                parts = text.splitlines()
            if correction and correction.split_before:
                lines = text.splitlines()
                if correction.split_before[-1] > len(lines):
                    raise ValueError(
                        f"Coupe hors bloc : page {location.page}, bloc {location.order}"
                    )
                cuts = [0, *(n - 1 for n in correction.split_before), len(lines)]
                parts = ["\n".join(lines[a:b]) for a, b in zip(cuts, cuts[1:])]
            for index, part in enumerate(parts):
                kind = (
                    correction.kind
                    if correction and (not index or correction.split_lines)
                    else kind_for(part, rules, profile)
                )
                value = part
                if location.method != "txt" and kind in ("paragraph", "dialogue"):
                    value = HYPHEN.sub(hyphen, value.replace("\u00ad\n", ""))
                    value = re.sub(r"[ \t]*\n[ \t]*", profile.word_separator, value)
                if not value.strip():
                    continue
                if value != part or correction or part != block.text:
                    audit.append(
                        Audit(
                            action="manual_boundary" if correction else "normalize",
                            source_locations=[location],
                            before=block.text,
                            after=value,
                        )
                    )
                current = Unit(paragraph_type=kind, source_locations=[location], source_text=value)
                if correction and correction.continue_from is not None and index == 0:
                    i = continuation_index(units, correction.continue_from)
                    units[i], action = join_units(
                        units[i], current, "manual_continuation", hyphen, profile
                    )
                    audit.append(action)
                elif correction and correction.merge_previous and index == 0:
                    if not units or units[-1].paragraph_type in ("chapter", "section", "separator"):
                        raise ValueError("Fusion impossible avec l’unité précédente")
                    units[-1], action = join_units(
                        units[-1], current, "manual_merge", hyphen, profile
                    )
                    audit.append(action)
                elif (
                    first_retained
                    and index == 0
                    and correction is None
                    and units
                    and previous_page
                    and profile.join_pages
                    and can_join(units[-1], current, previous_page, page)
                ):
                    units[-1], action = join_units(units[-1], current, "page_join", hyphen, profile)
                    audit.append(action)
                else:
                    units.append(current)
                first_retained = False
        previous_page = page
    if corrections:
        raise ValueError(f"Corrections sans bloc source : {sorted(corrections)}")
    if not units:
        raise ValueError("Aucun texte exploitable après extraction")
    return Normalized(
        schema_version=document.schema_version,
        languages=document.languages,
        source_id=document.source_id,
        extraction_hash=digest(document.model_dump_json()),
        units=units,
        audit=audit,
        issues=issues,
    )


def ordered_blocks(page: Page, order: list[int] | None, audit: list[Audit]) -> list[Block]:
    if order is None:
        return page.blocks
    blocks = {block.location.order: block for block in page.blocks}
    if sorted(order) != sorted(blocks):
        raise ValueError(f"L’ordre des blocs de la page {page.number} doit tous les citer une fois")
    if order == list(blocks):
        return page.blocks
    ordered = [blocks[index] for index in order]
    audit.append(
        Audit(
            action="manual_order",
            source_locations=[block.location for block in ordered],
            before=" ".join(map(str, blocks)),
            after=" ".join(map(str, order)),
        )
    )
    return ordered


def continuation_index(units: list[Unit], origin: BlockAddress) -> int:
    matches = [
        index
        for index, unit in enumerate(units)
        if any(
            isinstance(loc, Location) and (loc.page, loc.order) == (origin.page, origin.order)
            for loc in unit.source_locations
        )
    ]
    if (
        len(matches) != 1
        or units[matches[0]].paragraph_type not in ("paragraph", "dialogue")
        or any(unit.paragraph_type != "note" for unit in units[matches[0] + 1 :])
    ):
        raise ValueError(
            f"Continuation sans fragment narratif unique : {origin.page}/{origin.order}"
        )
    return matches[0]


def join_units(
    before: Unit,
    after: Unit,
    action: str,
    hyphen: Callable[[re.Match[str]], str],
    profile: LanguageProfile = RUSSIAN,
) -> tuple[Unit, Audit]:
    original = before.source_text + "\n" + after.source_text
    left, right = before.source_text, after.source_text
    if left.endswith("\u00ad"):
        joined = left.removesuffix("\u00ad") + right
    elif (match := HYPHEN.search(original)) and match.start(2) == len(left) - 1:
        joined = original[: match.start()] + hyphen(match) + original[match.end() :]
    else:
        joined = left + profile.word_separator + right
    locations = before.source_locations + after.source_locations
    return (
        Unit(paragraph_type=before.paragraph_type, source_locations=locations, source_text=joined),
        Audit(
            action=action,
            source_locations=locations,
            before=original,
            after=joined,
        ),
    )


def can_join(before: Unit, after: Unit, previous: Page, current: Page) -> bool:
    last = before.source_locations[-1]
    first = after.source_locations[0]
    height = typical_line_height(current) or 12
    return bool(
        isinstance(first, Location)
        and isinstance(last, Location)
        and before.paragraph_type in ("paragraph", "dialogue")
        and after.paragraph_type == "paragraph"
        and first.page == last.page + 1
        and last.bbox
        and first.bbox
        and previous.height
        and last.bbox[3] >= previous.height * 0.78
        and first.bbox[1] <= height * 8
        and abs(last.bbox[0] - first.bbox[0]) < height
        and not re.search(r'[.!?…»"—-]$', before.source_text)
        and after.source_text[0].islower()
    )
