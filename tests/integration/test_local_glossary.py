from babel_quill.config import GlossaryEntry, Rules
from babel_quill.translation.glossary_build import glossary_candidates


def test_glossary_candidates_require_multiple_passages_and_respect_editorial_entries() -> None:
    passages = [
        ("p-one", "Утром мы встретили Марию. Библиотека открылась."),
        ("p-two", "Мы говорили с Марией и слушали РСП."),
        ("p-three", "Летом РСП снова работала. Библиотека открылась."),
    ]
    result = glossary_candidates(passages, [], 10)
    assert {candidate.russian for candidate in result} == {"Марию", "РСП"}
    name = next(candidate for candidate in result if candidate.russian == "Марию")
    assert name.forms == ["Марией"]
    assert [example.paragraph for example in name.occurrences] == ["p-one", "p-two"]
    rules = Rules(glossary=[GlossaryEntry(russian="Мария", preferred="Maria", forms=["Марией"])])
    assert [
        candidate.russian for candidate in glossary_candidates(passages, rules.glossary, 10)
    ] == ["РСП"]
