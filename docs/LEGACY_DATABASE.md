# Legacy Singapore database (`0004_profile`)

Status: **preserved and read-only**. Do not modify it.

The original DevHub deployment used a 22-table PostgreSQL schema:
21 application tables plus `alembic_version`, at revision `0004_profile`.

The migration lineage was recovered from the public repository
`sandii087/devhub-ai`, branch `github-login`, under
`devhub/backend/migrations/versions/`:

- `0001_foundation` (executes the frozen `0001_schema.sql`)
- `0002_ai`
- `0003_auth`
- `0004_profile`

It includes organizations, memberships, sessions, RLS policies, AI request
audit tables and scrypt password credentials. It is **not** the schema used by
the current seven-table application in this workspace, whose chain is
`0001_current_app`.

## Guardrails

- `migrations/env.py` refuses a database containing an `organizations` table or
  an unknown `alembic_version` (such as `0004_profile`).
- `scripts/migrate_sqlite_to_postgres.py` refuses the same legacy schema.
- Never set `ALLOW_LEGACY_DATABASE=1` against the Singapore database.

The legacy database remains untouched. Staging and the approved clean-start
production target live in the separate Neon Ohio project with the current
seven-table schema. Local SQLite snapshots audited on this machine use the
current seven-table schema and contain only synthetic test data; they are not
the legacy database. See [READINESS_REPORT.md](READINESS_REPORT.md).
