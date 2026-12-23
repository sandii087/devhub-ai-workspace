-- Provision the least-privilege PostgreSQL runtime role for DevHub AI.
--
-- Run this against the current seven-table database, as the database owner or
-- a migration/admin role that is allowed to create/alter roles.  It is
-- idempotent and refuses the legacy 22-table DevHub schema.
--
-- The role password is deliberately NOT in this file.  Set it separately from
-- a secret store or interactively (for example with psql's \password command).
-- Use a plain postgresql:// owner/migration URL with psql:
--
--   psql "$MIGRATION_DATABASE_URL" -f scripts/postgres_least_privilege.sql
--   psql "$MIGRATION_DATABASE_URL" -c '\password devhub_app'
--
-- The runtime application uses devhub_app.  Schema migrations and the SQLite
-- importer (which calls setval) must use the owner/migration credential.

\set ON_ERROR_STOP on

BEGIN;

DO $$
DECLARE
    required text[] := ARRAY[
        'users',
        'workspaces',
        'projects',
        'tasks',
        'agent_runs',
        'evaluations',
        'github_repos'
    ];
    missing text[];
BEGIN
    IF to_regclass('public.organizations') IS NOT NULL THEN
        RAISE EXCEPTION
            'Refusing to provision the legacy 22-table DevHub database; it must stay untouched';
    END IF;

    SELECT array_agg(name) INTO missing
    FROM unnest(required) AS name
    WHERE to_regclass(format('public.%I', name)) IS NULL;

    IF missing IS NOT NULL THEN
        RAISE EXCEPTION
            'Target schema is not migrated; run alembic upgrade head first. Missing: %',
            array_to_string(missing, ', ');
    END IF;
END
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'devhub_app') THEN
        CREATE ROLE devhub_app LOGIN
            NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
    ELSE
        ALTER ROLE devhub_app WITH LOGIN
            NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
END
$$;

ALTER ROLE devhub_app SET search_path = public, pg_catalog;

-- Database: connect only.  Remove any previous grants first so re-running the
-- script is idempotent and cannot leave CREATE/TEMP grants behind.
SELECT format('REVOKE ALL ON DATABASE %I FROM devhub_app', current_database()) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO devhub_app', current_database()) \gexec

-- Schema: usage only; no CREATE for the app role or PUBLIC (PG 15+ default).
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM devhub_app;
GRANT USAGE ON SCHEMA public TO devhub_app;

-- Current application tables: DML only.  No TRUNCATE, REFERENCES, TRIGGER,
-- DDL, or access to alembic_version.  Future migrations must explicitly grant
-- access if they add tables; access is intentionally not auto-granted.
REVOKE ALL ON TABLE
    public.users,
    public.workspaces,
    public.projects,
    public.tasks,
    public.agent_runs,
    public.evaluations,
    public.github_repos
FROM devhub_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.users,
    public.workspaces,
    public.projects,
    public.tasks,
    public.agent_runs,
    public.evaluations,
    public.github_repos
TO devhub_app;

-- Sequences: USAGE and SELECT for nextval/currval.  No UPDATE, which is what
-- setval() requires; imports and sequence resets use the owner/migration role.
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM devhub_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO devhub_app;

COMMIT;
