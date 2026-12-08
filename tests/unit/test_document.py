import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from babel_quill.config import BlockAddress, Boundary, Rules
from babel_quill.extraction.readers import extract
from babel_quill.models.document import Bibliography, Block, Book, Extracted, Location, Page, digest
from babel_quill.preprocessing.normalize import normalize, normalize_text
from babel_quill.segmentation.segment import segment

SOURCE = digest("exemple")


@given(st.text(alphabet=st.characters(blacklist_categories=("Cs",))))
def test_nfc_idempotent(text: str) -> None:
    assert normalize_text(normalize_text(text)) == normalize_text(text)


def test_normalization_audit_and_literary_structure() -> None:
    def page(number: int, bodies: list[tuple[str, tuple[float, float, float, float]]]) -> Page:
        return Page(
            number=number,
            height=800,
            needs_ocr=False,
            blocks=[
                Block(
                    location=Location(
                        source_id=SOURCE,
                        page=number,
                        order=i,
                        method="pdf",
                        bbox=box,
                    ),
                    text=text,
                )
                for i, (text, box) in enumerate(bodies, 1)
            ],
        )

    pdf = Extracted(
        source_id=SOURCE,
        source_filename="fake.pdf",
        pages=[
            page(
                1,
                [
                    ("Колонтитул", (10, 5, 80, 20)),
                    ("И\u0306 Ёж пошёл\nдомой и", (20, 630, 400, 660)),
                ],
            ),
            page(
                2,
                [
                    ("Колонтитул", (10, 5, 80, 20)),
                    ("увидел море.", (20, 90, 400, 108)),
                    ("— По-\nрусски.\n— Ска-\nзала.\n— Мо-\nжет.", (20, 120, 400, 246)),
                ],
            ),
            page(3, [("Колонтитул", (10, 5, 80, 20)), ("Стих\nи строка", (20, 90, 200, 125))]),
        ],
    )
    result = normalize(
        pdf,
        Rules(
            boundaries=[Boundary(page=3, order=2, kind="verse")],
            dehyphenations={"Ска-зала": "Сказала"},
        ),
    )
    assert [unit.source_text_ru for unit in result.units] == [
        "Й Ёж пошёл домой и увидел море.",
        "— По-русски.",
        "— Сказала.",
        "— Мо-жет.",
        "Стих\nи строка",
    ]
    assert [loc.page for loc in result.units[0].source_locations] == [1, 2]
    assert result.units[-1].paragraph_type == "verse"
    assert sum(entry.action == "margin_removed" for entry in result.audit) == 3
    assert {issue.code for issue in result.issues} == {"ambiguous_hyphen"}
    assert (
        normalize(
            pdf,
            Rules(
                boundaries=[Boundary(page=3, order=2, kind="verse")],
                dehyphenations={"Ска-зала": "Сказала"},
            ),
        )
        == result
    )


def test_segmentation_integrity_and_stable_ids(
    tmp_path: Path,
    metadata: Bibliography,
) -> None:
    path = tmp_path / "text.txt"
    path.write_text("Предисловие\n\nГлава 1\n\nЧасть 1\n\nЛес.\n\nЛес.", encoding="utf-8")
    rules = Rules()
    normalized = normalize(extract(path, rules), rules)
    book = segment(normalized, metadata)
    assert segment(normalized, metadata) == book
    assert [x.source_text_ru for x in book.paragraphs()] == [
        x.source_text_ru for x in normalized.units
    ]
    assert len(book.chapters) == 2 and len(book.chapters[1].sections) == 2
    path.write_text("Вступление\n\nГлава 1\n\nЧасть 1\n\nПоле.\n\nЛес.\n\nЛес.", encoding="utf-8")
    updated = segment(normalize(extract(path, rules), rules), metadata)
    assert [p.paragraph_id for p in book.paragraphs() if p.source_text_ru == "Лес."] == [
        p.paragraph_id for p in updated.paragraphs() if p.source_text_ru == "Лес."
    ]
    assert Book.model_validate_json(book.model_dump_json()) == book
    data = json.loads(book.model_dump_json())
    paragraphs = data["chapters"][1]["sections"][1]["paragraphs"]
    paragraphs[1]["paragraph_id"] = paragraphs[0]["paragraph_id"]
    with pytest.raises(ValidationError, match="dupliqué"):
        Book.model_validate(data)


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", 22),
        ("source_id", "not-a-hash"),
        ("metadata", {"book_id": "test"}),
    ],
)
def test_invalid_schema(prepared: Book, field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Book.model_validate({**prepared.model_dump(), field: value})


def test_manual_split_and_merge(tmp_path: Path) -> None:
    path = tmp_path / "text.txt"
    path.write_text("Глава 1\nНачало.\n\nПродолжение.", encoding="utf-8")
    rules = Rules(
        boundaries=[
            Boundary(page=1, order=1, kind="chapter", split_before=[2]),
            Boundary(page=1, order=2, merge_previous=True),
        ]
    )
    result = normalize(extract(path, rules), rules)
    assert [(u.paragraph_type, u.source_text_ru) for u in result.units] == [
        ("chapter", "Глава 1"),
        ("paragraph", "Начало. Продолжение."),
    ]
    assert [loc.order for loc in result.units[-1].source_locations] == [1, 2]
    assert result.audit[-1].action == "manual_merge"


def test_page_continuation_across_footnote_keeps_dash_in_paragraph() -> None:
    blocks = [
        (1, 1, "Он увидел де-"),
        (1, 2, "Примечание."),
        (2, 1, "рево у дороги\n— высокое и старое."),
    ]
    pages = [
        Page(
            number=i,
            needs_ocr=False,
            blocks=[
                Block(
                    location=Location(source_id=SOURCE, page=n, order=order, method="pdf"),
                    text=text,
                )
                for n, order, text in blocks
                if n == i
            ],
        )
        for i in (1, 2)
    ]
    rules = Rules(
        boundaries=[
            Boundary(page=1, order=2, kind="note"),
            Boundary(
                page=2, order=1, continue_from=BlockAddress(page=1, order=1), keep_together=True
            ),
        ],
        dehyphenations={"де-рево": "дерево"},
    )
    result = normalize(Extracted(source_id=SOURCE, source_filename="fake.pdf", pages=pages), rules)
    assert [(u.paragraph_type, u.source_text_ru) for u in result.units] == [
        ("paragraph", "Он увидел дерево у дороги — высокое и старое."),
        ("note", "Примечание."),
    ]
    assert [(loc.page, loc.order) for loc in result.units[0].source_locations] == [(1, 1), (2, 1)]
    assert result.audit[-1].action == "manual_continuation"


def test_manual_block_order_preserves_provenance(tmp_path: Path) -> None:
    source = tmp_path / "blocks.txt"
    source.write_text("Первый.\n\nТретий.\n\nВторой.", encoding="utf-8")
    extracted = extract(source, Rules())
    normalized = normalize(extracted, Rules(block_order={1: [1, 3, 2]}))
    assert [unit.source_text_ru for unit in normalized.units] == ["Первый.", "Второй.", "Третий."]
    assert [unit.source_locations[0].order for unit in normalized.units] == [1, 3, 2]
    action = next(entry for entry in normalized.audit if entry.action == "manual_order")
    assert (action.before, action.after) == ("1 2 3", "1 3 2")
    with pytest.raises(ValueError, match="tous les citer une fois"):
        normalize(extracted, Rules(block_order={1: [1, 2, 2]}))
