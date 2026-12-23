# Migration readiness report

Date: 2026-12-24  
Branch: `feat/devhub-postgresql-migration` (local commits only; not pushed or
deployed). Production, the legacy Singapore database, Supabase and external
systems were not modified.

## Rotated Neon credential check

Connectivity was checked through a redacting script that loaded
`.env.neon-validation` without printing the URL or password. Results:

- Neon Ohio endpoint (`us-east-2`) reachable, PostgreSQL 18.7, database
  `neondb`, schema `public`.
- Query parameters include `sslmode=require` and `channel_binding=require`.
- Relations present: the seven current application tables plus
  `alembic_version`; revision `0001_current_app`; all row counts `0`; no
  legacy `organizations` table.
- `.env.neon-validation` is now listed in `.gitignore` and was not committed.

## SQLite audit (read-only)

All three local SQLite files passed `PRAGMA integrity_check` with zero
foreign-key violations. They contain only synthetic test/demo records and are
not production data. No file was modified.

| Path | Size | Last modified | SHA-256 | Rows / users |
|---|---:|---|---|---|
| `/Users/sandeepyadav/devhub-ai-workspace/devhub.db` | 53248 | 2026-12-19 23:11:05 | `45253fb44b7bdb4a4421f5003a900061dbd7bcaa5196462641444a87db7f49bc` | 3 users (`testuser`, `flowuser`, `cruduser`), 1 workspace, 1 project, 1 task, 2 agent_runs, 2 evaluations, 0 repos |
| `/Users/sandeepyadav/devhub.db` | 53248 | 2026-12-19 19:09:54 | `05bfc0c06c521b3d2b42b9783c5ca7d949205a23efdef508b94b05a89c2bffd8` | 3 users (`testuser`, `flowuser`, `cruduser`), 1 workspace, 1 project, 1 task, 1 agent_run, 1 evaluation, 0 repos |
| `/Users/sandeepyadav/devhub/devhub.db` | 53248 | 2026-12-19 19:08:58 | `c118ba43587dc765be127300a1bff09b021d380aba367945140da4aea55ae7e1` | 1 user (`verify_user`), 1 workspace, 1 project, 1 task, 0 agent_runs, 0 evaluations, 0 repos |

The active workspace root (`/Users/sandeepyadav/AI-Agent-Lab/devhub-ai-workspace`)
currently has no SQLite database file; the earlier local snapshot referenced
during validation is the `/Users/sandeepyadav/devhub-ai-workspace/devhub.db`
copy above. All password hashes in these copies are 64-character legacy
PBKDF2 values (synthetic test passwords), and none should be imported as
production data.

**Authoritative source conclusion:** no authoritative production data source
was found locally. Production cutover is blocked until the Render source
question is resolved or a clean-start decision is explicitly approved.

## Render user-data recovery assessment

Read-only checks of the live Render service (`devhub-ai-workspace.onrender.com`)
returned healthy `200` responses from `/health` and `/` with API version
`2.0.0`. No other endpoint was probed and nothing was changed.

What the repository shows about that deployment lineage (commit `a2de36d8`):

- The old backend uses local SQLite via `sqlite3.connect(DEVHUB_DB_PATH)` with
  default `./devhub.db`; it does not use `DATABASE_URL` or PostgreSQL.
- The repository has no `render.yaml`, `Dockerfile`, `Procfile`, or persistent
  disk configuration, and `.gitignore` excludes `*.db`/`devhub.db`; no SQLite
  data file is tracked.
- In that revision, `main.py` imports `init_db` but never calls it at startup,
  and `/api/auth/register` stores registrations only in an in-memory
  `users_db` dictionary, not SQLite. The old code therefore does not provide a
  durable user store on a fresh instance.
- This environment has no Render API key/CLI or dashboard session, so the
  service's disk attachment, logs, snapshots, or instance filesystem cannot be
  inspected from here. Render disks, when attached, are configured in the
  dashboard/API and are not visible in Git.

Recovery conclusion: durable Render user data is **unverified and likely
absent** for the above reasons, but it cannot be proven absent without Render
owner access. If any data is to be recovered, the owner must (with separate
approval) inspect the Render service's disk/backups via the dashboard/API,
take a read-only snapshot/export if a disk exists, and verify its integrity and
ownership. If the service has no persistent disk, Render's ephemeral filesystem
means any local `devhub.db` was lost on deploy/restart/spin-down and cannot be
recovered remotely. Nothing in production was modified during this assessment.

## Hardening completed in this pass

- Added `.env.neon-validation` to `.gitignore`.
- Made `staging` fail closed like production (requires PostgreSQL URL,
  non-default secret, remote TLS), with tests.
- Prepared and locally validated the least-privilege `devhub_app` role SQL and
  documented the RLS evaluation in [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md).
- Prepared backup/migration/rollback/verification runbook in
  [CUTOVER_RUNBOOK.md](CUTOVER_RUNBOOK.md).
- Prepared Render/Vercel staging configuration in [STAGING.md](STAGING.md),
  `render.yaml`, `vercel.staging.json`, and `.env.staging.example`.
- Upgraded vulnerable development tooling: `vitest` 5.1.2, `vite` 8.4.5,
  `jsdom` 31.3.0, plus the safe lockfile update. `npm audit` now reports
  `0` vulnerabilities (production `--omit=dev` also `0`).
- Preserved legacy PBKDF2 verification and `PBKDF2_SALT` handling; added a test
  for a configured legacy salt.

## Regression results

- Backend: pytest `56 passed` (includes isolated temporary PostgreSQL cluster,
  migrations, importer, API, concurrency, least-privilege role, staging
  fail-closed, and legacy salt compatibility tests).
- Frontend: Vitest `5 passed`; TypeScript typecheck, ESLint and production
  build passed.
- Dependency audit: `npm audit` `0` vulnerabilities.

## Remaining blockers and required approvals

1. **Production data source / Render recovery decision:** resolve via Render
   owner access, or explicitly approve starting production with an empty
   database (which would not preserve any unverified Render data).
2. **Production cutover approval:** push/deploy, production Render/Vercel
   environment changes, real-data import, DNS/traffic changes, and production
   credential changes were not performed and require separate explicit
   approval.
3. **Neon production provisioning:** only the empty Ohio validation target was
   verified; production project/branch creation, role provisioning, and
   migration require approval.
4. **RLS scope:** RLS is deliberately not enabled on the current schema; if
   multi-tenant database-enforced isolation is required, complete the schema
   and transaction-context design in [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md).
5. **Staging apply/deploy:** Render/Vercel staging files are prepared but no
   staging service, project, domain, or secret has been created; Vercel/Render
   credentials and cost choices need approval.
6. **Legacy resources:** do not delete Supabase, the legacy Singapore database
   (`0004_profile`), or old Render resources without separate approval. Keep
   `PBKDF2_SALT` unchanged until all users have upgraded to scrypt.
