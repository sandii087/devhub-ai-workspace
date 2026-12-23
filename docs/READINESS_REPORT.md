# Migration readiness report

Date: 2026-12-24  
Branch: `feat/devhub-postgresql-migration` (pushed to origin; draft PR
[#1](https://github.com/sandii087/devhub-ai-workspace/pull/1), not merged).
Isolated free-tier staging is deployed and verified at
`https://devhub-ai-staging.onrender.com` and
`https://devhub-ai-staging.vercel.app`. The existing production Render services,
legacy Neon Singapore database, Supabase project and production environment
were preserved and not modified. Production cutover has not occurred.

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

## Isolated staging deployed (free-tier)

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
| Render staging backend | `devhub-ai-staging` (`srv-dcm2ip61egvs73dmik80`) is **Live** at `https://devhub-ai-staging.onrender.com`; free plan, Ohio, Python 3.12.8, branch `feat/devhub-postgresql-migration`, commit `62cb0c09`, deploy `dep-dcm2ipm1egvs73dmilu0`, `autoDeploy: no`, no disk, health check `/health/ready` |
| Render staging config | Env keys verified: `ENVIRONMENT=staging`, `DATABASE_URL` using `devhub_app_staging`/`devhub_staging` with TLS/channel binding and no owner credential, `SECRET_KEY` 64 chars, `PYTHON_VERSION=3.12.8`, `PBKDF2_SALT=devhub-salt`, `DB_SSL_MODE=require`, `CORS_ORIGINS` including `https://devhub-ai-staging.vercel.app` |
| Vercel staging frontend | Separate project `devhub-ai-staging` (`prj_ARwqyYia0wXQUkPQJ7MfTTuSFvdy`) is **Ready** at `https://devhub-ai-staging.vercel.app` (deployment `dpl_6Pe3ZFQECmraTt8GDLcEKywHmDt1`); Next.js, `npm ci`, `npm run build`; `NEXT_PUBLIC_API_URL=https://devhub-ai-staging.onrender.com` set only on staging Production; not Git-connected |

Provisioning applied the migration and the least-privilege script as the Neon
owner, which is a non-superuser with `CREATEROLE`; the role script was adjusted
to create least-privilege roles and verify existing role attributes rather
than attempting superuser-only `ALTER ROLE ... NOSUPERUSER` clauses. The
updated script was validated locally and against Neon.

The Render staging service and separate Vercel staging project were created
with free-tier resources only. No paid resources were purchased, and neither
existing production Render service nor the existing production Vercel project
changed. See [STAGING.md](STAGING.md).

### Staging synthetic end-to-end verification

Both local and hosted staging checks passed against the Neon `devhub_staging`
database. The hosted run used
`https://devhub-ai-staging.onrender.com` with CORS origin
`https://devhub-ai-staging.vercel.app`.

`scripts/verify_staging_e2e.py` passed all 12 steps against the hosted staging
backend:

- root/version, `/health`, `/health/ready` (`database: ok`), CORS preflight for
  `https://devhub-ai-staging.vercel.app`
- anonymous `/api/auth/me`, synthetic registration, login, authenticated `/me`
- workspace create/list with owner enforcement
- code review and evaluation persistence

Extended hosted checks also passed:

- anonymous and invalid/tampered bearer tokens rejected with `401`; duplicate
  registration `409`; wrong password `401`
- client-supplied `owner_id` ignored; workspace owner enforced by the token
  identity
- two distinct synthetic users: private workspace isolation in both directions,
  intended public workspace visibility, and persistence after a fresh login
- hosted AI code review and evaluation returned `code-review`/`pass`
- unconfigured CORS origin rejected (`400`, no allow-origin header)
- staging frontend returned `200`, `/api/healthcheck` returned `200`, and the
  staging backend hostname is present in its built JavaScript assets

Database verification after the hosted runs showed staging persisted `5` users,
`6` workspaces and `4` evaluations (all synthetic E2E records; projects, tasks,
agent_runs and github_repos remain `0`). The runtime role grants remain DML-only
on the seven app tables with no `alembic_version` access. The production target
`neondb` remained at `0001_current_app` with zero rows on all seven tables, no
`devhub_app` role, and no table privileges for `devhub_app_staging`. The E2E
script refuses the production hostname by default; synthetic passwords/tokens
were generated in memory and never printed.

Render runtime logs during deployment and testing showed `0` error/5xx lines;
HTTP statuses were `200` (123), `401` (5), `409` (1), `400` (1), and `405` (1),
with startup complete and health checks returning `200`.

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
- Hosted staging: `scripts/verify_staging_e2e.py` 12/12 steps passed; extended
  hosted auth/authorization/multi-user isolation/AI/CORS/persistence/frontend
  checks passed; Render deploy Live with 0 error/5xx log lines; Vercel
  deployment Ready at `https://devhub-ai-staging.vercel.app`.

## GitHub and secrets status

- Feature branch `feat/devhub-postgresql-migration` is pushed to origin at
  commit `62cb0c09`; draft PR
  [#1](https://github.com/sandii087/devhub-ai-workspace/pull/1) is open against
  `main` and not merged. No production deploy occurred.
- Secret scan over tracked/staged/untracked content and branch commits found no
  actual database credentials, tokens or private keys; only
  placeholders/documentation redaction examples were present.
- `.env.neon-validation` and `.env.staging` are ignored, untracked, and mode
  `0600`. Render staging holds only the restricted `devhub_app_staging` runtime
  URL and its generated staging values; no owner credential was placed in
  Render or Vercel.
- Existing Render services (`devhub-ai` and `devhub-ai-workspace`) and the
  existing Vercel production project `devhub-ai-workspace` were verified
  unchanged after staging deployment.

## Remaining blockers and required approvals

1. **Production cutover approval:** creating the production runtime role
   `devhub_app` (separate from staging), setting its password, changing
   production Render environment variables to the runtime PostgreSQL URL,
   deploying the approved revision, and any production smoke/write checks
   require separate explicit approval. Do not put owner/migration credentials
   in Render.
2. **PR review and merge:** draft PR #1 remains unmerged and requires review;
   merging to `main` is not approved yet.
3. **RLS scope:** RLS is deliberately not enabled on the current schema; if
   multi-tenant database-enforced isolation is required, complete the schema
   and transaction-context design in [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md).
4. **Legacy resources:** do not delete Supabase, the legacy Neon Singapore
   database (`0004_profile`), or old Render resources without separate
   approval. Keep `PBKDF2_SALT` stable if any legacy hashes are ever imported.
5. **No local SQLite deletion/import:** leave the audited synthetic SQLite files
   untouched; they are not part of the clean-start cutover.
6. **Staging operational notes:** Render free services spin down when idle;
   the staging Vercel project is CLI-deployed and not Git-connected, so future
   staging frontend deploys must run from the approved revision. No paid plans
   were configured.
