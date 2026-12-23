# Migration and security readiness report

Date: 2026-12-24  
Branch: `feat/devhub-postgresql-migration` (pushed to origin; draft PR
[#1](https://github.com/sandii087/devhub-ai-workspace/pull/1), not merged).
Latest deployed code revision: `6535e116` (documentation updates follow on the
same branch). Isolated free-tier staging is deployed and verified at
`https://devhub-ai-staging.onrender.com` and
`https://devhub-ai-staging.vercel.app`. The existing production Render services,
legacy Neon Singapore database, Supabase project and production environment
were preserved and not modified. Production cutover has not occurred.

## Production go/no-go

**Recommendation: NO-GO for production cutover today.** The application
hardening, PostgreSQL schema/RLS, and isolated staging validation pass, but the
following require separate explicit approval and remain blockers:

1. **Immediate containment for the legacy production default JWT secret
   vulnerability.** The existing production Render service (`main`, old
   revision `a2de36d8`) predates fail-closed configuration and has no
   `ENVIRONMENT`/`SECRET_KEY`; it must be treated as using the built-in default
   JWT secret. Recommended immediate containment (requires owner approval since
   it changes production): pause the old service until cutover, or inject a
   strong random `SECRET_KEY` (>= 32 bytes) into the existing production
   environment. Do not leave it running with the default secret.
2. **Production merge/deploy hazard:** production Render
   `devhub-ai-workspace` has `autoDeploy: yes` on `main` and production Vercel
   `devhub-ai-workspace` is Git-connected to `main`. Merging PR #1 without an
   approved cutover sequence would deploy both frontends/backends to production
   automatically; the hardened backend now fails closed without
   `ENVIRONMENT`/strong `SECRET_KEY`/explicit HTTPS `CORS_ORIGINS` and still
   points at the legacy Supabase URL. Control autoDeploy and complete the
   approved cutover before any merge.
3. **Production database cutover not performed:** production target `neondb`
   remains at `0001_current_app` with zero rows and no `devhub_app` role.
   Migrating to `0002_security_hardening`, provisioning `devhub_app` with an
   interactive password, taking/restore-testing a pre-cutover backup, and
   updating production Render build/health/env all require separate approval.
4. **PR #1 review/merge** is not approved yet.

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

- Production target `neondb` on Neon Ohio `us-east-2`: revision
  `0001_current_app`; all seven application row counts `0`; no `devhub_app`
  role; `devhub_app_staging` has no table privileges there.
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

- Feature branch `feat/devhub-postgresql-migration` is pushed to origin;
  hardening code commit `6535e116` is deployed on staging; draft PR
  [#1](https://github.com/sandii087/devhub-ai-workspace/pull/1) remains open
  against `main` and not merged.
- `.env.neon-validation` and `.env.staging` are ignored, untracked, and mode
  `0600`. Render staging holds only the restricted `devhub_app_staging` runtime
  URL and generated staging values; no owner credential was placed in Render
  or Vercel.
- Existing Render services (`devhub-ai` and `devhub-ai-workspace`), the
  existing Vercel production environment, legacy Singapore database, Supabase
  and local SQLite files were not modified.

## Remaining blockers and required approvals

1. **Immediate containment (approval required):** pause the legacy production
   Render service or inject a strong `SECRET_KEY` to remove the default JWT
   secret exposure; control `autoDeploy` before any merge.
2. **Production cutover approval:** pre-cutover Neon backup/branch +
   restore test; migrate `neondb` `0001_current_app` → `0002_security_hardening`
   with owner credential; provision `devhub_app` and set its password
   interactively; update production Render build (`pip install -e .`), health
   check (`/health/ready`), `PYTHON_VERSION=3.12.8`, and env keys
   (`ENVIRONMENT=production`, runtime `DATABASE_URL`, `DB_SSL_MODE=require`,
   explicit HTTPS `CORS_ORIGINS`, strong `SECRET_KEY`, preserved
   `PBKDF2_SALT`); deploy approved revision; run approved smoke checks. Do not
   put owner/migration credentials in Render.
3. **PR review/merge approval:** do not merge PR #1 until autoDeploy/production
   config/cutover sequence is approved and controlled.
4. **LLM integration is a separate milestone:** no LLM provider is configured;
   code review and evaluation are deterministic/rule-based. Any Gemini/other
   LLM integration would need a separate approved design (provider adapter, key
   management, prompt/data-handling/consent, rate limiting, cost controls,
   evaluation guardrails and tests). Knowledge base is local keyword search
   only; no ingestion/embeddings/pgvector RAG exists.
5. **Legacy resources:** do not delete Supabase, the legacy Neon Singapore
   database (`0004_profile`), or old Render resources without separate
   approval. Keep `PBKDF2_SALT` stable if any legacy hashes are ever imported.
6. **SQLite files:** leave the audited synthetic SQLite copies untouched; no
   import/deletion is part of clean start.
7. **Staging operational notes:** Render free services spin down when idle;
   the staging Vercel project is CLI-deployed and not Git-connected, so future
   staging frontend deploys must run explicitly against `devhub-ai-staging`.
   No paid plans were configured.
