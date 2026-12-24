# Deployment

DevHub AI runs as a FastAPI backend plus a Next.js frontend. PostgreSQL is the
only supported production/staging database; SQLite is a local-development
fallback.

## Required configuration

| Variable | Production / staging | Notes |
|---|---|---|
| `DATABASE_URL` | **required** | Runtime URL using the least-privilege runtime role (`devhub_app` production, `devhub_app_staging` staging; `postgresql+psycopg://...` or plain `postgresql://`, normalized automatically). |
| `SECRET_KEY` | **required** | Random value of at least 32 bytes with at least 8 distinct characters; default/weak values are rejected in production/staging. Generate with `openssl rand -hex 32`. |
| `ENVIRONMENT` | **required** | `production` or `staging`. Both fail closed. If hosted on Render/Fly and unset, the app assumes `production` and fails closed rather than using development defaults. |
| `PBKDF2_SALT` | until all users upgrade | Must match the salt used by old SQLite hashes (`devhub-salt` unless changed). Keep it stable. |
| `DB_SSL_MODE` | required/recommended | `require`, `verify-ca` or `verify-full`; insecure modes are rejected in production/staging. A remote host defaults to `require` when unset. |
| `DB_SSL_ROOT_CERT` | for `verify-*` | Path to the CA bundle. |
| `CORS_ORIGINS` | **required** | Explicit comma-separated allow-list with no wildcards. Production requires HTTPS and rejects localhost; staging requires HTTPS except localhost for manual local testing. |
| `LOGIN_RATE_LIMIT_PER_MINUTE`, `REGISTER_RATE_LIMIT_PER_MINUTE`, `CODE_REVIEW_RATE_LIMIT_PER_MINUTE`, `EVALUATION_RATE_LIMIT_PER_MINUTE`, `RATE_LIMIT_WINDOW_SECONDS` | optional | Defaults: 10, 10, 20, 20, 60. In-process sliding window; sized for the single free-tier instance. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE` | optional | Defaults: 5, 10, 30, 1800. |
| `DEVHUB_DB_PATH` | development only | SQLite fallback when `DATABASE_URL` is unset outside production/staging. |

The process **fails closed**: in production and staging it refuses to start
without `DATABASE_URL`, with a SQLite URL, with the default/weak `SECRET_KEY`,
without explicit `CORS_ORIGINS`, or with insecure remote TLS settings.

Use separate credentials: the runtime web service gets only `devhub_app`
(production) or `devhub_app_staging` (staging); the database owner/migration
credential is used for Alembic, backups and role provisioning, and must not be
placed in the Render runtime service environment. See
[POSTGRES_SECURITY.md](POSTGRES_SECURITY.md).

## Local development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[test]'
cp .env.example .env          # fill in values; never commit .env
alembic upgrade head
uvicorn main:app --reload
npm ci && npm run dev
```

Without `DATABASE_URL` the backend uses `DEVHUB_DB_PATH` (SQLite) for local
convenience. Tests start their own temporary PostgreSQL cluster and never touch
a developer database.

## Migrations

The chain is `0001_current_app` → `0002_security_hardening`. `0002` adds
nullable indexed `owner_id` columns to `agent_runs`, `evaluations` and
`github_repos`, creates RLS helper functions, enables and forces RLS on all
seven application tables, and installs ownership policies.

```bash
# Apply all migrations with the owner/migration URL (never the app role)
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head

# Inspect (expect 0002_security_hardening)
alembic -x dburl="$MIGRATION_DATABASE_URL" current
alembic -x dburl="$MIGRATION_DATABASE_URL" history
alembic -x dburl="$MIGRATION_DATABASE_URL" check

# Roll back one revision / all migrations (development/test only)
alembic -x dburl="$TEST_DATABASE_URL" downgrade 0001_current_app
alembic -x dburl="$TEST_DATABASE_URL" downgrade base
```

`migrations/env.py` refuses to run against the legacy 22-table DevHub schema
(identified by an `organizations` table or an unknown `alembic_version` such as
`0004_profile`). Never set `ALLOW_LEGACY_DATABASE=1` for that database.

After migrations, provision/refresh the runtime role with
`scripts/postgres_least_privilege.sql`, passing `-v app_role=devhub_app` for
production or `-v app_role=devhub_app_staging` for staging, and set its password
interactively. The script verifies `0002` helper functions and forced RLS on
every application table before applying grants. See
[POSTGRES_SECURITY.md](POSTGRES_SECURITY.md) and [STAGING.md](STAGING.md).

## Data import from SQLite

A **clean-start** production migration was approved on 2026-12-24. No local
SQLite data is imported and the old Render service is preserved untouched.
The importer in [MIGRATION.md](MIGRATION.md) remains a tested
contingency/development tool; using it against production requires changing
that decision with separate approval. Always dry-run first with the
owner/migration credential (the importer calls `setval`, which the runtime role
cannot do). Imported rows predate `0002` owner columns and remain invisible to
the runtime role under RLS.

## Backend deployment (Render)

Production (existing service; **changes require separate approval**):
- Build: `pip install -e .` (the existing production service is still on the
  legacy `poetry install --no-root` command with no lockfile; switch only as
  part of the approved cutover).
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Runtime: `PYTHON_VERSION=3.12.8`; `/health/ready` is the health check path
  (the existing production service has no health check path configured yet).
- Environment variable **names** required before deploying the hardened code:
  `ENVIRONMENT=production`, `DATABASE_URL` (runtime role only),
  `DB_SSL_MODE=require` (or `verify-full` with CA), `CORS_ORIGINS` (explicit
  HTTPS origin list, no localhost), strong `SECRET_KEY`, preserved
  `PBKDF2_SALT`. Optional rate-limit overrides as listed above.
- Migrations and role provisioning are a separate operator release step with
  the owner/migration credential; never place that credential in the runtime
  service or rely on it at request time.
- Health checks: `/health` (liveness) and `/health/ready` (database readiness,
  sanitized `503` on failure).
- **Auto-deploy hazard:** the production Render service is still connected to
  `main` with `autoDeploy: yes`. Merging PR #1 before configuring production
  env/health/build would deploy the hardened code to production, which now
  fails closed without `ENVIRONMENT`/strong `SECRET_KEY`/explicit
  `CORS_ORIGINS` (and still points at the old Supabase URL). Disable autoDeploy
  or complete the approved cutover sequence before any merge.

Staging:
- Use the staging-only [`render.yaml`](../render.yaml) Blueprint and
  [STAGING.md](STAGING.md). It defines a separate `devhub-ai-staging` free-plan
  service in Ohio with no persistent disk, `autoDeploy: false`,
  `healthCheckPath: /health/ready`, `PYTHON_VERSION=3.12.8`, and does not
  modify production environment variables.
- **Deployed staging:** `https://devhub-ai-staging.onrender.com` (service
  `srv-dcm2ip61egvs73dmik80`, free plan, Ohio, no disk, `autoDeploy: no`) uses
  only the restricted `devhub_app_staging`/`devhub_staging` runtime URL.
- **Deployed staging frontend:** `https://devhub-ai-staging.vercel.app`
  (separate project `devhub-ai-staging`, Next.js, CLI-deployed, not
  Git-connected) with `NEXT_PUBLIC_API_URL` pointing at the staging backend.
- Synthetic E2E verifier: `python3 scripts/verify_staging_e2e.py --base-url ...
  --origin ...`; it refuses the production host by default. It covers
  unauthenticated AI endpoint `401`s, request validation `422`s, duplicate
  registration/wrong password negatives, multi-user ownership isolation,
  login rate limiting `429`, and only prints sanitized summaries. See
  [STAGING.md](STAGING.md) for hosted commands and CA-bundle notes.
- Current hosted verification results are recorded in
  [STAGING.md](STAGING.md) and [READINESS_REPORT.md](READINESS_REPORT.md).

## Frontend deployment (Vercel)

- `NEXT_PUBLIC_API_URL` must point at the backend (public, non-secret).
- Build: `npm run build`; tests: `npm test`; type check: `npm run typecheck`;
  lint: `npm run lint`.
- Staging setup is documented in [STAGING.md](STAGING.md); use a separate
  staging project/preview environment without editing production variables.
- Frontend copy describes the actual deterministic agent endpoints; it must
  not claim Gemini/LLM models or RAG while those are not integrated.

## Backups and restore

Treat dumps and archives as secrets because they contain password hashes (and
possibly user data). `backups/` is gitignored; use mode `0600`/encryption.

```bash
# PostgreSQL logical backup (custom format, portable across roles).
# Use a plain postgresql:// URL for pg_dump/pg_restore/psql.
pg_dump "$MIGRATION_DATABASE_URL" --no-owner --no-privileges --format=custom \
  --file="backups/devhub-$(date +%F-%H%M%S).dump"
sha256sum backups/devhub-*.dump
pg_restore --list backups/devhub-*.dump >/dev/null

# Restore into a fresh database/scratch target
pg_restore --no-owner --no-privileges --dbname="$RESTORE_DATABASE_URL" \
  backups/devhub-YYYY-MM-DD-HHMMSS.dump
```

After a restore into a new database, verify `alembic current` and re-run
`scripts/postgres_least_privilege.sql` because `--no-privileges` omits grants.
SQLite snapshots must be taken with `.backup` (or `VACUUM INTO`), not by copying
an open database file. Neon branch/snapshot creation is an owner-console
decision; keep a logical dump as well.

## Rollback

Use the detailed [CUTOVER_RUNBOOK.md](CUTOVER_RUNBOOK.md):

1. Stop the backend or route traffic away/freeze writes.
2. Take a dump of any new target state for reconciliation.
3. Restore the pre-change PostgreSQL backup (`pg_restore`) or switch to the
   pre-change Neon branch, then re-apply the runtime role grants.
4. Redeploy the previous application revision. **Do not simply roll the app
   back to pre-`0002` code while forced RLS remains enabled:** old code does not
   set `app.current_user_id`, so it would see no rows. Restore the pre-`0002`
   database/branch first (or, only with approval and confirmed disposable data,
   run the owner-side downgrade `alembic ... downgrade 0001_current_app`), then
   roll back the app.
5. Keep the SQLite source and legacy resources untouched until a separate
   approved decommission.

The legacy Neon Singapore database is never part of this rollback path and must
remain unmodified.

## Cutover checklist

See [CUTOVER_RUNBOOK.md](CUTOVER_RUNBOOK.md) for commands and decision points.
Clean-start and hardening items completed locally/staging:

- [x] Render Free plan/no persistent disk confirmed; clean-start approved.
- [x] Local SQLite copies audited read-only as synthetic-only; not imported;
      hashes unchanged and no SQLite file deleted.
- [x] Isolated staging Neon database `devhub_staging` migrated to hardened
      schema `0002_security_hardening`; `devhub_app_staging` least-privilege
      role provisioned and denials verified (`42501`).
- [x] Fail-closed config: strong `SECRET_KEY`, explicit HTTPS `CORS_ORIGINS`,
      remote TLS validation, hosted-platform detection without `ENVIRONMENT`.
- [x] Auth required on code-review/evaluation/workspace endpoints; ownership
      scoping for workspaces/projects/tasks/agent runs/evaluations/repos;
      strict request validation; login/register/AI rate limits; sanitized 500s.
- [x] Forced RLS migration `0002_security_hardening` with transaction-local
      identity, column-level `users` update grant, and RLS/role/API regression
      tests.
- [x] Frontend copy corrected: no Gemini/25+ model/RAG/live-LLM claims; LLM
      integration documented as a separate milestone.
- [x] Staging `.env.staging` verified as fail-closed config; guarded synthetic
      E2E extended with auth/validation/isolation/rate-limit checks.
- [x] Dependencies audited (`npm audit` 0), backend/frontend tests, typecheck,
      lint and build passed.
- [x] Secrets ignored/untracked and checked before commit/PR preparation.
- [x] Separate free-tier Render staging service `devhub-ai-staging` and
      separate Vercel staging project deployed; restricted staging runtime URL
      configured.
- [x] Existing production Render services, production Vercel project, legacy
      Singapore database, Supabase, and local SQLite verified untouched.

Remaining production steps (require separate explicit approval):

- [ ] Immediate containment for the legacy production default JWT secret
      (pause old service or inject a strong `SECRET_KEY`) and disable/control
      Render autoDeploy before any merge.
- [ ] Review and merge draft PR #1 if approved.
- [ ] Production pre-cutover Neon backup/branch taken and restore-tested in
      scratch; `neondb` migrated from `0001_current_app` to
      `0002_security_hardening` with owner credential.
- [ ] Production `devhub_app` least-privilege role provisioned and password
      stored securely (owner credential kept out of Render).
- [ ] Production Render build/health/env updated: `pip install -e .`, health
      check `/health/ready`, `PYTHON_VERSION=3.12.8`, runtime `DATABASE_URL`,
      `ENVIRONMENT=production`, `DB_SSL_MODE=require`, explicit HTTPS
      `CORS_ORIGINS`, strong `SECRET_KEY`, preserved `PBKDF2_SALT`.
- [ ] Approved revision deployed; `/health` and `/health/ready` verified with
      runtime role; approved production smoke checks passed.
- [ ] Previous deployment revision and rollback path recorded (including
      pre-`0002` DB restore before any app rollback); legacy Singapore DB,
      Supabase, old Render resources and local SQLite preserved untouched.
- [ ] No paid resources purchased; no production data import/password reset/
      deletion/deploy occurred without separate approval.
