# Backup, migration, verification and rollback runbook

This runbook prepares the SQLite-to-PostgreSQL cutover. **Do not run
production steps without separate explicit approval.** Production, the old
Render service, the legacy Singapore database and Supabase must remain
untouched until approved. Never run these commands with `set -x` or paste
database URLs into terminals shared in logs/chat.

## Stop conditions

Stop and escalate if any of these is true:

- The authoritative production data source has not been agreed. The local
  SQLite copies found on this machine contain only synthetic test rows; see
  [READINESS_REPORT.md](READINESS_REPORT.md).
- The target has an `organizations` table or an unknown `alembic_version`
  (for example `0004_profile`). It is the legacy database: do not touch it and
  never set `ALLOW_LEGACY_DATABASE=1`.
- A backup cannot be created, hashed, or restored into a scratch database.
- The importer dry-run does not report `verified: true`, or row counts/hashes
  do not match expectations.
- Runtime credentials have DDL or owner privileges.

## Variables and handling

```bash
umask 077
# Plain postgresql:// URLs work with psql, pg_dump and pg_restore and are
# normalized automatically by DevHub/Alembic/SQLAlchemy.
export MIGRATION_DATABASE_URL='postgresql://<owner>:<redacted>@<target-host>/<db>?...'
export APP_DATABASE_URL='postgresql://devhub_app:<redacted>@<target-host>/<db>?...'
# Keep backups/ gitignored; dumps and JSON archives contain password hashes.
mkdir -p backups
```

Use the Neon Ohio target (`us-east-2`) validated for this migration. The two
URLs must be kept separately: owner/migration credentials for schema,
backups, and imports; `devhub_app` credentials only for the running app.
`DB_SSL_MODE=require` (and `channel_binding=require` on Neon) is expected.
If you use `postgresql+psycopg://` for SQLAlchemy, pass a plain `postgresql://`
equivalent to `psql`/`pg_dump`/`pg_restore`.

## 1. Establish and snapshot the source

If the source is SQLite, take a consistent read-only snapshot and record its
identity:

```bash
sqlite3 "file:$PWD/devhub.db?mode=ro" ".backup '$PWD/backups/source-snapshot.db'"
sqlite3 backups/source-snapshot.db "PRAGMA integrity_check; PRAGMA foreign_key_check;"
sha256sum backups/source-snapshot.db   # macOS: shasum -a 256
```

Confirm whether the source is authoritative and contains real data before
importing. If the authoritative source is the old Render service, follow the
Render recovery checks in [READINESS_REPORT.md](READINESS_REPORT.md) first;
do not import a synthetic local snapshot as production data. If the decision
is an approved clean start for a new production database, skip the import and
record that decision.

## 2. Back up PostgreSQL before changes

Create a Neon branch/snapshot (via console, owner credentials only) and a
logical backup:

```bash
pg_dump "$MIGRATION_DATABASE_URL" --no-owner --no-privileges --format=custom \
  --file="backups/pre-cutover-$(date +%F-%H%M%S).dump"
sha256sum backups/pre-cutover-*.dump
pg_restore --list backups/pre-cutover-*.dump >/dev/null
```

Verify a restore into a throwaway scratch database before relying on it. Backups
and archives include password hashes: store them encrypted/access-controlled
and do not commit them (`backups/` is gitignored). Record the currently
deployed revision and service configuration names/keys (never values).

## 3. Apply the target schema and least-privilege role

With the owner/migration credential only:

```bash
alembic -x dburl="$MIGRATION_DATABASE_URL" current
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head
alembic -x dburl="$MIGRATION_DATABASE_URL" check
```

Expected: seven application tables plus `alembic_version`, revision
`0001_current_app`, and no drift. Then provision the runtime role and set its
password interactively (see [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md)):

```bash
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 \
  -f scripts/postgres_least_privilege.sql
psql "$MIGRATION_DATABASE_URL" -c '\password devhub_app'
```

On Neon, the role setup may need the project owner or Neon console; never
store the role password in this repository.

## 4. Import SQLite data

The importer opens SQLite read-only, verifies integrity/foreign keys in a
single transaction, refuses the legacy schema, and writes a `0600` JSON archive.
Run it with the owner/migration URL because it resets sequences with `setval`
(the runtime role intentionally cannot):

```bash
# Dry run: import + verify, then roll back. No archive is written.
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path backups/source-snapshot.db \
  --database-url "$MIGRATION_DATABASE_URL" \
  --dry-run --report backups/dry-run-report.json

# Real import: writes the archive and report.
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path backups/source-snapshot.db \
  --database-url "$MIGRATION_DATABASE_URL" \
  --archive-dir backups --report backups/import-report.json

# Idempotency check: insert mode skips existing rows.
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path backups/source-snapshot.db \
  --database-url "$MIGRATION_DATABASE_URL" \
  --no-archive --report backups/idempotency-report.json
```

Inspect `backups/import-report.json`: `verified` must be `true`, source and
inserted counts must match, and `sequences_reset` must list all seven tables.
If the target is intentionally new and empty, skip this step and document it.

## 5. Verify before switching traffic

Run read-only checks with the owner/migration credential and with the runtime
URL:

```sql
SELECT version_num FROM alembic_version;  -- expect 0001_current_app

SELECT 'users' AS table_name, count(*) FROM users
UNION ALL SELECT 'workspaces', count(*) FROM workspaces
UNION ALL SELECT 'projects', count(*) FROM projects
UNION ALL SELECT 'tasks', count(*) FROM tasks
UNION ALL SELECT 'agent_runs', count(*) FROM agent_runs
UNION ALL SELECT 'evaluations', count(*) FROM evaluations
UNION ALL SELECT 'github_repos', count(*) FROM github_repos;

-- Legacy hashes preserved until each user logs in once:
SELECT count(*) FILTER (WHERE password_hash LIKE 'scrypt-v1$%') AS scrypt_hashes,
       count(*) FILTER (WHERE password_hash IS NOT NULL
                        AND password_hash NOT LIKE 'scrypt-v1$%') AS legacy_hashes
FROM users;

SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls
FROM pg_roles WHERE rolname = 'devhub_app';
```

Also verify:

- `pg_sequences`/`max(id)` show sequences continue after imported IDs; the
  importer report's `sequences_reset` confirms this.
- `/health` returns 200 and `/health/ready` returns `database: ok` with the
  runtime app-role URL.
- Staging smoke tests with synthetic data: register/login, workspace create,
  code review, evaluation, and CORS preflight from the staging frontend. Do not
  use real user data or reset any password.
- Keep `PBKDF2_SALT` at the old value until every legacy hash has upgraded to
  `scrypt-v1$`; do not change it during cutover.

## 6. Production cutover (requires separate approval)

1. Announce a short write freeze; stop accepting new writes at the old
   service or otherwise ensure a final consistent source snapshot.
2. Take a final source snapshot and final pre-cutover PostgreSQL backup.
3. Apply schema/role/import steps above and complete verification.
4. Deploy the approved revision and set the runtime environment variables to
   `ENVIRONMENT=production`, the `devhub_app` `DATABASE_URL`,
   `DB_SSL_MODE=verify-full` (or `require` with documented rationale),
   `CORS_ORIGINS`, a strong `SECRET_KEY`, and the preserved `PBKDF2_SALT`.
   Do not put owner/migration credentials in the Render runtime service.
5. Verify `/health`, `/health/ready`, login with an approved test flow, workspace
   and evaluation flows, and monitor logs/errors. Only then lift the freeze.
6. Keep the old SQLite source and previous Render deployment untouched until
   post-cutover validation and a later approved decommission.

## 7. Rollback

**Before cutover:** no rollback is needed; the old service keeps running. If
an import fails, the importer transaction rolls back; restore the pre-import
backup if any target state changed.

**After cutover:** if readiness, authentication, data verification, or error
rate checks fail:

1. Stop/route traffic away from the new deployment (maintenance/freeze). Do not
   delete any data.
2. Take a final dump of the new PostgreSQL target so any writes made after
   cutover are preserved for reconciliation.
3. Restore the pre-cutover PostgreSQL backup into the target (or switch to the
   pre-change Neon branch), then re-run the least-privilege role script on the
   restored database.
4. Roll the Render service back to the previous deployment/revision. Remember
   the old revision stored data in local SQLite; preserve/reconcile any rows
   created only in PostgreSQL after cutover rather than silently discarding
   them. Never point production back at SQLite as a long-term solution.
5. Re-verify health/readiness and document the decision. Do not run
   `alembic downgrade base` against production unless explicitly approved and
   the target data is confirmed disposable.

The legacy Singapore database and Supabase are never part of this rollback
path and must remain unmodified.

## 8. Post-cutover

- Monitor logs, readiness, authentication and error rates.
- Keep backups; treat archives/dumps as secrets because they contain hashes.
- Track legacy hash count. Only after it reaches zero (all users have logged in
  and been upgraded) consider a separate, approved PBKDF2 salt retirement; do
  not reset passwords.
- Decommission old Render/Supabase/legacy resources only with separate
  approval.
