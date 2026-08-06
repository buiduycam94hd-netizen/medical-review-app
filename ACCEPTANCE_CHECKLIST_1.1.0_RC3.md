# Acceptance Checklist — Medical Review App v1.1.0-rc.3

## Automated

- [ ] `python -m pytest -q` passes.
- [ ] `python release_check_cli.py --strict` passes.
- [ ] Health endpoint reports version `1.1.0-rc.3`, policy `vi-1`, strict export.
- [ ] SQLite schema remains version 3.

## Language detector

- [ ] `Tong quan va dinh nghia soc tim` is rejected.
- [ ] `Tổng quan và định nghĩa sốc tim` passes.
- [ ] `VA-ECMO trong sốc tim` passes.
- [ ] A chapter that changes to unaccented Vietnamese halfway through is rejected.
- [ ] `U+FFFE` or `U+FFFF` is rejected.
- [ ] A long untranslated English explanatory sentence is rejected.
- [ ] English trial, device, drug, and acronym names are retained.

## Repair and medical invariants

- [ ] A failing title is repaired without regenerating the full project.
- [ ] A failing chapter is repaired independently.
- [ ] Repair keeps every number, percentage, range, unit, trial name, acronym,
      citation, DOI, PMID, and EvidenceUnit ID.
- [ ] A repair that changes any protected invariant is rejected.
- [ ] A field still failing after two attempts blocks DOCX export.

## Cache and retry

- [ ] RC2 AI artifacts are not silently reused under policy `vi-1`.
- [ ] Retrying RC3 reuses only validated RC3 plan, evidence, and chapter caches.
- [ ] Cached chapter content is checked before export.

## Live acceptance

- [ ] One-source Vietnamese project completes in Gemini live mode.
- [ ] Multi-source Vietnamese project completes in Gemini live mode.
- [ ] `language_integrity_report.json` status is `PASSED`.
- [ ] `failed_fields` is `0`.
- [ ] DOCX titles and all headings use full Vietnamese diacritics.
- [ ] No long unaccented Vietnamese section remains.
- [ ] No long untranslated English explanatory sentence remains.
- [ ] DOCX opens in Microsoft Word.
- [ ] DOCX opens in LibreOffice.

## Regression corpus

- [ ] `Medical Review DOCX (21).docx` is rejected by the audit CLI.
- [ ] The RC3 regeneration of the same topic passes the audit CLI.
- [ ] `Medical Review DOCX (20).docx` detects the untranslated English sentence.
- [ ] Clinical expert verifies that language repair did not alter medical meaning.

## Privacy and release

- [ ] API key remains session-only.
- [ ] Logs contain no API key, prompt, source text, or model response.
- [ ] Language audit contains fingerprints and metadata only.
- [ ] Commit, Pull Request, CI, merge, tag, and GitHub pre-release complete.
