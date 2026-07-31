# Stable Release Acceptance — 1.0.0

## Automated gate

- [ ] `python -m pytest -q` passes.
- [ ] `python release_check_cli.py --strict` passes.
- [ ] API reports `version = 1.0.0`.
- [ ] API reports `release_channel = stable`.
- [ ] SQLite schema remains version `3`.
- [ ] PWA service worker cache is `medical-review-shell-v1.0.0`.
- [ ] Windows PowerShell startup script uses the compatible RNG API.

## Regression

- [ ] Existing v0.9/RC projects open after restart.
- [ ] One-source mock pipeline completes.
- [ ] Five-source mock pipeline completes.
- [ ] Gemini live BYOK completes with public non-identifiable literature.
- [ ] Figure crop works with mouse.
- [ ] Figure crop works with Android touch.
- [ ] Claim verification and section approval persist.
- [ ] Strict preflight blocks unresolved high-risk content.
- [ ] Verified DOCX passes structural audit.
- [ ] DOCX opens in Microsoft Word.
- [ ] DOCX opens in LibreOffice.

## Privacy and deployment

- [ ] Local mode binds to `127.0.0.1`.
- [ ] LAN mode returns `401` without the session token.
- [ ] LAN mode succeeds with the correct session token.
- [ ] Token is not written to disk or localStorage.
- [ ] Logs contain no source text, prompt, model response, or API key.
- [ ] Password-protected and damaged PDFs are rejected.
- [ ] Cleanup works for all retention policies.
- [ ] Backup excludes `.env`, cache, and logs.
- [ ] `PRIVACY.md`, `SECURITY.md`, `LIMITATIONS.md`, and
      `DATA_RETENTION.md` have been reviewed.

## Git release

- [ ] Working tree is clean after the stable commit.
- [ ] Pull request checks pass.
- [ ] Stable commit is merged into `main`.
- [ ] Annotated tag `v1.0.0` points to the merged stable commit.
