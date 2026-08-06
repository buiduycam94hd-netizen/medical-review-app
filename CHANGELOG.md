# Changelog

## [1.1.0] - 2026-08-06

### Added

- Hierarchical chapter synthesis with chapter planning, EvidenceUnit
  extraction, chapter checkpoints, deterministic assembly, and coverage
  reporting.
- Vietnamese Language Integrity Gate with constrained repair and medical
  invariant verification.

### Changed

- Promoted v1.1 processing and prompt versions to stable.
- Promoted PWA shell cache to `medical-review-shell-v1.1.0`.

### Fixed

- Gemini structured-output compatibility failures.
- Aggregate Gemini metrics after persisted JSON round-trip.
- Mixed Vietnamese text with and without diacritics.
- Invalid Unicode and long untranslated English narrative before DOCX
  export.

## 1.1.0-rc.3

- Added a versioned Vietnamese Language Integrity Gate (`vi-1`).
- Enforced Vietnamese Unicode with full diacritics in chapter plans, headings,
  chapter drafts, tables, callouts, and final ReviewSpec output.
- Added sliding-window detection for chapters that switch from accented to
  unaccented Vietnamese mid-document.
- Added constrained field-level language repair with a maximum of two attempts.
- Added medical invariant fingerprints so language repair cannot change numbers,
  units, trial names, acronyms, citations, DOI, PMID, or EvidenceUnit IDs.
- Added invalid Unicode, duplicated-word, joined-word, and long untranslated
  English detection.
- Added strict DOCX export blocking unless language integrity status is PASSED.
- Added `language_integrity_report.json`, `language_repair_audit.json`, PWA
  language metrics, and an offline `language_integrity_cli.py` audit tool.
- Bumped processing, prompt, and PWA cache versions so RC2 AI artifacts are not
  silently reused under the new policy.

## 1.1.0-rc.2

- Fixed Gemini `400 INVALID_ARGUMENT` compatibility failures found during RC1 live acceptance.
- Normalized blank `GEMINI_MODEL` values to `gemini-2.5-flash`.
- Reduced the default and per-operation output-token limits to conservative values.
- Simplified provider JSON Schema while retaining strict local Pydantic validation.
- Added a one-time schema-less JSON fallback when Gemini rejects structured schema.
- Added privacy-safe error context identifying the model, operation, and token limit.
- Added regression tests for schema compatibility and fallback behavior.

## 1.1.0-rc.1

- Replaced first-N chunk truncation with transparent full-coverage chapter synthesis.
- Added chapter planning, per-chunk evidence extraction, independent chapter drafting,
  deterministic assembly, and ReviewBundle persistence.
- Added per-stage cache checkpoints so retries reuse completed work.
- Added Gemini request pacing, bounded retries, output-token configuration, and
  privacy-safe generation metrics.
- Added coverage artifacts and PWA metrics for chunks, evidence, chapters, and AI calls.
- Kept SQLite schema version 3 and compatibility with v1.0 projects and ReviewSpec.

## 1.0.0

- Promoted the accepted 1.0 release candidate to the first stable release.
- Centralized stable version metadata and PWA cache identity.
- Retained SQLite schema version 3 with no new database migration.
- Kept local-first storage, session BYOK, protected LAN mode, hardened uploads,
  privacy-safe logging, Human Review Studio, and verified DOCX rendering.
- Added stable release notes, acceptance checklist, and stable metadata tests.
- Kept OCR, public cloud multi-user deployment, and native Android packaging
  outside the 1.0 scope.


## 1.0.0-rc.1

- Added centralized release versioning.
- Added protected LAN mode with a session access token.
- Added privacy-safe rotating JSON logs.
- Hardened PDF, DOCX, and image upload validation.
- Added release diagnostics and DOCX structural audits.
- Added Windows start, stop, update, and backup scripts.
- Added privacy, security, limitations, retention, installation, Android, and
  user documentation.
- Added release-hardening tests and CI configuration.

## 0.9.0

- Added Human Review Studio, figure cropping, review versions, provenance,
  approvals, enhanced Quality Gate, and DOCX preflight.
