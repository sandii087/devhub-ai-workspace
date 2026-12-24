# Clean-start PostgreSQL cutover runbook

This runbook covers the approved **clean-start** cutover from the existing
Render service to the new Neon Ohio PostgreSQL database, including the
security-hardening migration `0002_security_hardening` (ownership columns and
forced RLS). **Do not run production steps without separate explicit approval.**
Preserve the existing Render service, the legacy Singapore database and the
Supabase project untouched until a separately approved decommission. Never run
these commands with `set -x` or paste database URLs into logs/chat.

> **Executed 2026-12-24:** production cutover was completed under explicit
> approval following this runbook (PR #1 merged as `aa7aa407`; production
> backend `dep-dcmcigjl550s7388i3kg` live; 19/19 synthetic production smoke
> steps passed). The Supabase project was audited dependency-free but **not
> deleted**; internal export and deletion still require separate approval.
> See [READINESS_REPORT.md](READINESS_REPORT.md).

## Stop conditions

Stop and escalate if any of these is true:

- Someone asks to import local SQLite data or reverse the approved clean-start
  decision. The local SQLite copies contain only synthetic test rows and must
  not be treated as production data; a policy change requires separate approval.
- The target has an `organizations` table or an unknown `alembic_version`
  (for example `0004_profile`). It is the legacy Singapore database: do not
  touch it and never set `ALLOW_LEGACY_DATABASE=1`.
- A pre-change backup cannot be created, hashed, or restored into a scratch
  database.
- Runtime credentials have DDL, owner, or `BYPASSRLS` privileges, can read
  `alembic_version`, call `setval`, or have table-level `UPDATE` on `users`.
- RLS is not enabled and forced on all seven application tables, or the RLS
  helper functions are missing/executable by `PUBLIC`.
- The target host/database is not the approved Neon Ohio production target
  (`neondb`) or its isolated staging counterpart (`devhub_staging`).

## Variables and handling

```bash
umask 077
# Plain postgresql:// URLs work with psql, pg_dump and pg_restore and are
# normalized automatically by DevHub/Alembic/SQLAlchemy.
export MIGRATION_DATABASE_URL='postgresql://<owner>:<redacted>@<neon-ohio-host>/neondb?sslmode=require&channel_binding=require'
export APP_DATABASE_URL='postgresql://devhub_app:<redacted>@<neon-ohio-host>/neondb?sslmode=require&channel_binding=require'
# Keep backups/ gitignored; dumps and archives may contain user data/hashes.
mkdir -p backups
```

Use the Neon Ohio target (`us-east-2`) validated for this migration. Keep the
two URLs separate: the owner/migration credential is for schema, backups and
role provisioning; `devhub_app` is the production runtime credential (not yet
created) and `devhub_app_staging` is staging-only. Never put the owner
credential in the Render runtime service. If you use `postgresql+psycopg://`
for SQLAlchemy, pass a plain `postgresql://` equivalent to
`psql`/`pg_dump`/`pg_restore`.

## 1. Confirm clean-start and preserve old sources

- The owner confirmed the existing Render service is on the **Free plan with
  no persistent disk** and approved a clean start on the new Neon Ohio
  PostgreSQL database (2026-12-24).
- No SQLite data will be imported: there is no authoritative production SQLite
  dataset to migrate, and the audited local copies are synthetic-only. Do not
  copy, import, or delete those files.
- Leave the existing `devhub-ai-workspace.onrender.com` service, legacy Neon
  Singapore database (`0004_profile`), and Supabase project untouched.
- Record the decision and the current production target check: `neondb` is at
  `0001_current_app`, all seven application tables have zero rows, and no
  `devhub_app` role exists yet.
- Confirm the existing production Render service still has `autoDeploy: yes` on
  `main` and missing `ENVIRONMENT`/`SECRET_KEY`/`CORS_ORIGINS`; do not merge the
  feature branch until autoDeploy/config is controlled (see section 6).

## 2. Back up PostgreSQL before changes

Take a Neon branch/snapshot (via the Neon console with owner access) and a
logical backup before cutover changes:

```bash
pg_dump "$MIGRATION_DATABASE_URL" --no-owner --no-privileges --format=custom \
  --file="backups/pre-cutover-$(date +%F-%H%M%S).dump"
sha256sum backups/pre-cutover-*.dump   # macOS: shasum -a 256
pg_restore --list backups/pre-cutover-*.dump >/dev/null
```

Verify a restore into a throwaway scratch database before relying on it. Store
backups encrypted/access-controlled and never commit them (`backups/` is
gitignored). Record the currently deployed Render revision and configuration
key names (never values).

## 3. Schema and least-privilege production role (approval required)

The clean production target starts at revision `0001_current_app`. With the
owner/migration credential only:

```bash
alembic -x dburl="$MIGRATION_DATABASE_URL" current   # expect 0001_current_app
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head
alembic -x dburl="$MIGRATION_DATABASE_URL" check
alembic -x dburl="$MIGRATION_DATABASE_URL" current   # expect 0002_security_hardening

psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 \
  -v app_role=devhub_app \
  -f scripts/postgres_least_privilege.sql
```

Migration `0002_security_hardening` adds nullable indexed `owner_id` columns to
`agent_runs`, `evaluations` and `github_repos`, creates the RLS helper
functions (with `EXECUTE` revoked from `PUBLIC`), and enables/forces RLS on all
seven application tables. The production clean-start target has zero rows, so
there are no legacy `owner_id IS NULL` rows to reconcile.

Set the production `devhub_app` password interactively (never in the SQL file,
shell history, logs, or git). On Neon, use the console role UI or an
interactive `psql` session and `\password devhub_app`. The script refuses the
legacy schema, refuses a target missing `0002` helper functions or forced RLS,
verifies an existing role has no privileged attributes, and grants only:

- `SELECT`, `INSERT`, `DELETE` plus column-level `UPDATE (password_hash)` on
  `users`;
- `SELECT`, `INSERT`, `UPDATE`, `DELETE` on the other six app tables;
- schema `USAGE`, database `CONNECT`, sequence `USAGE`/`SELECT` (no `UPDATE`,
  so no `setval`), and `EXECUTE` on the two RLS helper functions.

Store the runtime URL only in the approved secret store/Render environment.

Expected role attributes: `LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
NOREPLICATION NOBYPASSRLS`; no `alembic_version` access; no `CREATE` on database
or schema; no table `TRUNCATE`/`REFERENCES`/`TRIGGER`; no table-level `UPDATE`
on `users`; no helper-function access for `PUBLIC`.

## 4. Data import: intentionally skipped

Under the approved clean start, **do not run the SQLite importer against
production** and do not insert the synthetic local copies. The importer and its
rollback procedure remain documented in [MIGRATION.md](MIGRATION.md) only as a
tested contingency/development tool; using it would require changing the
clean-start decision with separate approval. Imported rows would have
`owner_id IS NULL` in `agent_runs`/`evaluations`/`github_repos` and would be
invisible to the runtime role under RLS.

There are no legacy password hashes to migrate. Keep `PBKDF2_SALT` at the
preserved value (`devhub-salt`) in the environment; if a legacy import is ever
separately approved, keep the salt stable until every user has logged in and
upgraded to `scrypt-v1$`.

## 5. Verify before switching traffic

Run read-only checks with the owner/migration credential and with the runtime
URL:

```sql
SELECT version_num FROM alembic_version;  -- expect 0002_security_hardening

SELECT 'users' AS table_name, count(*) FROM users
UNION ALL SELECT 'workspaces', count(*) FROM workspaces
UNION ALL SELECT 'projects', count(*) FROM projects
UNION ALL SELECT 'tasks', count(*) FROM tasks
UNION ALL SELECT 'agent_runs', count(*) FROM agent_runs
UNION ALL SELECT 'evaluations', count(*) FROM evaluations
UNION ALL SELECT 'github_repos', count(*) FROM github_repos;

SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin,
       rolreplication, rolbypassrls
FROM pg_roles WHERE rolname = 'devhub_app';

SELECT relname, relrowsecurity, relforcerowsecurity
FROM pg_class
WHERE relnamespace = 'public'::regnamespace
  AND relname IN ('users','workspaces','projects','tasks','agent_runs','evaluations','github_repos')
ORDER BY relname;

SELECT has_table_privilege('devhub_app', 'public.users', 'SELECT') AS can_read,
       has_table_privilege('devhub_app', 'public.users', 'UPDATE') AS table_update_users,
       has_column_privilege('devhub_app', 'public.users', 'password_hash', 'UPDATE') AS can_update_hash,
       has_column_privilege('devhub_app', 'public.users', 'role', 'UPDATE') AS can_update_role,
       has_table_privilege('devhub_app', 'public.alembic_version', 'SELECT') AS can_read_alembic,
       has_sequence_privilege('devhub_app', pg_get_serial_sequence('public.users', 'id'), 'UPDATE') AS can_setval,
       has_function_privilege('devhub_app', 'public.current_app_user_id()', 'EXECUTE') AS can_use_rls_helper;
```

Also verify:

- All seven row counts are `0` before cutover for the clean start.
- All seven tables show `relrowsecurity = true` and `relforcerowsecurity = true`.
- `table_update_users = false`, `can_update_hash = true`,
  `can_update_role = false`, `can_read_alembic = false`, `can_setval = false`,
  `can_use_rls_helper = true`; `PUBLIC` has no `EXECUTE` on the helper
  functions.
- The runtime URL can read the seven app tables and is denied DDL/`TRUNCATE`/
  `setval`/`alembic_version` with SQLSTATE `42501`; an unauthenticated runtime
  transaction sees zero rows due to RLS.
- `/health` returns 200 and `/health/ready` returns `database: ok` using the
  runtime role URL (do this in staging first; production smoke after approved
  deploy).
- Required production environment names are set (never values):
  `ENVIRONMENT=production`, runtime `DATABASE_URL` (owner credential excluded),
  `DB_SSL_MODE=require` (or `verify-full` with CA bundle), explicit HTTPS
  `CORS_ORIGINS` with no localhost/wildcards, strong `SECRET_KEY` (>= 32 bytes,
  >= 8 distinct characters), preserved `PBKDF2_SALT`. Optional rate-limit
  overrides are documented in `docs/DEPLOYMENT.md`.
- Production Render service settings prepared (with approval): build
  `pip install -e .`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`,
  `PYTHON_VERSION=3.12.8`, health check path `/health/ready`. The hardened app
  fails closed at import/startup if required env is missing (including hosted
  platform detection of Render when `ENVIRONMENT` is unset), so configure env
  before deploying the revision.
- Staging synthetic E2E has passed against the hosted staging service using the
  hardened revision and `0002_security_hardening`; see [STAGING.md](STAGING.md).
- No production SQLite import, password reset, Supabase deletion, or legacy DB
  change is part of this procedure.

## 6. Production cutover (requires separate approval)

1. Obtain explicit approval for production cutover, including Render/Vercel
   environment changes, push/deploy, and any production smoke that creates
   records.
2. **Contain the legacy JWT secret before any merge:** the existing production
   service on `main` uses legacy code with default JWT secret behavior and has
   no `ENVIRONMENT`/`SECRET_KEY`. With approval, pause the old service or set a
   strong `SECRET_KEY`, and disable/control `autoDeploy` so merging PR #1
   cannot deploy unexpectedly.
3. Record the previous Render deployment/revision and take/verify the
   pre-cutover Neon backup/branch from section 2.
4. Confirm `neondb` is at `0001_current_app` with zero rows; run section 3 to
   migrate to `0002_security_hardening` and provision the least-privilege
   `devhub_app` role; store its password securely.
5. Deploy the approved revision to the production Render service. Update the
   build command/health check as listed in section 5 and set only runtime
   environment variables: `ENVIRONMENT=production`, `DATABASE_URL` using
   `devhub_app` with TLS/channel binding, `DB_SSL_MODE=require` (or
   `verify-full` with CA), production HTTPS `CORS_ORIGINS`, a strong
   `SECRET_KEY`, and preserved `PBKDF2_SALT`. Do not put owner/migration
   credentials in Render.
6. Verify `/health`, `/health/ready` (`database: ok`), then perform only the
   smoke checks covered by approval (register/login with an approved synthetic
   user, workspace create/list, code review/evaluation if authorized). Confirm
   anonymous AI/workspace requests return `401`, validation rejects bad input
   with `422`, and logs contain no secrets or SQL details. Do not use real user
   data.
7. Keep the old Render service configuration/revision, legacy Singapore
   database, Supabase project, and local SQLite copies untouched until
   post-cutover validation and a separate approved decommission.

## 7. Rollback

**Before cutover:** no rollback is needed; the existing Render service keeps
running. If a pre-cutover target change fails, restore the pre-change Neon
backup/branch or fix forward only with approval.

**After cutover:** if readiness, authentication, data verification, forced RLS
behavior, or error rate checks fail:

1. Stop/route traffic away from the new production deployment (maintenance or
   freeze). Do not delete any data or resources.
2. Take a final dump of the new PostgreSQL target so any writes made after
   cutover are preserved for reconciliation.
3. Restore the pre-cutover PostgreSQL backup into the target (or switch to the
   pre-change Neon branch), then re-run `scripts/postgres_least_privilege.sql`
   so `devhub_app` grants/RLS helper grants are consistent for that schema.
4. Roll the Render service back to the previous deployment/revision and
   restore its prior environment variable configuration (owner credential
   never included). **Schema/app compatibility:** do not run pre-`0002` app
   code against a database that still has forced RLS, because old code does not
   set the transaction-local RLS identity and will see no rows. Either restore
   the pre-`0002` database/branch first, or (only with explicit approval and
   confirmed disposable/reconciled data) run the owner-side
   `alembic -x dburl="$MIGRATION_DATABASE_URL" downgrade 0001_current_app`
   before rolling the app back. The old Render service has no persistent disk,
   so do not treat its ephemeral SQLite path as a durable rollback store; never
   point production at SQLite long-term.
5. Re-verify `/health`/`/health/ready` and document the decision. Do not run
   `alembic downgrade base` against production unless explicitly approved and
   target data is confirmed disposable.
6. If the application rolls forward without the old database, ensure the
   production service's prior `DATABASE_URL` (old Supabase) is restored only as
   part of an approved rollback decision; legacy resources remain untouched.

The legacy Singapore database and Supabase are never part of this rollback
path and must remain unmodified.

## 8. Post-cutover

- Monitor logs, readiness, authentication, rate-limit `429`s and error rates.
- Keep backups; treat dumps and exports as secrets because they may contain
  user data or hashes.
- Track password hash formats as a sanity check. Under clean start no legacy
  PBKDF2 rows are imported; if any legacy import is later approved, keep
  `PBKDF2_SALT` stable until every user upgrades to `scrypt-v1$` on login and
  never reset passwords as part of the migration.
- Decommission old Render/Supabase/legacy resources only with separate
  approval.
