# Deployment

DevHub AI runs as a FastAPI backend plus a Next.js frontend. PostgreSQL is the
only supported production database; SQLite is a local-development fallback.

## Required configuration

| Variable | Production | Notes |
|---|---|---|
| `DATABASE_URL` | **required** | `postgresql+psycopg://...`; plain `postgresql://` and `postgres://` are normalized automatically. |
| `SECRET_KEY` | **required** | Long random value; the built-in default is rejected in production. |
| `ENVIRONMENT` | **required** | Set to `production`. |
| `PBKDF2_SALT` | until all users upgrade | Must match the salt used by the old SQLite hashes (`devhub-salt` unless changed). Keep it stable. |
| `DB_SSL_MODE` | recommended | `require`, `verify-ca` or `verify-full`. A remote host defaults to `require` in production. |
| `DB_SSL_ROOT_CERT` | for `verify-*` | Path to the CA bundle. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE` | optional | Defaults: 5, 10, 30, 1800. |
| `CORS_ORIGINS` | optional | Comma-separated; defaults to the Vercel/local origins. |
| `DEVHUB_DB_PATH` | development only | SQLite fallback when `DATABASE_URL` is unset outside production. |

The process **fails closed**: in production it refuses to start without
`DATABASE_URL` or with a SQLite URL, and refuses a default `SECRET_KEY`.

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
# Apply all migrations (uses DATABASE_URL or -x dburl=...)
alembic upgrade head

# Inspect
alembic current
alembic history

# Roll back the initial migration (development only; drops the seven tables)
alembic downgrade base
```

`migrations/env.py` refuses to run against the legacy 22-table DevHub schema
(identified by an `organizations` table or an unknown `alembic_version` such as
`0004_profile`). Never set `ALLOW_LEGACY_DATABASE=1` for that database.

## Data import from SQLite

See [MIGRATION.md](MIGRATION.md). Always dry-run first:

```bash
python scripts/migrate_sqlite_to_postgres.py --sqlite-path ./devhub.db --dry-run
```

## Backend deployment (Render)

- Build: `pip install -e .`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Set the environment variables above in the service dashboard (never in git).
- Run `alembic upgrade head` as a release/pre-deploy step, not on every request.
- Health checks: `/health` (liveness) and `/health/ready` (database readiness).

## Frontend deployment (Vercel)

- `NEXT_PUBLIC_API_URL` must point at the backend.
- Build: `npm run build`; tests: `npm test`; type check: `npm run typecheck`.

## Backups and restore

```bash
# PostgreSQL logical backup
pg_dump --no-owner --no-privileges "$DATABASE_URL" > devhub-$(date +%F).sql

# Restore into a fresh database
psql "$RESTORE_DATABASE_URL" < devhub-2026-12-23.sql
```

Take a backup before every migration or data import. SQLite snapshots must be
taken with `.backup` (or `VACUUM INTO`), not by copying an open database file.

## Rollback

1. Stop the backend or route traffic away.
2. Restore the pre-change PostgreSQL backup (`psql`), **or** run
   `alembic downgrade base` for the initial migration in a non-production
   environment.
3. Redeploy the previous application revision.
4. Keep the SQLite source untouched until the cutover has been verified.

The legacy Neon Singapore database is never part of this rollback path and must
remain unmodified.

## Cutover checklist

- [ ] SQLite snapshot created, integrity-checked and hashed.
- [ ] JSON archive written with mode `0600`.
- [ ] Dry run reports `verification: OK`.
- [ ] PostgreSQL backup taken.
- [ ] `alembic upgrade head` applied to the target.
- [ ] Import verified (row counts, IDs, password hashes preserved).
- [ ] `/health/ready` returns 200 with the new `DATABASE_URL`.
- [ ] Login tested with a real legacy user (hash upgrades to scrypt).
- [ ] Frontend smoke test: login, workspace create, code review, evaluation.
- [ ] Rollback plan and previous revision recorded.
