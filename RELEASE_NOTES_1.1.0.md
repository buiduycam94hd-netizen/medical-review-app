# Medical Review App v1.1.0

## Stable release

Medical Review App v1.1.0 promotes the validated v1.1 release-candidate
series to stable.

## Highlights

### Hierarchical chapter synthesis

- Plans the document before drafting.
- Processes all indexed chunks within the explicit safety limit.
- Extracts traceable EvidenceUnit records.
- Drafts and checkpoints chapters independently.
- Assembles the final ReviewSpec deterministically in application code.
- Produces coverage and generation artifacts for audit.

### Gemini compatibility and reliability

- Uses bounded output-token settings.
- Supports structured-output compatibility fallback.
- Adds pacing, retry, checkpoint, and cache behavior.
- Preserves aggregate call and token metrics after JSON round-trip.
- Keeps API keys session-only and excludes prompts/source text/model
  responses from privacy-safe logs.

### Vietnamese Language Integrity Gate

- Detects Vietnamese text without diacritics.
- Detects mixed accented/unaccented chapter windows.
- Detects invalid Unicode and long untranslated English narrative.
- Repairs only affected fields or chapters.
- Rejects repairs that change numbers, units, trial names, citations,
  EvidenceUnit identifiers, DOI, PMID, or medical entities.
- Blocks DOCX export until language integrity status is PASSED.

## Compatibility

- SQLite schema remains version 3.
- Existing v1.0 projects remain supported.
- Language policy remains `vi-1`.
- RC artifacts and tags remain part of the release history.

## Validation

- Complete automated test suite passes.
- Strict release diagnostics pass.
- Mock and Gemini live acceptance pass.
- Vietnamese language report passes with zero failed fields.
- DOCX opens in Microsoft Word and LibreOffice.
- Local mode and protected LAN mode pass.
- Secret and privacy scans pass.

## Known limitations

See `LIMITATIONS.md`.
