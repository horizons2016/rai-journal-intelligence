# Security

## In place (v0.1)
- Input validation with Pydantic (length limits on title, abstract and keywords; numeric bounds).
- Per-IP rate limit on the anonymous search endpoint (in-memory; 20 requests per minute by default).
- CORS restricted to the local frontend origin.
- Secrets only via environment variables (`.env` is git-ignored; `.env.example` holds no values).
- The container runs as a non-root user. Postgres is bound to 127.0.0.1 in compose.
- Search input (title, abstract) is sent **only** to OpenAlex as search terms. No manuscript content is sent to any AI provider.
- `.gitignore` blocks `.docx` and `.pdf` files and the upload folders, to prevent accidental manuscript commits.

## Required before any hosted deployment (Phases 4–8)
- Authentication (hashed passwords plus email verification, or OAuth), server-side RBAC
  (researcher, expert, ops, finance, admin), and tenant/researcher isolation enforced in queries.
- Private object storage for manuscripts (encryption at rest, signed URLs, MIME and magic-byte validation, size limits, AV scan).
- Audit log table, a backup and restore runbook, and data retention and deletion controls.
- A shared rate-limit store (Redis/Postgres) and HTTPS only.
- Experts can see only assigned cases. Experts can never see client pricing or margins (the finance permission is separate).

Report vulnerabilities privately to the RAI technical lead. Do not open public issues for them.
