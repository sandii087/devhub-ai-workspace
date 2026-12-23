# Deployment

DevHub AI runs as a FastAPI backend plus a Next.js frontend. PostgreSQL is the
only supported production/staging database; SQLite is a local-development
fallback.

## Required configuration

| Variable | Production / staging | Notes |
|---|---|---|
| `DATABASE_URL` | **required** | Runtime URL using the least-privilege runtime role (`devhub_app` production, `devhub_app_staging` staging; `postgresql+psycopg://...` or plain `postgresql://`, normalized automatically). |
| `SECRET_KEY` | **required** | Long random value; the built-in default is rejected in production/staging. |
| `ENVIRONMENT` | **required** | `production` or `staging`. Both fail closed. |
| `PBKDF2_SALT` | until all users upgrade | Must match the salt used by old SQLite hashes (`devhub-salt` unless changed). Keep it stable. |
| `DB_SSL_MODE` | recommended | `require`, `verify-ca` or `verify-full`. A remote host defaults to `require` in production/staging. |
| `DB_SSL_ROOT_CERT` | for `verify-*` | Path to the CA bundle. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE` | optional | Defaults: 5, 10, 30, 1800. |
| `CORS_ORIGINS` | optional | Comma-separated; defaults to the Vercel/local origins. |
| `DEVHUB_DB_PATH` | development only | SQLite fallback when `DATABASE_URL` is unset outside production/staging. |

The process **fails closed**: in production and staging it refuses to start
without `DATABASE_URL`, with a SQLite URL, or with the default `SECRET_KEY`.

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

```bash
# Apply all migrations with the owner/migration URL (never the app role)
alembic -x dburl="$MIGRATION_DATABASE_URL" upgrade head

# Inspect
alembic -x dburl="$MIGRATION_DATABASE_URL" current
alembic -x dburl="$MIGRATION_DATABASE_URL" history
alembic -x dburl="$MIGRATION_DATABASE_URL" check

# Roll back the initial migration (development/test only; drops seven tables)
alembic -x dburl="$TEST_DATABASE_URL" downgrade base
```

`migrations/env.py` refuses to run against the legacy 22-table DevHub schema
(identified by an `organizations` table or an unknown `alembic_version` such as
`0004_profile`). Never set `ALLOW_LEGACY_DATABASE=1` for that database.

After migrations, provision/refresh the runtime role with
`scripts/postgres_least_privilege.sql`, passing `-v app_role=devhub_app` for
production or `-v app_role=devhub_app_staging` for staging, and set its password
interactively; see [POSTGRES_SECURITY.md](POSTGRES_SECURITY.md) and
[STAGING.md](STAGING.md). RLS is deliberately not enabled on the current
schema.

## Data import from SQLite

A **clean-start** production migration was approved on 2026-12-24. No local
SQLite data is imported and the old Render service is preserved untouched.
The importer in [MIGRATION.md](MIGRATION.md) remains a tested
contingency/development tool; using it against production requires changing
that decision with separate approval. Always dry-run first with the
owner/migration credential (the importer calls `setval`, which the runtime role
cannot do).

## Backend deployment (Render)

Production:
- Build: `pip install -e .`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Set runtime environment variables in the service dashboard (never in git).
- Run migrations and role provisioning as a separate release/operator step with
  the owner/migration credential; do not expose that credential to the runtime
  service or rely on it at request time.
- Health checks: `/health` (liveness) and `/health/ready` (database readiness).

Staging:
- Use the staging-only [`render.yaml`](../render.yaml) Blueprint and
  [STAGING.md](STAGING.md). It defines a separate `devhub-ai-staging` free-plan
  service in Ohio with no persistent disk, and does not modify production
  environment variables.
- **Deployed staging:** `https://devhub-ai-staging.onrender.com` (service
  `srv-dcm2ip61egvs73dmik80`, Live commit `62cb0c09`, deploy
  `dep-dcm2ipm1egvs73dmilu0`, free plan, Ohio, no disk, `autoDeploy: no`) uses
  only the restricted `devhub_app_staging`/`devhub_staging` runtime URL.
- **Deployed staging frontend:** `https://devhub-ai-staging.vercel.app`
  (separate project `devhub-ai-staging`, Next.js, CLI-deployed, not
  Git-connected) with `NEXT_PUBLIC_API_URL` pointing at the staging backend.
- Hosted synthetic E2E (12 base steps plus extended auth/authorization/
  multi-user isolation/AI/CORS/persistence/frontend checks) passed against the
  hosted staging URLs. Production Render services and the production Vercel
  project were not modified.
- Synthetic E2E verifier: `python3 scripts/verify_staging_e2e.py --base-url ...
  --origin ...`; it refuses the production host by default. See
  [STAGING.md](STAGING.md) for hosted commands and CA-bundle notes.

## Frontend deployment (Vercel)

- `NEXT_PUBLIC_API_URL` must point at the backend (public, non-secret).
- Build: `npm run build`; tests: `npm test`; type check: `npm run typecheck`;
  lint: `npm run lint`.
- Staging setup is documented in [STAGING.md](STAGING.md); use a separate
  staging project/preview environment without editing production variables.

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
4. Redeploy the previous application revision. Do not run
   `alembic downgrade base` in production unless explicitly approved and data
   is confirmed disposable.
5. Keep the SQLite source and legacy resources untouched until a separate
   approved decommission.

The legacy Neon Singapore database is never part of this rollback path and must
remain unmodified.

## Cutover checklist

See [CUTOVER_RUNBOOK.md](CUTOVER_RUNBOOK.md) for commands and decision points.
Clean-start items already completed locally/staging:

- [x] Render Free plan/no persistent disk confirmed; clean-start approved.
- [x] Local SQLite copies audited read-only as synthetic-only; not imported;
      hashes unchanged and no SQLite file deleted.
- [x] Isolated staging Neon database `devhub_staging` migrated to
      `0001_current_app`; `devhub_app_staging` least-privilege role provisioned
      and denials verified (`42501`).
- [x] Staging `.env.staging` verified as fail-closed config; local staging-mode
      synthetic E2E passed all 12 steps; production target `neondb` stayed at
      zero rows with no `devhub_app` role.
- [x] Dependencies audited (`npm audit` 0), backend/frontend tests, typecheck,
      lint and build passed.
- [x] Secrets ignored/untracked and checked before commit/PR preparation.
- [x] Feature branch pushed and draft PR #1 opened against `main` (not merged).
- [x] Separate free-tier Render staging service `devhub-ai-staging` and
      separate Vercel staging project deployed; restricted staging runtime URL
      configured; hosted 12-step E2E plus extended auth/authorization/
      multi-user isolation/AI/CORS/persistence/frontend checks passed.
- [x] Existing production Render services, production Vercel project, legacy
      Singapore database, Supabase, and local SQLite verified untouched.

Remaining production steps (require separate explicit approval):

- [ ] Review and merge draft PR #1 if approved.
- [ ] Production pre-cutover Neon backup/branch taken and restore-tested in
      scratch.
- [ ] Production `devhub_app` least-privilege role provisioned and password
      stored securely (owner credential kept out of Render).
- [ ] Production Render env updated with runtime `DATABASE_URL`, fail-closed
      `ENVIRONMENT=production`, TLS mode, `CORS_ORIGINS`, strong `SECRET_KEY`,
      preserved `PBKDF2_SALT`.
- [ ] Approved revision deployed; `/health` and `/health/ready` verified with
      runtime role; approved production smoke checks passed.
- [ ] Previous deployment revision and rollback path recorded; legacy
      Singapore DB, Supabase, old Render resources and local SQLite preserved
      untouched.
- [ ] No paid resources purchased; no production data import/password reset/
      deletion/deploy occurred without separate approval.
