# DevHub AI

AI-powered developer collaboration workspace: FastAPI backend, Next.js
frontend, SQLAlchemy database layer with PostgreSQL in production.

## Features

- Workspaces, projects, tasks, agent runs and evaluation records
- Seven AI agents (code review, debugging, QA, documentation, planning,
  evaluation, repository analysis)
- JWT authentication with role-based permissions
- Health/readiness endpoints and a responsive Next.js UI

## Layout

```
devhub/                 canonical Python package
  config.py             environment settings (fails closed in production)
  db.py                 SQLAlchemy engine, pooling and sessions
  orm.py                the seven-table data model
  database.py           data access API
  security.py           scrypt hashing + legacy PBKDF2 verification
  auth.py               JWT auth and RBAC
  auth_routes.py        /api/auth/*
  main.py               FastAPI app
migrations/             Alembic migration chain (0001_current_app)
scripts/                SQLite -> PostgreSQL importer
tests/                  backend (pytest) and frontend (vitest) tests
docs/                   deployment and migration runbooks
main.py                 root ASGI shim for `uvicorn main:app`
```

## Local development

```bash
pip install -e '.[test]'
cp .env.example .env
alembic upgrade head
uvicorn main:app --reload
```

Without `DATABASE_URL` the backend falls back to SQLite (`DEVHUB_DB_PATH`) for
local development. Production refuses to start without PostgreSQL.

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
npm run build
```

## Documentation

- [Deployment](docs/DEPLOYMENT.md)
- [SQLite to PostgreSQL migration](docs/MIGRATION.md)
- [Backup, cutover, verification and rollback runbook](docs/CUTOVER_RUNBOOK.md)
- [PostgreSQL security: least-privilege role and RLS evaluation](docs/POSTGRES_SECURITY.md)
- [Staging configuration (Render + Vercel)](docs/STAGING.md)
- [Migration readiness report](docs/READINESS_REPORT.md)
- [Legacy Singapore database](docs/LEGACY_DATABASE.md)

## Safety

Migration tooling refuses to touch the legacy 22-table DevHub database
(`0004_profile`). Cloud databases are never modified by tests or local scripts.
Staging and production fail closed: both require PostgreSQL and a non-default
`SECRET_KEY`, and production cutover requires separate approval.
