# PostgreSQL security: least-privilege role and RLS evaluation

## Two credentials

Use separate PostgreSQL credentials for administration and runtime:

| Purpose | Credential | Used by |
|---|---|---|
| Schema, backups, imports | Database owner / migration role (the Neon project owner or a dedicated migration role) | `alembic`, `scripts/migrate_sqlite_to_postgres.py`, `pg_dump`/restore, role provisioning. Never put this credential in the long-running web service environment. |
| Application runtime | `devhub_app` | Render web service `DATABASE_URL` only. |

The runtime role is intentionally unable to run migrations, reset sequences with
`setval`, read `alembic_version`, truncate tables, or perform DDL. Run
Alembic and the importer with the owner credential, for example using
`alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head` and
`python scripts/migrate_sqlite_to_postgres.py --database-url "$MIGRATION_DATABASE_URL" ...`.

## Provisioning the runtime role

The idempotent script is [`scripts/postgres_least_privilege.sql`](../scripts/postgres_least_privilege.sql).
It refuses the legacy 22-table schema and any database that has not been
migrated to the seven current application tables.

```bash
# Use a plain postgresql:// owner/migration URL: psql needs libpq scheme and
# Alembic/SQLAlchemy normalize it automatically (never commit this URL).
# 1. Migrate the target with the owner/migration credential first.
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head

# 2. Create/refresh devhub_app and apply its grants.
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 \
  -f scripts/postgres_least_privilege.sql

# 3. Set the role password interactively (never put it in this repo or shell
#    history; use psql's prompt or the Neon console/SQL role UI).
psql "$MIGRATION_DATABASE_URL" -c '\password devhub_app'
```

The script needs permission to create/alter roles. On Neon, run it as the
project owner from an admin session; if the owner cannot create roles, create
the role in the Neon console first and then run the script to apply the grants.
The password is deliberately not stored in the SQL file.

After a future migration adds a table, grant only the required privileges
explicitly; the script does not configure automatic default privileges.

### Privilege matrix

| Object | `devhub_app` privilege | Notes |
|---|---|---|
| Database | `CONNECT` | `CREATE`/`TEMP` grants to the role are revoked; `PUBLIC` defaults are unchanged. |
| Schema `public` | `USAGE` | No `CREATE` for the role or `PUBLIC`; the role cannot create objects. |
| `users`, `workspaces`, `projects`, `tasks`, `agent_runs`, `evaluations`, `github_repos` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | No `TRUNCATE`, `REFERENCES`, `TRIGGER`, or DDL. |
| Sequences in `public` | `USAGE`, `SELECT` | Allows `nextval`/`currval`, not `setval` (which needs `UPDATE`). |
| `alembic_version` | none | Migrations are an owner/migration-role operation. |
| Role attributes | `LOGIN NOINHERIT`, `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` | Validated by `tests/integration/test_least_privilege_role.py` on a throwaway local cluster. |

## Credential handling and rotation

- Keep `.env.neon-validation` uncommitted and ignored (it is listed in
  `.gitignore`); it contains a database URL with a password.
- Never paste a database URL into logs, issues, chat, or documentation. Use
  credential redaction when checking connectivity.
- To rotate the runtime password, set a new password for `devhub_app` in the
  Neon console or with `\password`, update the secret store/Render environment
  variable, restart the service, and verify `/health/ready`. No application
  code change is required.
- Rotate the owner/migration credential separately and keep it out of the
  Render runtime environment.
- Rotate any credential that may have been echoed into session output and
  re-verify connectivity through a redacting check.

## Row-Level Security (RLS) evaluation

**Decision: do not enable RLS on the current schema.** Least privilege and the
application authorization layer remain the controls. RLS is not claimed as
implemented, and all seven tables currently have `relrowsecurity = false` and
`relforcerowsecurity = false`.

Why RLS is not a safe drop-in with the current seven-table model:

| Table | Current ownership/visibility | Gap for RLS |
|---|---|---|
| `users` | Global accounts, role column, password hashes | Authentication must read a user before a user context exists; there is no tenant/membership model. |
| `workspaces` | Nullable `owner_id`, `is_private`; public workspaces are readable by any user | Ownership can be `NULL`; public-read vs owner-write needs explicit policy rules; no membership table. |
| `projects` | Nullable `workspace_id` and `owner_id`, `is_private` | Visibility depends on a workspace join and public flags; nullable ownership complicates predicates. |
| `tasks` | Nullable `project_id`, `owner_id`, `assignee_id` | Multiple access paths (project/workspace owner, public workspace, owner, assignee) must all be encoded consistently. |
| `agent_runs` | Nullable `project_id` only | No direct user/owner column; service/background work has no authenticated user context. |
| `evaluations` | Nullable `run_id` only | No owner, workspace, or project column; rows without a run cannot be attributed; the current `/api/evaluations/` endpoint is unauthenticated. |
| `github_repos` | Nullable `project_id` only; global unique `full_name`/`html_url` | No direct ownership; global uniqueness conflicts with per-tenant isolation. |

Operational gaps:

- The app uses one shared runtime role and a connection pool. RLS policies need
  a per-request identity (for example, transaction-local `SET LOCAL app.user_id`)
  set in the same transaction as the queries. Using session-level `SET` would
  leak identity across pooled connections, and the current `session_scope()`
  has no request identity hook.
- Table owners bypass RLS unless `FORCE ROW LEVEL SECURITY` is enabled; the
  runtime role is a non-owner with `NOBYPASSRLS`, but policies still need a
  trusted context source.
- Some endpoints are public or run agents without a current user, which has no
  meaningful row identity to enforce.

Before enabling RLS in the future, complete a separate design that adds
workspace memberships or tenant columns, makes ownership non-null where
required, authenticates all data-mutating endpoints, sets request identity
transaction-locally, creates `FORCE` policies with bypass-free runtime role,
and adds cross-user integration tests. Until then, keep RLS disabled and rely
on the existing application isolation tests plus this least-privilege role.
