# Security Policy

## Supported release

Security fixes target the latest stable 1.x release. Pre-release branches are
supported only while actively tested.

## Safe deployment

The default command binds to `127.0.0.1`. Protected LAN mode requires a
short-lived access token and must not be exposed directly to the public
Internet. Do not configure router port forwarding for this application.

## Secrets

Never commit `.env`, API keys, project workspaces, databases, medical source
files, or generated documents. Use BYOK session entry where possible.

## Reporting

When reporting a security issue, provide the affected version, operating
system, reproduction steps, and non-sensitive logs. Never attach real patient
information or a real API key.
