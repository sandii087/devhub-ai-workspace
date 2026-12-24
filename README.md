# DevHub AI

Developer collaboration workspace with deterministic agent tools: FastAPI
backend, Next.js frontend, SQLAlchemy database layer with PostgreSQL
(including row-level security) in production.

## Features

- Workspaces, projects, tasks, agent runs and evaluation records, scoped to
  their owners with application authorization plus forced PostgreSQL RLS
- Two authenticated, deterministic/rule-based endpoints: code review and
  heuristic evaluation. The other agent classes are in-code scaffolds only;
  LLM-backed agents are a separate milestone and no LLM provider is configured.
- JWT authentication with scrypt hashing (legacy PBKDF2 verification), RBAC,
  strict request validation and in-process rate limiting
- Health/readiness endpoints and a responsive Next.js UI

## Layout

```
devhub/                 canonical Python package
  config.py             fail-closed settings and secret/CORS/TLS/rate-limit validation
  db.py                 SQLAlchemy engine, pooling, transaction-local RLS identity
  orm.py                the seven-table data model
  database.py           ownership-scoped data access API
  security.py           scrypt hashing + legacy PBKDF2 verification
  auth.py               JWT auth and RBAC
  auth_routes.py        /api/auth/* with validation and rate limits
  rate_limit.py         in-process sliding-window limiter
  schemas.py            strict request models
  main.py               FastAPI app
migrations/             Alembic chain: 0001_current_app, 0002_security_hardening
scripts/                importer, least-privilege role SQL, staging E2E verifier
tests/                  backend (pytest) and frontend (vitest) tests
docs/                   deployment and migration runbooks
main.py                 root ASGI shim for `uvicorn main:app`
```

## Local development

```bash
pip install -e '.[test]'
cp .env.example .env
set -a; source .env; set +a   # load locally; never commit .env
alembic upgrade head
uvicorn main:app --reload
```

Without `DATABASE_URL` the backend falls back to SQLite (`DEVHUB_DB_PATH`) for
local development. Production and staging refuse to start without PostgreSQL,
a strong `SECRET_KEY`, explicit `CORS_ORIGINS`, and remote TLS (no default JWT
secret fallback).

Frontend:

```bash
npm ci
npm run dev
```

## Tests

```bash
# Backend: starts an isolated temporary PostgreSQL cluster
python3 -m pytest -q

# Frontend
npm test
npm run typecheck
npm run lint
npm run build

# Staging synthetic E2E against a staging-mode API server (never production)
python3 scripts/verify_staging_e2e.py \
  --base-url http://127.0.0.1:8765 --origin https://<staging-project>.vercel.app
```

## Documentation

- [Deployment](docs/DEPLOYMENT.md)
- [SQLite to PostgreSQL migration](docs/MIGRATION.md)
- [Backup, cutover, verification and rollback runbook](docs/CUTOVER_RUNBOOK.md)
- [PostgreSQL security: least-privilege role and RLS](docs/POSTGRES_SECURITY.md)
- [Staging configuration (Render + Vercel)](docs/STAGING.md)
- [Migration readiness report](docs/READINESS_REPORT.md)
- [Legacy Singapore database](docs/LEGACY_DATABASE.md)

## Safety

Migration tooling refuses to touch the legacy 22-table DevHub database
(`0004_profile`). Cloud databases are never modified by tests or local scripts.
Staging and production fail closed: both require PostgreSQL, a strong
non-default `SECRET_KEY`, explicit HTTPS CORS origins and remote TLS; hosted
platforms without `ENVIRONMENT` are treated as production. Code review and
evaluation are deterministic and rule-based; LLM integration is a separate
milestone. Production cutover completed on 2026-12-24 (PR #1 merged; production
live on Neon Ohio with forced RLS). The approved clean-start strategy does not
import local SQLite data. The legacy Singapore database is preserved untouched;
the old Supabase project was audited dependency-free and kept pending a
separate export/deletion approval.
