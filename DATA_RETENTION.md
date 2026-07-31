# Data Retention

Each project selects one local retention policy:

- `keep`: retained until the user deletes it.
- `24h`: eligible for cleanup after 24 hours of inactivity.
- `7d`: eligible for cleanup after 7 days of inactivity.
- `after_download`: eligible after a DOCX download and cleanup run.

Cleanup removes project metadata and its project workspace. Shared cache entries
are managed separately. Backups are created only when the user runs the backup
script. Backups exclude `.env`, API keys, cache, and logs but may contain source
documents and generated medical content; protect them accordingly.
