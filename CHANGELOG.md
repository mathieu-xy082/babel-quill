# Changelog

## [Unreleased]

## [0.2.0] - 2026-12-07

### Added

- Run the Russian-to-French first pass offline with Hy‑MT3 and llama.cpp through `translate-local` or `run --local-config`. Apply the book glossary, resume from saved checkpoints, and export a bilingual EPUB through the existing pipeline.
- Record a versioned manifest and checksums for 1,808 bilingual reference pairs with fixed tuning and evaluation splits. Store the literary texts and splits in the local workspace.
- Compare local translation settings on the same passages using chrF2, coverage, truncation counts, and glossary matches. Evaluate the full reference corpus with resumable, parallel inference.

## [0.1.0] - 2026-12-07

Initial release of the local pipeline for producing bilingual Russian–French editions.

### Added

- Import UTF-8 text and PDFs, with optional Russian OCR. Editorial rules can correct hyphenation, reorder blocks on a page, and link footnote references to their notes.
- Translate and revise in JSON batches, with chapter selection and revision history. The optional OpenAI adapter estimates costs before sending requests and enforces a per-book spending cap in USD across runs.
- Export EPUB 3 previews of work in progress and validate complete editions with EPUBCheck. Align short Russian and French passages for alternating display. An optional reading aid highlights five Russian grammatical cases from annotations and includes a legend at the start of the book.

### Fixed

- Preserve paragraphs that continue across page breaks, including when a footnote interrupts the text.
- Pin PDM and its installation dependencies in GitHub Actions to fix the `hishel` startup error.

[Unreleased]: https://github.com/mathieu-xy082/ruslit-bilingual/compare/v0.2.0...main
[0.2.0]: https://github.com/mathieu-xy082/ruslit-bilingual/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mathieu-xy082/ruslit-bilingual/releases/tag/v0.1.0
