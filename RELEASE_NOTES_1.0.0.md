# Medical Review App 1.0.0

Medical Review App 1.0.0 is the first stable local-first PWA release for
structured review of public medical literature and reproducible DOCX output.

## Included workflow

```text
Persistent project
→ multi-source intake
→ structured synthesis
→ Human Review Studio
→ figure selection and normalized crop
→ claim-source provenance
→ Clinical Quality Gate
→ strict DOCX preflight
→ verified DOCX
```

## Stable scope

- Windows laptop as the local backend host.
- Desktop and Android browser/PWA access.
- Loopback mode by default.
- Protected LAN mode with a temporary in-memory token.
- Up to five PDF, DOCX, PNG, or JPEG sources per project.
- Persistent projects and local SQLite metadata.
- Session BYOK for Gemini live mode.
- Fixed ReviewSpec schema and fixed DOCX renderer.
- Manual human approval for figures and high-risk content.
- Privacy-safe logs, hardened uploads, cleanup, and backup scripts.

## Safety boundary

This application:

- is not a medical device;
- does not make treatment decisions;
- does not prove clinical correctness;
- does not support identifiable patient records;
- must not be exposed directly to the public Internet;
- requires specialist review before clinical or educational distribution.

## Upgrade from 1.0.0-rc.1

No database migration is introduced by the stable promotion. SQLite schema
version remains `3`. The PWA cache name changes to `medical-review-shell-v1.0.0`
so installed clients receive the stable app shell.

The processing version changes from `v1.0-rc1` to `v1.0`. Existing source and
summary caches may be recomputed once to establish canonical stable cache keys.

## Deferred beyond 1.0

- OCR for scanned PDFs.
- Public cloud multi-user deployment.
- Native Android/APK packaging.
- Fully automatic figure selection.
