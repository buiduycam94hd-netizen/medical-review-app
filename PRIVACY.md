# Privacy Policy — Medical Review App 1.0

Medical Review App is a local-first tool for public medical literature such as
guidelines, protocols, and journal articles. It is not intended for identifiable
patient records.

## Data location

Projects, uploaded sources, crops, JSON artifacts, and DOCX outputs are stored
inside the local `workspace/` directory. Project metadata and job state are
stored in local SQLite under `data/`.

## External AI

Gemini live mode sends selected source text and structured instructions to the
configured AI provider. Do not use Gemini live with patient names, dates of
birth, medical record numbers, phone numbers, addresses, or other identifiers.
BYOK secrets are held in backend memory for one operation and are not designed
to be persisted.

## Logs

Application logs contain request IDs, route paths, status codes, durations,
stage names, and error types. They must not contain PDF text, prompts, model
responses, API keys, or review content.

## Scope

This project does not claim HIPAA, GDPR healthcare, or hospital information
system compliance. Deployment outside a trusted local environment requires an
independent security and legal review.
