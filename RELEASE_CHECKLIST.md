# Release Candidate Checklist 1.0

- [ ] All automated tests pass.
- [ ] `python release_check_cli.py --strict` passes.
- [ ] SQLite schema is current.
- [ ] No API key is present in tracked or staged files.
- [ ] Mock pipeline works with 1 and 5 sources.
- [ ] Gemini live BYOK is tested with public non-identifiable literature.
- [ ] Project survives backend restart.
- [ ] Figure crop works with mouse and Android touch.
- [ ] Strict preflight blocks unresolved high-risk content.
- [ ] Exported DOCX opens in Microsoft Word.
- [ ] Exported DOCX opens in LibreOffice.
- [ ] Local PWA installation works.
- [ ] Protected LAN mode requires a token.
- [ ] Logs contain no document, prompt, model response, or secret content.
- [ ] Cleanup and backup are tested.
- [ ] Privacy, security, limitations, and retention documents are reviewed.
