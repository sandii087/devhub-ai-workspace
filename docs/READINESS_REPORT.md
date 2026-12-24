# Migration and security readiness report

Date: 2026-12-24 (post-cutover update)
Production outcome: **cutover executed and verified — production is live on the
hardened code.** PR [#1](https://github.com/sandii087/devhub-ai-workspace/pull/1)
was merged (`aa7aa407`); the production backend (`dep-dcmcigjl550s7388i3kg`)
and Vercel production frontend (`devhub-ai-workspace-lecdtzugp-…`) are live.
Isolated staging remains deployed at
`https://devhub-ai-staging.onrender.com` and
`https://devhub-ai-staging.vercel.app`. The separate legacy `devhub-ai` Render
service and legacy Neon Singapore database were not modified. The old Supabase
project (`khhlmqrkmvfmvbsrdmtv`) was **not deleted**; see the decommission
audit below.

## Production go-live outcome

**GO — cutover completed 2026-12-24 under explicit approval**, in this order:
production Render `autoDeploy` disabled and the vulnerable old service
suspended; pre-cutover Neon backup taken and restore-tested; `neondb` migrated
`0001_current_app → 0002_security_hardening` with zero pre-existing rows;
least-privilege `devhub_app` role provisioned; secure production env
(`ENVIRONMENT=production`, strong `SECRET_KEY`, runtime `DATABASE_URL`,
`DB_SSL_MODE=require`, HTTPS-only `CORS_ORIGINS`, `PBKDF2_SALT`,
`PYTHON_VERSION=3.12.8`; legacy `JWT_SECRET`/`GEMINI_API_KEY` removed); build
`pip install -e .` and health check `/health/ready` configured. The hardened
backend was deployed (19/19 synthetic smoke steps passed), PR #1 merged, and
the merged `main` revision redeployed. Vercel production env points at the
production backend and Preview env at the staging backend (preview isolation).
Fresh post-cutover backup `backups/post-cutover-20261224-130158.dump` was
restore-verified (revision `0002_security_hardening`, counts match live, forced
RLS on all seven tables). Production logs showed 0 5xx/0 tracebacks.

### Supabase decommission-readiness audit (project `khhlmqrkmvfmvbsrdmtv`)

- **Dependency check: clean.** Production and staging Render services use Neon
  Ohio exclusively (`neondb` / `devhub_staging`, no `SUPABASE_*` variables);
  repository code/config contains Supabase references only in historical docs;
  no GitHub secrets, no GitHub Actions workflows, no Render cron jobs (three
  web services only), and Vercel env vars reference only the Render backends.
  No application, deployment, environment variable, integration or scheduled
  job depends on the old Supabase project.
- **Internal inventory: completed via authenticated Supabase CLI** (the
  earlier MCP-bound-to-a-different-project blocker is resolved; that other
  project, PhysioMotion-AI, was not modified). `DevHub-AI`
  (`khhlmqrkmvfmvbsrdmtv`, eu-west-1, ACTIVE_HEALTHY, PostgreSQL 17) is
  effectively empty: **0 public tables**, 0 auth users/identities/sessions/
  refresh tokens/MFA factors, 0 storage buckets/objects, 0 edge functions,
  0 secrets, 0 vault secrets, no policies/triggers, no applied migrations,
  `pg_cron` not installed (no scheduled jobs), and only default extensions
  installed. The sole public function is Supabase's default `rls_auto_enable`
  helper. Database size is 11 MB (platform overhead). A full export
  (project metadata, the 4 default API keys, secrets/functions lists, schema
  inventory, and auth/storage data exports — all empty) is retained locally
  in `backups/supabase-khhl-pre-decommission-20261224-133133/` (mode
  `0700`/`0600`, gitignored, with `MANIFEST.sha256`); no values were printed.
- **Verdict: safe to delete, pending explicit approval.** Nothing depends on
  the project (see above) and its contents are inventoried and exported.
  The project was **not** deleted in this audit.

## Approved strategy: clean start

The existing Render service was confirmed to use the **Free compute plan with
no persistent disk**. A clean-start migration to the new Neon Ohio PostgreSQL
database was approved on 2026-12-24:

- **No local SQLite data will be imported.** The audited local SQLite copies
  contain only synthetic test data and remain untouched.
- Production starts on the clean Neon `neondb` database (currently
  `0001_current_app`, zero rows; will advance to `0002_security_hardening` only
  during the approved cutover).
- `PBKDF2_SALT` stays at the preserved default (`devhub-salt`) for
  compatibility; clean-start means there are no legacy hashes to migrate.
- The importer remains available and tested as a contingency/development tool
  but is not part of the clean-start cutover. Imported rows would have
  `owner_id IS NULL` and be invisible to the runtime role under RLS. See
  [MIGRATION.md](MIGRATION.md).

## Neon production target check (read-only)

Connectivity was checked through scripts that loaded `.env.neon-validation`
without printing the URL or password:

- Production target `neondb` on Neon Ohio `us-east-2`: **was** revision
  `0001_current_app` with all seven row counts `0` before cutover; at the
  2026-12-24 cutover it was migrated to `0002_security_hardening`,
  `devhub_app` was provisioned, and it now holds only synthetic smoke rows
  from approved verification. `devhub_app_staging` has no table privileges
  there.
- Staging database `devhub_staging`: revision
  `0002_security_hardening`; forced RLS on all seven tables; runtime role
  `devhub_app_staging` hardened (see below).
- `.env.neon-validation` is listed in `.gitignore`, untracked, mode `0600`.

## SQLite audit (read-only, unchanged)

All three local SQLite files previously passed `PRAGMA integrity_check` with
zero foreign-key violations. They contain only synthetic test/demo records and
are not production data. No file was modified; hashes remain unchanged from the
earlier audit. The active workspace root has no SQLite database file.

| Path | Size | SHA-256 | Rows / users |
|---|---:|---|---|
| `/Users/sandeepyadav/devhub-ai-workspace/devhub.db` | 53248 | `45253fb44b7bdb4a4421f5003a900061dbd7bcaa5196462641444a87db7f49bc` | 3 users, 1 workspace, 1 project, 1 task, 2 agent_runs, 2 evaluations, 0 repos |
| `/Users/sandeepyadav/devhub.db` | 53248 | `05bfc0c06c521b3d2b42b9783c5ca7d949205a23efdef508b94b05a89c2bffd8` | 3 users, 1 workspace, 1 project, 1 task, 1 agent_run, 1 evaluation, 0 repos |
| `/Users/sandeepyadav/devhub/devhub.db` | 53248 | `c118ba43587dc765be127300a1bff09b021d380aba367945140da4aea55ae7e1` | 1 user, 1 workspace, 1 project, 1 task, 0 agent_runs, 0 evaluations, 0 repos |

## Render user-data recovery assessment (resolved by clean start)

Read-only checks of the live production Render service returned healthy `200`
responses from `/health` and `/` (API version `2.0.0`). Repository evidence from
the deployed lineage (`a2de36d8`) shows local SQLite/in-memory auth on the
free plan with no persistent disk; the owner confirmed no durable production
user data exists there. Clean start therefore does not depend on recovering
Render data. Production Render remains at deploy `dep-dcjc3vks728c73abfb8g`
(`a2de36d8`, 2026-12-19); no production deploy occurred in this pass.

## Hardening completed in this pass

- **Fail-closed configuration** (`devhub/config.py`): production/staging
  require PostgreSQL, strong `SECRET_KEY` (>= 32 bytes, >= 8 distinct chars,
  rejects default/known weak values), explicit `CORS_ORIGINS` (no wildcards,
  production HTTPS only and no localhost, staging HTTPS except localhost),
  secure remote TLS modes (rejects `disable`/`allow`/`prefer`), valid JWT
  algorithm, and bounded rate-limit settings. Hosted platforms (Render/Fly)
  without `ENVIRONMENT` are treated as production and fail closed rather than
  using development defaults.
- **Authentication and authorization**: code-review, evaluations, workspace
  create/list/get now require a valid bearer token (`401` when missing/invalid;
  `require_permission` returns `401` for unauthenticated callers, `403` only for
  authenticated role denial). Workspace/project/task/agent-run/evaluation/repo
  access is ownership-scoped, project writes reject missing/unauthorized
  projects, evaluation listings return only the caller's rows, and client
  `owner_id` spoofing is rejected by strict request models. Anonymous `/me`
  keeps its legacy shape.
- **Validation and rate limiting** (`devhub/schemas.py`,
  `devhub/rate_limit.py`, `devhub/auth_routes.py`): strict Pydantic models with
  `extra="forbid"`, code/output/prompt length and blank checks, supported
  language/agent allow-lists, bounded query parameters, username/email/password
  format/length rules, and in-process sliding-window limits for
  login/register/code-review/evaluation (with `Retry-After` on `429`).
- **Error sanitization** (`devhub/main.py`): SQLAlchemy/database exceptions and
  readiness failures are logged by class name only and returned as generic
  JSON (`500 {"detail": "Internal server error"}` / sanitized `503`) with no
  SQL, parameters, hosts or driver details.
- **PostgreSQL ownership and forced RLS** (`migrations/versions/0002_security_hardening.py`,
  `devhub/orm.py`, `devhub/database.py`, `devhub/db.py`,
  `scripts/postgres_least_privilege.sql`):
  - nullable indexed `owner_id` foreign keys on `agent_runs`, `evaluations`,
    `github_repos`;
  - RLS helper functions `current_app_user_id()` / `current_app_username()`
    with `SET search_path = pg_catalog` and `PUBLIC` execute revoked;
  - `ENABLE` + `FORCE ROW LEVEL SECURITY` on all seven application tables with
    ownership/visibility policies (including deny-by-default without identity
    and viewer-only registration);
  - transaction-local `set_config('app.current_user_id' / 'app.auth_username',
    ..., true)` in `session_scope()` so pooled connections never leak identity;
  - runtime role grants reduced to `users` `SELECT`/`INSERT`/`DELETE` +
    column-level `UPDATE (password_hash)` (no role escalation), DML on the
    other six tables, sequence `USAGE`/`SELECT` (no `setval`), helper `EXECUTE`;
  - role script now refuses targets missing `0002` helper functions or forced
    RLS and validates existing role attributes.
- **Frontend copy accuracy**: removed the "AI models 25+ / Gemini free tier"
  claim and RAG/LLM/persisted-agent overclaims from dashboard, agents,
  AI-chat, evaluation, knowledge, projects and board copy. The UI now states
  that code review/evaluation are deterministic/rule-based, no LLM provider is
  configured, LLM-backed agents are a separate milestone, and knowledge search
  is local browser keyword search (no backend ingestion/embeddings/RAG).
- **Config and docs**: updated `.env.example`, `.env.staging.example`,
  `render.yaml`, `README.md`, `docs/POSTGRES_SECURITY.md`,
  `docs/DEPLOYMENT.md`, `docs/CUTOVER_RUNBOOK.md`, `docs/STAGING.md`,
  `docs/MIGRATION.md` and this report for `0002`, RLS, auth/rate limits,
  production build/health/env prep, rollback compatibility and the LLM
  milestone.

## Isolated staging (free-tier, hardened)

| Item | Staging value / state |
|---|---|
| Neon database | `devhub_staging` (owner `neondb_owner`), Ohio `us-east-2`, revision `0002_security_hardening` |
| RLS | enabled + forced on all seven application tables; `PUBLIC` has no execute on helper functions |
| Runtime role | `devhub_app_staging`: `LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` |
| Runtime grants | users `SELECT`/`INSERT`/`DELETE` + `UPDATE(password_hash)` only; other six tables `SELECT`/`INSERT`/`UPDATE`/`DELETE`; sequence `USAGE`/`SELECT`; helper `EXECUTE`; no `alembic_version` |
| Runtime denials verified | `SELECT alembic_version`, `CREATE TABLE`, `TRUNCATE`, `setval`, `UPDATE users SET role=...` all fail with SQLSTATE `42501` |
| Runtime visibility without identity | `0` rows in all seven tables (deny-by-default) |
| Local secret file | `.env.staging` mode `0600`, ignored/untracked; runtime role URL only (no owner credential), generated `SECRET_KEY`, `PBKDF2_SALT=devhub-salt`, TLS/channel binding, staging CORS origins |
| Render staging backend | **Live** `https://devhub-ai-staging.onrender.com` — service `devhub-ai-staging` (`srv-dcm2ip61egvs73dmik80`), free, Ohio, Python 3.12.8, branch `feat/devhub-postgresql-migration`, commit `6535e116`, deploy `dep-dcm3gnflk1mc73dthmig`, `autoDeploy: no`, no disk, health check `/health/ready` |
| Vercel staging frontend | **Ready** `https://devhub-ai-staging.vercel.app` (deployment `https://devhub-ai-staging-pv1gezzlg-keeponn87-7349.vercel.app`) — separate project `devhub-ai-staging` (`prj_ARwqyYia0wXQUkPQJ7MfTTuSFvdy`), CLI-deployed, not Git-connected; `NEXT_PUBLIC_API_URL` set only on staging Production |

### Staging verification results

- **Migration and role script:** `alembic upgrade head` advanced staging from
  `0001_current_app` to `0002_security_hardening`; the refreshed least-privilege
  script succeeded and verified helper functions/forced RLS. Production target
  `neondb` was not touched.
- **Local staging-mode E2E:** `scripts/verify_staging_e2e.py` passed all 19
  steps against a local server using `.env.staging` and the migrated staging DB.
- **Hosted staging E2E:** the same verifier passed all 19 steps against
  `https://devhub-ai-staging.onrender.com` with origin
  `https://devhub-ai-staging.vercel.app`: root/health/readiness, CORS preflight,
  anonymous `/me`, unauthenticated/invalid token `401`s, unauthenticated
  code-review/evaluation `401`s, registration/login/authenticated `/me`,
  duplicate registration `409`, wrong password `401`, 7 validation `422`
  cases, workspace create/list with owner enforcement, code review, evaluation
  ownership/listing, multi-user isolation (private workspace denied/not listed,
  other user's evaluations empty, distinct owner ids), and login rate limit
  `429` after 10 probes.
- **Staging DB after runs:** owner-side counts `users=9`, `workspaces=8`,
  `evaluations=7` (`projects/tasks/agent_runs/github_repos=0`). Both new E2E
  evaluations have non-null owner ids; the five pre-`0002` synthetic
  evaluations have `owner_id IS NULL` and are intentionally invisible under
  RLS. No production data exists in staging.
- **Hosted frontend:** `/`, `/agents`, `/ai-chat`, `/evaluation`, `/knowledge`,
  `/projects`, `/project-board` and `/api/healthcheck` returned `200`; HTML/JS
  contained the staging API host; no Gemini/GEMINI_API_KEY/25+/AI-models or
  misleading RAG claims were found in pages/JS.
- **Render runtime logs after deploy/E2E:** 140 HTTP access lines — `200` (116),
  `401` (14), `404` (1), `409` (1), `422` (7), `429` (1); `0` 5xx lines and
  `0` error/exception log lines; startup complete and health checks `200`.
- **Production untouched:** production Render `devhub-ai-workspace` remains on
  deploy `dep-dcjc3vks728c73abfb8g` / commit `a2de36d8`; legacy `devhub-ai`
  Render service untouched; production Vercel production alias returned `200`
  and was not deployed/configured by this pass (existing Git integration may
  show non-production preview deployments for branch pushes); production Neon
  target unchanged (`0001_current_app`, zero rows, no `devhub_app` role).

## Regression results

- Backend: `python3 -m pytest -q` → **84 passed** (temporary isolated
  PostgreSQL cluster; includes migrations upgrade/check/downgrade, RLS,
  least-privilege role/denials, API auth/validation/isolation/rate-limit/error
  sanitization, fail-closed config, legacy salt compatibility).
- Frontend: `npm test` → **8 passed** (2 files, including copy-accuracy
  regression test); `npm run typecheck`, `npm run lint`, and `npm run build`
  passed.
- Dependency audit: `npm audit` → **0 vulnerabilities** (production
  `--omit=dev` also 0).
- Secret scan: no credentials/tokens/private keys in tracked/staged/untracked
  changes; only placeholders and redaction examples. Staging/deploy outputs
  printed no passwords/tokens/connection URLs.
- Staging YAML/JSON parse checks passed; no paid resources purchased.

## GitHub and secrets status

- PR [#1](https://github.com/sandii087/devhub-ai-workspace/pull/1) merged as
  `aa7aa407`; hardened code `6535e116`/`d4e06589` is live on production and
  staging. This post-cutover documentation update follows separately.
- `.env.neon-validation`, `.env.staging` and `.env.production` are ignored,
  untracked, and mode `0600`. Render production/staging hold only restricted
  runtime URLs and generated secrets; no owner credential was placed in Render
  or Vercel. No credential values were printed during cutover or audit.
- The separate legacy `devhub-ai` Render service and legacy Singapore database
  were not modified. The old Supabase project was audited (dependency-free) but
  not deleted; local SQLite files remain untouched.

## Remaining follow-ups and required approvals

1. **Supabase deletion (separate approval required):** internal inventory and
   secure export completed via authenticated Supabase CLI — the project is
   effectively empty and nothing depends on it. Deletion awaits explicit
   approval; the project has not been deleted.
2. **Production Render `autoDeploy` decision:** currently off (manual backend
   deploys). Re-enable deliberately when ready; Vercel production auto-deploys
   on merges to `main`.
3. **LLM integration is a separate milestone:** no LLM provider is configured;
   code review and evaluation are deterministic/rule-based. Any Gemini/other
   LLM integration would need a separate approved design (provider adapter, key
   management, prompt/data-handling/consent, rate limiting, cost controls,
   evaluation guardrails and tests). Knowledge base is local keyword search
   only; no ingestion/embeddings/pgvector RAG exists.
4. **Legacy resources:** do not delete the legacy Neon Singapore database
   (`0004_profile`) or old Render resources without separate approval. Keep
   `PBKDF2_SALT` stable if any legacy hashes are ever imported.
5. **SQLite files:** leave the audited synthetic SQLite copies untouched; no
   import/deletion is part of clean start.
6. **Staging operational notes:** Render free services spin down when idle;
   the staging Vercel project is CLI-deployed and not Git-connected, so future
   staging frontend deploys must run explicitly against `devhub-ai-staging`.
   No paid plans were configured.
