# PostgreSQL security: least-privilege role and row-level security

## Two credentials

Use separate PostgreSQL credentials for administration and runtime:

| Purpose | Credential | Used by |
|---|---|---|
| Schema, backups, imports | Database owner / migration role (the Neon project owner or a dedicated migration role) | `alembic`, `scripts/migrate_sqlite_to_postgres.py`, `pg_dump`/restore, role provisioning. Never put this credential in the long-running web service environment. |
| Application runtime (production) | `devhub_app` | Production Render web service `DATABASE_URL` only (provisioned at the 2026-12-24 cutover). |
| Application runtime (staging) | `devhub_app_staging` | Isolated staging service `DATABASE_URL` only; provisioned in `devhub_staging`. |

The runtime role is intentionally unable to run migrations, reset sequences with
`setval`, read `alembic_version`, truncate tables, or perform DDL. Run
Alembic and the importer with the owner credential, for example using
`alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head` and
`python scripts/migrate_sqlite_to_postgres.py --database-url "$MIGRATION_DATABASE_URL" ...`.

## Required migration

Revision **`0002_security_hardening`** adds nullable indexed `owner_id` foreign
keys to `agent_runs`, `evaluations` and `github_repos`, creates the RLS helper
functions, enables **and forces** row-level security on all seven application
tables, and installs per-table ownership policies. The least-privilege script
refuses to run until the database is at that migration (it verifies the helper
functions exist and every application table has `relrowsecurity` and
`relforcerowsecurity` set).

```bash
# Owner/migration credential only:
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head
alembic -x dburl="$MIGRATION_DATABASE_URL" current   # expect 0002_security_hardening
```

Rows created before `0002_security_hardening` have `owner_id IS NULL` on those
three tables. The runtime role deliberately cannot see them under RLS; the
production clean-start target has zero rows, so this only affects pre-hardening
synthetic staging rows. Any future backfill must be an explicit owner/migration
operation, not a runtime request.

## Provisioning the runtime role

The idempotent script is [`scripts/postgres_least_privilege.sql`](../scripts/postgres_least_privilege.sql).
It refuses the legacy 22-table schema and any database that has not been
migrated to the hardened seven-table schema.

```bash
# Use a plain postgresql:// owner/migration URL: psql needs libpq scheme and
# Alembic/SQLAlchemy normalize it automatically (never commit this URL).
# 1. Migrate the target with the owner/migration credential first.
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head

# 2. Create/refresh the runtime role and apply its grants.
#    Use -v app_role=devhub_app_staging for the isolated staging database.
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 \
  -v app_role=devhub_app \
  -f scripts/postgres_least_privilege.sql

# 3. Set the role password interactively (never put it in this repo or shell
#    history; use an interactive psql session and \password, or the Neon
#    console/SQL role UI).
psql "$MIGRATION_DATABASE_URL"
# then at the interactive psql prompt:
#   \password devhub_app
```

The script needs permission to create roles. On Neon, run it as the project
owner from an admin session; if the owner cannot create roles, create the role
in the Neon console first and then run the script to apply the grants. The
Neon owner is a non-superuser with `CREATEROLE`; PostgreSQL does not let it
alter `SUPERUSER`/`BYPASSRLS` clauses, so the script creates least-privilege
roles once and verifies existing role attributes, refusing privileged or
unexpected roles rather than rewriting them implicitly. The password is
deliberately not stored in the SQL file.

After a future migration adds a table, grant only the required privileges and
write RLS policies explicitly; the script does not configure automatic default
privileges.

### Privilege matrix

| Object | `devhub_app` privilege | Notes |
|---|---|---|
| Database | `CONNECT` | `CREATE`/`TEMP` grants to the role are revoked; `PUBLIC` defaults are unchanged. |
| Schema `public` | `USAGE` | No `CREATE` for the role or `PUBLIC`; the role cannot create objects. |
| `users` | `SELECT`, `INSERT`, `DELETE`, `UPDATE (password_hash)` | Column-level UPDATE only, so the role cannot promote accounts, change `role`/`disabled`/`is_active`, or rewrite ownership fields. |
| `workspaces`, `projects`, `tasks`, `agent_runs`, `evaluations`, `github_repos` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | No `TRUNCATE`, `REFERENCES`, `TRIGGER`, or DDL. |
| RLS helper functions `current_app_user_id()`, `current_app_username()` | `EXECUTE` | `EXECUTE` is revoked from `PUBLIC`; owned by the migration role, `SET search_path = pg_catalog`. |
| Sequences in `public` | `USAGE`, `SELECT` | Allows `nextval`/`currval`, not `setval` (which needs `UPDATE`). |
| `alembic_version` | none | Migrations are an owner/migration-role operation. |
| Role attributes | `LOGIN NOINHERIT`, `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` | Validated locally by `tests/integration/test_least_privilege_role.py` and verified on Neon staging as `devhub_app_staging`. |

Verified on the isolated Neon staging database `devhub_staging`: the runtime
connection reads the seven app tables, while `SELECT alembic_version`,
`CREATE TABLE`, `ALTER TABLE`, `TRUNCATE`, `setval`, and `CREATE ROLE` all fail
with SQLSTATE `42501`. The production target `neondb` remains empty and has no
`devhub_app_staging` table privileges.

## Row-level security (RLS)

RLS is **enabled and forced** on all seven application tables by migration
`0002_security_hardening`. Application-level ownership checks remain in place
as defense in depth; RLS enforces the database-side backstop.

### Request identity

`session_scope()` sets two transaction-local settings on every PostgreSQL
session before any query:

```sql
SELECT set_config('app.current_user_id', '<id-or-empty>', true),
       set_config('app.auth_username', '<username-or-empty>', true);
```

`true` means transaction-local, so pooled connections never retain another
request's identity after commit or rollback. Registration and login set
`auth_username` through the `auth_username=` argument; authenticated data
access sets `user_id=`. With no identity set, policies deny by default (reads
return no rows and writes fail).

### Policies

| Table | Policy behavior |
|---|---|
| `users` | SELECT visible only for `id = current_app_user_id()` or the login/registration `username = current_app_username()`. INSERT allowed only for the matching `auth_username`, `role = 'viewer'`, active and not disabled. UPDATE restricted to self/login identity; the runtime role's column grant additionally limits writes to `password_hash`. DELETE only self. |
| `workspaces` | Owner has full access; public workspaces (`is_private = false`) are readable only when an authenticated identity is set in the transaction. |
| `projects` | Visible to project owner, workspace owner, or when both the project and its workspace (if any) are public and an authenticated identity is present. Writes require project or workspace ownership. |
| `tasks` | Visibility follows the parent project; projectless tasks require owner/assignee identity. Writes require task owner or project/workspace ownership, and inserts require the target project be writable. |
| `agent_runs` | Owned rows visible/readable by owner, plus rows readable through a visible project. Inserts require a matching owner and writable project (if any). |
| `evaluations` | Strict per-user ownership: SELECT/INSERT/UPDATE/DELETE require `current_app_user_id()` and `owner_id = current_app_user_id()`. Legacy rows with `owner_id IS NULL` are invisible to the runtime role. |
| `github_repos` | Owned rows visible by owner, plus rows readable through a visible project; inserts require matching owner and writable project (if any). |

### Limitations and operational notes

- `FORCE ROW LEVEL SECURITY` applies to table owners, but the Neon owner role
  has `BYPASSRLS` so migrations, backups and (if ever approved) imports can
  administer all rows. The runtime role has `NOBYPASSRLS` and is not the table
  owner, so RLS applies to every runtime query.
- Ownership is per-user; there is no workspace membership or organization
  tenant model. Shared access is limited to public workspaces/projects.
- The runtime role can read `users` rows through the self/login policies (and
  `password_hash` is needed for login verification). Password hashes are
  scrypt; legacy PBKDF2 hashes upgrade on successful login.
- RLS does not replace application authorization, strict request validation,
  JWT secret validation, or rate limiting. Rate limiting is in-process (sized
  for the single free-tier instance); move to a shared store before scaling
  horizontally.
- Never expose SQL errors to clients: database exceptions are logged by class
  name and returned as a generic `500 {"detail": "Internal server error"}`.

Regression coverage lives in `tests/integration/test_rls.py`,
`tests/integration/test_least_privilege_role.py` and
`tests/integration/test_api.py`.

## Credential handling and rotation

- Keep `.env.neon-validation` (owner credential) and `.env.staging` (staging
  runtime credential plus generated `SECRET_KEY`) uncommitted and ignored; both
  are listed in `.gitignore`. `.env.staging` is mode `0600` locally.
- Never paste a database URL, password, bearer token or secret into logs,
  issues, chat, or documentation. Use credential redaction when checking
  connectivity. Never run the staging E2E verifier against production without
  explicit separate approval; it refuses the production host by default.
- To rotate the runtime password, set a new password for `devhub_app` (or
  `devhub_app_staging`) in the Neon console or with an interactive `\password`,
  update the secret store/Render environment variable, restart the service,
  and verify `/health/ready`. No application code change is required. Never
  reuse the owner credential as a runtime credential.
- Rotate the owner/migration credential separately and keep it out of the
  Render runtime environment.
- Rotate any credential that may have been echoed into session output and
  re-verify connectivity through a redacting check.

## Production secret containment (resolved at cutover)

Resolved during the approved 2026-12-24 cutover: production Render
`autoDeploy` was disabled and the legacy service (which predated fail-closed
settings and used the default JWT secret) was suspended; a strong generated
`SECRET_KEY` and the secure production environment were injected **before**
the hardened revision was deployed, so the vulnerable revision never served
again and was not restored. Production now runs only fail-closed code with a
strong non-default `SECRET_KEY`. See [READINESS_REPORT.md](READINESS_REPORT.md).
