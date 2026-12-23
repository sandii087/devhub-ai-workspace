# Migration readiness report

Date: 2026-12-24  
Branch: `feat/devhub-postgresql-migration` (local commits only; not pushed,
merged or deployed). The existing Render service, legacy Neon Singapore
database, Supabase project and external systems were preserved and not
modified.

## Approved strategy: clean start

The existing Render service was confirmed to use the **Free compute plan with
no persistent disk**. A clean-start migration to the new Neon Ohio PostgreSQL
database was approved on 2026-12-24:

- **No local SQLite data will be imported.** The audited local SQLite copies
  contain only synthetic test data and remain untouched.
- Production starts on the clean Neon `neondb` database (`0001_current_app`,
  zero rows) and receives fresh registrations only.
- `PBKDF2_SALT` stays at the preserved default (`devhub-salt`) for
  compatibility; clean-start means there are no legacy hashes to migrate. If
  any legacy import is later separately approved, keep the salt stable until
  every hash has upgraded to scrypt.
- The importer remains available and tested as a contingency/development tool
  but is not part of the clean-start cutover. See
  [MIGRATION.md](MIGRATION.md).

## Rotated Neon credential check

Connectivity was checked through a redacting script that loaded
`.env.neon-validation` without printing the URL or password. Results:

- Neon Ohio endpoint (`us-east-2`) reachable, PostgreSQL 18.7, database
  `neondb`, schema `public`.
- Query parameters include `sslmode=require` and `channel_binding=require`.
- Relations present: the seven current application tables plus
  `alembic_version`; revision `0001_current_app`; all row counts `0`; no
  legacy `organizations` table; no `devhub_app` role created yet.
- `.env.neon-validation` is listed in `.gitignore` and was not committed.

## SQLite audit (read-only)

All three local SQLite files passed `PRAGMA integrity_check` with zero
foreign-key violations. They contain only synthetic test/demo records and are
not production data. No file was modified; hashes were re-verified after all
staging work.

| Path | Size | Last modified | SHA-256 | Rows / users |
|---|---:|---|---|---|
| `/Users/sandeepyadav/devhub-ai-workspace/devhub.db` | 53248 | 2026-12-19 23:11:05 | `45253fb44b7bdb4a4421f5003a900061dbd7bcaa5196462641444a87db7f49bc` | 3 users (`testuser`, `flowuser`, `cruduser`), 1 workspace, 1 project, 1 task, 2 agent_runs, 2 evaluations, 0 repos |
| `/Users/sandeepyadav/devhub.db` | 53248 | 2026-12-19 19:09:54 | `05bfc0c06c521b3d2b42b9783c5ca7d949205a23efdef508b94b05a89c2bffd8` | 3 users (`testuser`, `flowuser`, `cruduser`), 1 workspace, 1 project, 1 task, 1 agent_run, 1 evaluation, 0 repos |
| `/Users/sandeepyadav/devhub/devhub.db` | 53248 | 2026-12-19 19:08:58 | `c118ba43587dc765be127300a1bff09b021d380aba367945140da4aea55ae7e1` | 1 user (`verify_user`), 1 workspace, 1 project, 1 task, 0 agent_runs, 0 evaluations, 0 repos |

The active workspace root (`/Users/sandeepyadav/AI-Agent-Lab/devhub-ai-workspace`)
has no SQLite database file. All password hashes in these copies are
64-character legacy PBKDF2 values (synthetic test passwords). Under the
approved clean-start strategy they are not imported.

## Render user-data recovery assessment (resolved by clean start)

Read-only checks of the live Render service (`devhub-ai-workspace.onrender.com`)
returned healthy `200` responses from `/health` and `/` with API version
`2.0.0`. No other endpoint was probed and nothing was changed.

Repository evidence from that deployment lineage (commit `a2de36d8`):

- The old backend uses local SQLite via `sqlite3.connect(DEVHUB_DB_PATH)` with
  default `./devhub.db`; it does not use `DATABASE_URL` or PostgreSQL.
- The repository has no `render.yaml`, `Dockerfile`, `Procfile`, or persistent
  disk configuration, and `.gitignore` excludes `*.db`/`devhub.db`; no SQLite
  data file is tracked.
- In that revision, `main.py` imports `init_db` but never calls it at startup,
  and `/api/auth/register` stores registrations only in an in-memory
  `users_db` dictionary, not SQLite.

The owner confirmed the Render service uses the Free plan with no persistent
disk. Render's ephemeral filesystem means any local `devhub.db` on that service
was not durable and cannot be recovered after restart/deploy/spin-down. The
approved clean start therefore does not depend on recovering any Render user
data. The existing Render service remains untouched.

## Isolated staging prepared (free-tier)

Staging uses the existing free Neon Ohio project and a separate database, with
a distinct runtime role so it does not touch the production clean-start target:

| Item | Staging value / state |
|---|---|
| Neon database | `devhub_staging` (owner `neondb_owner`), Ohio `us-east-2` |
| Schema | `0001_current_app`; seven app tables + `alembic_version`; no `organizations` |
| Runtime role | `devhub_app_staging`: `LOGIN NOINHERIT`, non-superuser, no createdb/createrole, no replication/bypassrls |
| Runtime grants | `CONNECT`; schema `USAGE` only; DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) on seven app tables; sequence `USAGE`/`SELECT`; no `alembic_version` access |
| Runtime denials verified | `SELECT alembic_version`, `CREATE TABLE`, `ALTER TABLE`, `TRUNCATE`, `setval`, `CREATE ROLE` all fail with SQLSTATE `42501` |
| Local secret file | `.env.staging` mode `0600`, listed in `.gitignore`, not committed; contains only the runtime role URL (not owner credentials), generated `SECRET_KEY`, `PBKDF2_SALT=devhub-salt`, TLS/channel binding, staging CORS origins |
| Environment config check | `ENVIRONMENT=staging`, `is_fail_closed=true`, `is_production=false`, PostgreSQL `devhub_staging`, runtime user `devhub_app_staging`, `sslmode=require`, `channel_binding=require`, non-default 64-char secret |
| Production clean target | `neondb` still at `0001_current_app`, all seven row counts `0`, no `devhub_app` role, and `devhub_app_staging` has no table privileges there |

Provisioning applied the migration and the least-privilege script as the Neon
owner, which is a non-superuser with `CREATEROLE`; the role script was adjusted
to create least-privilege roles and verify existing role attributes rather
than attempting superuser-only `ALTER ROLE ... NOSUPERUSER` clauses. The
updated script was validated locally and against Neon.

Staging cloud services (Render Blueprint and Vercel project) are prepared but
**not created or deployed**; see [STAGING.md](STAGING.md).

### Staging synthetic end-to-end verification

A local staging-mode API server was started with `.env.staging` and checked
with `scripts/verify_staging_e2e.py`. All 12 steps passed against the Neon
staging database:

- root/version, `/health`, `/health/ready` (`database: ok`), CORS preflight for
  `https://devhub-ai-staging.vercel.app`
- anonymous `/api/auth/me`, synthetic registration, login, authenticated `/me`
- workspace create/list with owner enforcement
- code review and evaluation persistence

Resulting staging rows after the final verifier rerun (two synthetic runs):
`2` users, `2` workspaces, `2` evaluations; all other app tables `0`. Each
synthetic password/token was generated in memory and never printed. The E2E
script refuses the production hostname by default. The local staging server was
stopped after verification; `neondb` stayed at zero rows with no `devhub_app`
role and no table privileges for `devhub_app_staging`.

## Hardening completed in this pass

- Added `.env.neon-validation` and `.env.staging` to `.gitignore`.
- Made `staging` fail closed like production (requires PostgreSQL URL,
  non-default secret, remote TLS), with tests.
- Parameterized `scripts/postgres_least_privilege.sql` by `app_role`, made it
  safe for the Neon non-superuser owner by verifying existing role attributes and
  refusing privileged roles, and added tests for custom staging role,
  idempotency, denials, privileged-role refusal, and legacy-schema refusal.
- Provisioned and verified the isolated Neon staging database and runtime role.
- Added `scripts/verify_staging_e2e.py` and validated the full synthetic flow
  against the staging database; the script has a production-host guard and
  never prints tokens or passwords.
- Made the dashboard backend host hint derive from `NEXT_PUBLIC_API_URL`
  (`API_HOST`) so staged builds display the staging host.
- Updated backup, migration, verification, rollback and security documentation
  for the approved clean-start strategy; see [CUTOVER_RUNBOOK.md](CUTOVER_RUNBOOK.md),
  [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md), [STAGING.md](STAGING.md) and
  [DEPLOYMENT.md](DEPLOYMENT.md).
- Preserved legacy PBKDF2 verification and configured `PBKDF2_SALT`; added a
  configured-salt compatibility test.
- Dependency upgrades: `vitest` 5.1.2, `vite` 8.4.5, `jsdom` 31.3.0, plus
  lockfile updates; `npm audit` reports `0` vulnerabilities (production
  `--omit=dev` also `0`).

## Regression results

- Backend: pytest `58 passed` (includes isolated temporary PostgreSQL cluster,
  migrations, importer, API, concurrency, least-privilege roles, staging
  fail-closed, and legacy salt compatibility tests).
- Frontend: Vitest `6 passed`; TypeScript typecheck, ESLint and production
  build passed.
- Dependency audit: `npm audit` `0` vulnerabilities.
- Staging YAML/JSON parse checks passed; SQLite audit hashes unchanged.

## GitHub and secrets status

- Feature branch is local: `feat/devhub-postgresql-migration`; no push, merge,
  PR creation or deployment has occurred.
- Secret scan over tracked/staged/untracked content found no database
  credentials, tokens or private keys; only placeholders/documentation redaction
  examples were present.
- `.env.neon-validation` and `.env.staging` are ignored and untracked.
- PR title/body and reviewer checklist are prepared locally for review before
  any push; see the PR draft file referenced in the final handoff.

## Remaining blockers and required approvals

1. **Push / PR / staging cloud deploy approval:** pushing the branch, opening
   the PR, and creating/deploying free-tier Render (`devhub-ai-staging`) and
   Vercel staging resources were not performed and require separate approval.
   Render free services spin down when idle; no paid plans are configured.
2. **Production cutover approval:** creating the production runtime role
   `devhub_app` (separate from staging), setting its password, changing
   production Render environment variables to the runtime PostgreSQL URL,
   deploying the approved revision, and any production smoke/write checks
   require separate explicit approval. Do not put owner/migration credentials
   in Render.
3. **RLS scope:** RLS is deliberately not enabled on the current schema; if
   multi-tenant database-enforced isolation is required, complete the schema
   and transaction-context design in [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md).
4. **Legacy resources:** do not delete Supabase, the legacy Neon Singapore
   database (`0004_profile`), or old Render resources without separate
   approval. Keep `PBKDF2_SALT` stable if any legacy hashes are ever imported.
5. **No local SQLite deletion/import:** leave the audited synthetic SQLite files
   untouched; they are not part of the clean-start cutover.
