# Changelog

## [Unreleased]

### Fixed

- Keep Android segment translation running while switching apps, using a floating window, or recreating the screen. Show the current phase and output token budget, preserve partial text and metrics in memory, and allow explicit cancellation from the app or a private progress notification.
- Reserve the verified Android model before starting the foreground service. A cancelled, delayed or rejected start no longer blocks a retry or lets an older command stop it.

## [0.13.0] - 2027-01-02 - Offline Android translation

### Added

- Translate a Russian segment into French offline on Android with the verified Hy‑MT3 model and an ARM64 CPU-only llama.cpp JNI engine. Show load time, first-token latency, token counts and generation speed, and distinguish cancellation and truncated output from completion.

### Fixed

- Keep the translation UI responsive and release the verified model lease when cancellation occurs before or during a job. Reject empty or whitespace-only completed translations and test cancellation, retry and native session reuse.

### Validation

- Build and verify the ARM64 CPU-only APK and run a Linux JNI smoke test with synthetic weights. On-device inference with the real GGUF, including cancellation during native decoding, remains to be validated on the Huawei P60 Pro.

## [0.12.0] - 2027-01-01 - Local GGUF model import

### Added

- Define the versioned portable TXT contract and shared desktop/JVM parity vectors for Russian–French, German–English, Japanese–English and Arabic–French. Share the Hy‑MT3 language and generation profile without changing desktop snapshots or legacy checkpoints.
- Import the pinned Hy‑MT3 1.8B Q4_K_M GGUF from Android's system document picker. Stream size and SHA‑256 verification into private storage, preserve the previous model on failed imports, and show progress, cancellation and removal controls. No model download or inference is included.

### Fixed

- Keep the private GGUF model state consistent across Android screens; permit verification retries and confirmed removal after storage errors.
- Align the JVM heading patterns with Python's Unicode line-terminator semantics and extend shared parity fixtures to cover every decoded field and invalid provenance.
- Check the exact downloaded APK without overwriting its delivered checksum. Physical SAF and firmware validation remain pending.

### Changed

- Derive Android versionName and versionCode from the shared project version and verify both in Android CI on version changes.

## [0.11.0] - 2026-12-31 - Android mobile foundation

### Added

- Document the Android CPU-first MVP architecture (ADR 003), with a pinned Kotlin/Compose and llama.cpp ARM64 toolchain, offline GGUF import, and persistent translation checkpoints.
- Add the Babel Quill Mobile roadmap (M01–M14) and requirements traceability. Define desktop/mobile data-contract parity, private atomic EPUB publication, and safe export through Android SAF.
- Add a minimal Android debug app with a Compose launch screen for ARM64 devices (API 31+). An independent GitHub Actions workflow runs JVM tests and Android lint and publishes a signed debug APK with its checksum. No Google Play services, translation engine or model is bundled.
### Fixed

- Exclude all nine local Android backup domains from cloud backup and device transfer, and verify the packaged APK's backup policy and strict permission allowlist in CI.
- Follow the Android system light/dark theme for the Compose launch screen and document the on-device installation and accessibility checks. Physical device validation remains pending.

## [0.10.0] - 2026-12-30 - Desktop local setup

### Added

- Prepare local translation directly from the desktop library, before or after importing a book. Announce the Hy-MT3 1.8B Q4_K_M download, the pinned llama.cpp runtime and EPUBCheck, check system prerequisites, and require explicit confirmation.
- Show installation progress in a separate worker, support cancellation and retry, and reuse verified artifacts and partial downloads. Enable translation for the selected book after preparation without importing it again.

### Fixed

- Reject incomplete automatic-profile GGUF files using the expected file size and offer a repair action after an inference-time checksum failure.
- Bound stalled curl transfers and stop downloads on user cancellation or window closure, preserving partial transfers and releasing the installation lock.
- Preserve a usable explicit translation profile when only EPUBCheck is missing, and disclose any proposed switch to the automatic profile before installation.

### Changed

- Extend the desktop acceptance tests and requirements traceability to cover installation, cancellation, checksum failure, and preservation of custom profiles.

## [0.9.1] - 2026-12-25 - Merge branch 'chore/hermes-workflow' into main

### Added

- Add a GitHub issue form and a project skill for Hermes. Use the `agent:ready` label to select approved issues and resume work on the same branch and pull request across scheduled runs.
- Add a launcher for scheduled runs on a VPS. It updates the reference checkout by fast-forward, skips an empty queue, prevents overlapping runs, and limits each run to 30 minutes. The setup guide covers scheduling and verifying the first two runs.

## [0.9.0] - 2026-12-25 - Merge branch 'feat/graphical-interface' into main

### Added

- Add a desktop library with `babel-quill-gui`. Import an EPUB, PDF, or TXT file, choose the source and target languages, and follow the progress and selected model of an offline translation. Pause a translation, resume it after reopening the library, or delete an unfinished translation to start over with the same source file.
- Support CPU translation on Windows x64 and macOS ARM64 with the pinned llama.cpp runtime and Java-based EPUBCheck.
- Build standalone validation bundles for Ubuntu 24.04, Fedora 45, Windows x64, and macOS ARM64. All four passed CPU translation and EPUBCheck. Windows also passed the associated-reader check, which remains pending on macOS.

### Changed

- Use portable workspace locks and retry brief Windows file-sharing conflicts when saving translation progress.
- Run desktop acceptance tests on all four targets, including pause and resume, packaged worker startup, and shutdown of the local translation server.

## [0.8.0] - 2026-12-24 - Merge branch 'feat/multilingual-local-translation' into main

### Added

- Translate books offline with Hy‑MT3 through `translate-local` or `run --local-config`. Choose between the 102 languages and script variants shared by the 7B and 1.8B model catalogs, use a supplied glossary, and resume with checkpoints keyed to the full language pair.
- Add a reproducible 7B and 1.8B comparison on 15 fictional passages across Russian–French, Japanese–English, and Spanish–Traditional Chinese. Record model placement, performance, and EPUBCheck results.

### Changed

- Use generic extraction and normalization for native PDFs and TXT files in languages without a dedicated text profile. Let EPUB readers infer text direction for each source and translation passage.
- Expose the book workflow as a Python API and share the llama.cpp client between translation and review. Preserve existing translation checkpoints.

## [0.7.0] - 2026-12-24 - Merge branch 'feat/epub-import' into main

### Added

- Import reflowable, DRM-free EPUB 3 books through `extract` and `run`, following the source reading order.
- Preserve the nested table of contents, headings, emphasis, internal links, footnotes, and embedded PNG and JPEG illustrations in the bilingual EPUB.
- Report broken resource references and unsupported content before saving a new extraction.

## [0.6.0] - 2026-12-24 - Merge branch 'feat/language-profiles' into main

### Added

- Set the source and target languages in book metadata with BCP 47 tags. Pass the metadata to `extract --metadata` or `run` to bind the language pair to the workspace from import onward.
- Add German and Japanese source profiles for OCR and normalization. Select the corresponding Tesseract model and report missing OCR resources.
- Export German–English and Japanese–English EPUBs from supplied translations, including aligned reading segments and language tags in the package, chapters, and table of contents.

### Changed

- Use version 2 snapshots and tasks for new language pairs. Preserve Russian–French v0.5.0 workspaces, including paragraph IDs, approved translations, and compatible checkpoints.

## [0.5.0] - 2026-12-09 - Merge branch 'ec/babel-quill' into main

### Changed

- Rename the distribution and command to `babel-quill` and the Python package to `babel_quill`. Run the new command with `pdm run babel-quill`.
- Use `.babel-quill-work/` as the default local workspace. Rerun the installer to reuse an existing `.ruslit-work/` through a compatibility link and refresh local launchers. Existing books, model weights, and checkpoints can also be moved together to the new directory before rerunning the installer.
- Use `BABEL_QUILL_WORKSPACE` and `BABEL_QUILL_OPENAI_MODEL` in new configurations. Accept the previous names as aliases.

## [0.4.0] - 2026-12-08 - Merge branch 'feat/local-translation-review' into main

### Added

- Write `local-alerts.json` after local translation with passages flagged for number, terminology, and structural discrepancies.
- Add `review-local` and `run --local-review` for targeted, resumable review. Correct unambiguous percentage discrepancies with deterministic rules, support optional model-based editing and verification, and record decisions in `local-review.json`. Preserve approved translations.
- Support inflected glossary forms and optional glossary suggestions based on repeated terms in a book.
- Add a one-command installer for Ubuntu 24.04 x86-64 that sets up Python dependencies, Russian OCR, EPUBCheck, llama.cpp, and Hy‑MT3. Choose CPU or CUDA automatically and verify the checksums of downloaded artifacts.
- Add an offline Russian–French EPUB demo with short alternating passages and a version with grammatical case highlighting. The demo uses a supplied translation and runs without model weights.

### Changed

- Document the review trials and their quality limits. The sample review profile enables deterministic checks. Model-based review is opt-in, and context-aware retranslation remains a benchmark experiment.
- Center the README and user guide on the demo and the installer. Add illustrative English translations from five proposed source languages.

## [0.3.0] - 2026-12-08 - Merge branch 'feat/local-translation-model-selection' into main

### Added

- Select a Hy‑MT3 `Q4_K_M` model automatically on Linux through `translate-local` or `run --local-config`. Prefer the 7B model when it fits the available memory budget and fall back to the 1.8B model when resources are limited or the 7B cannot load.
- Start and stop llama.cpp for the automatic profile. Split model layers between CPU and NVIDIA GPU, support CPU-only inference, and preview the selection with `translate-local --dry-run`.
- Record the selected model, backend, and GPU layer count in translation revisions and checkpoints.
- Add configurable benchmark request timeouts and document the comparison on 1,808 reference units, including a blinded bilingual review of 72 paired translations.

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
