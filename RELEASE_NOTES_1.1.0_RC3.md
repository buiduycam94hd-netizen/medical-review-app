# Medical Review App v1.1.0-rc.3

## Vietnamese Language Integrity Gate

RC3 fixes the mixed Vietnamese output found during RC2 acceptance, where titles
or entire chapters could be generated without diacritics while other sections
remained correct.

### Added

- Central Vietnamese output policy `vi-1` appended to every hierarchical AI call.
- Deterministic validation after ChapterPlan, after every ChapterDraft, and before
  DOCX export.
- Sliding-window detection for mid-chapter loss of Vietnamese diacritics.
- Detection of invalid Unicode, duplicated words, joined words, and long
  untranslated English passages.
- Field-level repair with at most two AI attempts.
- Medical invariant verification for numbers, units, trial names, acronyms,
  citations, DOI, PMID, and EvidenceUnit IDs.
- Strict DOCX export gate.
- `language_integrity_report.json` and `language_repair_audit.json` artifacts.
- Offline DOCX/ReviewSpec audit command: `language_integrity_cli.py`.
- PWA health flags and job metrics for language integrity.

### Cache compatibility

`PROCESSING_VERSION`, `PROMPT_VERSION`, language policy version, and PWA cache
identity have changed. RC2 chapter-plan and chapter-draft cache keys are not
silently reused. Source files, project records, ReviewSpec schema compatibility,
and SQLite schema version 3 are retained.

### Safety

Language repair is rejected whenever a protected clinical invariant changes.
The app does not use dictionary-based automatic accent insertion in production.
A field that remains invalid after two attempts blocks Word export.

### Known scope

RC3 addresses language integrity. It does not add OCR, complete Vancouver
citation management, or automatic proof of clinical correctness.
