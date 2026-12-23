# SQLite to PostgreSQL data migration

> **Clean-start decision (2026-12-24):** production uses the approved clean
> start on Neon Ohio `neondb`; local SQLite data is **not** imported. The local
> SQLite copies contain only synthetic test rows and remain untouched. This
> importer is retained as a tested contingency/development tool; running it
> against production would require changing the clean-start decision with
> separate explicit approval.

The importer is `scripts/migrate_sqlite_to_postgres.py`. It copies the seven
current DevHub tables (`users`, `workspaces`, `projects`, `tasks`, `agent_runs`,
`evaluations`, `github_repos`), preserves primary keys and foreign keys, and
never writes to the SQLite source.

## Safety properties

- SQLite is opened read-only (`mode=ro` + `PRAGMA query_only`).
- `PRAGMA integrity_check` and `PRAGMA foreign_key_check` must pass.
- The target must already be migrated with `alembic upgrade head`.
- The script refuses the legacy 22-table DevHub database.
- Target writes happen in one transaction; a failure rolls everything back.
- Insert mode uses `ON CONFLICT DO NOTHING`, so re-running never duplicates
  rows. `--mode upsert` updates by primary key without downgrading a password
  hash that was already upgraded to `scrypt-v1`.
- Sequences are reset to `max(id)` after a successful import.
- A JSON archive of every source row is written by default (mode `0600`); it
  contains password hashes and must be handled as a secret.

## Credentials

Run the importer with the owner/migration credential (`--database-url
"$MIGRATION_DATABASE_URL"` or `DATABASE_URL` set to that URL), not the runtime
`devhub_app` role: the importer resets sequences with `setval`, which requires
sequence `UPDATE` privilege intentionally withheld from the app role. See
[POSTGRES_SECURITY.md](POSTGRES_SECURITY.md) and
[CUTOVER_RUNBOOK.md](CUTOVER_RUNBOOK.md).

## Passwords

Existing SQLite hashes are PBKDF2-HMAC-SHA256. They are copied verbatim and
still verify after the move. On the next successful login the backend re-hashes
the password with scrypt (`scrypt-v1$...`). No password reset is required.
`PBKDF2_SALT` must remain at its old value until every user has logged in once.
A configured `PBKDF2_SALT` is honored for legacy bare PBKDF2 hashes (default
`devhub-salt`); see the compatibility test in `tests/unit/test_auth.py`.

## Procedure (contingency/development only; not part of clean-start cutover)

```bash
# 0. Stop writers or accept that a snapshot is a point-in-time copy.
#    Prefer a consistent snapshot:
sqlite3 "file:$PWD/devhub.db?mode=ro" ".backup '$PWD/devhub-snapshot.db'"
sqlite3 devhub-snapshot.db "PRAGMA integrity_check;"
shasum -a 256 devhub-snapshot.db

# 1. Point at the NEW database only (never the legacy Singapore one), using
#    the owner/migration credential (not the runtime devhub_app role).
#    A plain postgresql:// URL works with psql and is normalized by Alembic.
export MIGRATION_DATABASE_URL='postgresql://...'
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 \
  -f scripts/postgres_least_privilege.sql

# 2. Dry run: performs the import and verification inside a transaction,
#    then rolls back. No archive is written in dry-run mode.
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path ./devhub-snapshot.db \
  --database-url "$MIGRATION_DATABASE_URL" \
  --dry-run --report /tmp/devhub-dry-run.json

# 3. Real import (writes the JSON archive by default).
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path ./devhub-snapshot.db \
  --database-url "$MIGRATION_DATABASE_URL" \
  --archive-dir ./backups --report ./backups/import-report.json

# 4. Re-run to prove idempotency (insert mode skips existing rows).
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path ./devhub-snapshot.db \
  --database-url "$MIGRATION_DATABASE_URL" --no-archive
```

## Verification

The report contains per-table source/inserted/updated/skipped counts and a
`verified` flag. Verification checks that every source ID exists in the target,
compares every column (timestamps normalized to UTC, booleans normalized) and
accepts a `scrypt-v1` password hash in place of the legacy value. Extra target
rows are reported but do not fail the run.

Exit codes: `0` success, `1` verification/import failure, `2` missing target URL.

## Rollback

The importer never deletes or truncates target data, and the SQLite source is
untouched. To abandon an import, restore the pre-import PostgreSQL backup or
drop the freshly created target database. Do not attempt to "undo" by pointing
the application back at SQLite in production.

## Notes and limitations

- Unknown extra SQLite columns are ignored and listed in the report; known
  columns are always copied.
- Natural-key conflicts (for example the same `github_repos.full_name` under a
  different id) are not silently merged: insert mode skips them and verification
  reports the missing id.
- The importer targets the current seven-table schema. It is not compatible
  with the legacy 22-table `0004_profile` schema and refuses it explicitly.
- SQLite has no `owner_id` column for `agent_runs`, `evaluations` or
  `github_repos`. Imported rows therefore get `owner_id IS NULL` and are
  deliberately invisible to the runtime role under the forced RLS policies from
  `0002_security_hardening`. A contingency import would need an approved
  owner-side backfill before those rows are visible to users; the production
  clean start has zero rows and is unaffected.
- Local SQLite files audited in this workspace contain only synthetic test
  rows; do not treat them as the authoritative production source. See
  [READINESS_REPORT.md](READINESS_REPORT.md). The importer has not been run
  against production data, and the approved clean-start strategy does not use
  it.
