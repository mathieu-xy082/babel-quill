"""Générer un aperçu EPUB à partir d’un court texte fictif russe–français."""

from pathlib import Path
from tempfile import mkdtemp

from babel_quill.config import Rules
from babel_quill.export.cases import CaseAnnotations, CaseWord
from babel_quill.export.epub import export
from babel_quill.export.segments import ReadingAlignment, ReadingPair
from babel_quill.models.document import Bibliography
from babel_quill.pipeline import workflow
from babel_quill.storage.local import Workspace
from babel_quill.translation.jobs import Result, Results, plan


def main() -> None:
    pairs = [
        ReadingPair(
            ru="У старого маяка Анна открыла книгу.",
            fr="Près du vieux phare, Anna a ouvert un livre.",
        ),
        ReadingPair(
            ru="Она показала брату рисунок, сделанный карандашом.",
            fr="Elle a montré à son frère un dessin au crayon.",
        ),
        ReadingPair(
            ru="Они долго говорили о море.",
            fr="Ils ont parlé longtemps de la mer.",
        ),
    ]
    metadata = Bibliography(
        book_id="le-vieux-phare",
        title_ru="У старого маяка",
        title_fr="Près du vieux phare",
        author="Babel Quill · récit de démonstration",
    )
    rules = Rules()
    root = Path(".babel-quill-work")
    root.mkdir(exist_ok=True)
    work = Workspace(Path(mkdtemp(prefix="demo-", dir=root)))

    russian = " ".join(pair.source_text for pair in pairs)
    french = " ".join(pair.translation_text for pair in pairs)
    source = work.path("source.txt")
    source.write_text(russian + "\n", encoding="utf-8")
    workflow.import_source(work, source, rules, ocr=False)
    workflow.clean_source(work, rules)
    book = workflow.build_book(work, metadata, rules)
    (paragraph,) = book.paragraphs()

    job = plan(book, rules, "faithful")
    translation = Results(results=[Result(id=paragraph.paragraph_id, text=french)])
    workflow.import_results(work, book, job, translation, label="Exemple fourni", assisted=False)

    alignment = ReadingAlignment(paragraphs={paragraph.paragraph_id: pairs})
    cases = CaseAnnotations(
        paragraphs={
            paragraph.paragraph_id: [
                CaseWord(index=2, word="маяка", case="gen"),
                CaseWord(index=5, word="книгу", case="acc"),
                CaseWord(index=8, word="брату", case="dat"),
                CaseWord(index=11, word="карандашом", case="ins"),
                CaseWord(index=16, word="море", case="prep"),
            ]
        }
    )
    book, report = workflow.validate(work, preview=True)
    print(export(work, book, report, preview=True, alignment=alignment))
    print(export(work, book, report, preview=True, alignment=alignment, cases=cases))


if __name__ == "__main__":
    main()
