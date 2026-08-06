# Stable Release Checklist — v1.1.0

## Version and branch

- [ ] Branch is `release/v1.1.0`.
- [ ] `APP_VERSION` is `1.1.0`.
- [ ] `RELEASE_CHANNEL` is `stable`.
- [ ] `PROCESSING_VERSION` is `v1.1`.
- [ ] `PROMPT_VERSION` is `v1.1`.
- [ ] `LANGUAGE_POLICY_VERSION` is `vi-1`.
- [ ] PWA cache is `medical-review-shell-v1.1.0`.

## Automated validation

- [ ] Complete pytest suite passes.
- [ ] `release_check_cli.py --strict` passes.
- [ ] `git diff --check` passes.
- [ ] SQLite schema remains 3.
- [ ] Existing v1.0 project opens successfully.

## Functional acceptance

- [ ] Mock single-source synthesis passes.
- [ ] Mock multi-source synthesis passes.
- [ ] Cache/retry acceptance passes.
- [ ] One Gemini live smoke test passes.
- [ ] Coverage report has no unexpected omitted chunks.
- [ ] Language integrity report is PASSED.
- [ ] Language integrity failed fields equal 0.
- [ ] DOCX headings use Vietnamese with diacritics.
- [ ] DOCX opens in Microsoft Word.
- [ ] DOCX opens in LibreOffice.

## Security and privacy

- [ ] No `.env`, source document, database, workspace artifact, log,
      generated DOCX, or backup is staged.
- [ ] No Gemini or OpenAI API key is present in tracked changes.
- [ ] Logs and audit artifacts contain no prompt, source text, API key,
      or model response.
- [ ] Protected LAN mode rejects missing access tokens.

## Release

- [ ] Pull Request checks pass.
- [ ] Pull Request is merged into `main`.
- [ ] Regression passes again on `main`.
- [ ] Tag `v1.1.0` points to the verified `main` commit.
- [ ] GitHub Release is published.
- [ ] GitHub Release is not a draft or pre-release.
- [ ] GitHub Release is marked latest.
