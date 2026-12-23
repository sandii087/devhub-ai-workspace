-- Provision the least-privilege PostgreSQL runtime role for DevHub AI.
--
-- Run this against the current seven-table database, as the database owner or
-- a migration/admin role that is allowed to create/alter roles.  It is
-- idempotent and refuses the legacy 22-table DevHub schema.
--
-- The role password is deliberately NOT in this file.  Set it separately from
-- a secret store or interactively (for example with psql's \password command).
-- Use a plain postgresql:// owner/migration URL with psql. The role name
-- defaults to devhub_app and can be overridden for isolated staging:
--
--   psql "$MIGRATION_DATABASE_URL" -v app_role=devhub_app \
--     -f scripts/postgres_least_privilege.sql
--   psql "$MIGRATION_DATABASE_URL"   -- then interactively: \password devhub_app
--
--   psql "$STAGING_MIGRATION_DATABASE_URL" -v app_role=devhub_app_staging \
--     -f scripts/postgres_least_privilege.sql
--
-- The runtime application uses the provisioned role.  Schema migrations and
-- the SQLite importer (which calls setval) must use the owner/migration
-- credential.

\set ON_ERROR_STOP on
\if :{?app_role}
\else
\set app_role devhub_app
\endif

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
    unprotected text[];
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

    IF to_regprocedure('public.current_app_user_id()') IS NULL
       OR to_regprocedure('public.current_app_username()') IS NULL THEN
        RAISE EXCEPTION
            'Target schema is missing RLS helper functions; run alembic upgrade head first';
    END IF;

    SELECT array_agg(c.relname) INTO unprotected
    FROM pg_class c
    WHERE c.relnamespace = 'public'::regnamespace
      AND c.relkind = 'r'
      AND c.relname = ANY(required)
      AND (NOT c.relrowsecurity OR NOT c.relforcerowsecurity);

    IF unprotected IS NOT NULL THEN
        RAISE EXCEPTION
            'Row-level security is not enabled and forced on: %; run alembic upgrade head first',
            array_to_string(unprotected, ', ');
    END IF;
END
$$;

SELECT set_config('devhub.app_role', :'app_role', true) \gset

SELECT format(
    'CREATE ROLE %I LOGIN '
    'NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT',
    :'app_role'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_role')
\gexec

-- PostgreSQL restricts SUPERUSER/BYPASSRLS clauses in ALTER ROLE to
-- superusers. A Neon project owner is a non-superuser with CREATEROLE, so
-- verify existing roles rather than attempting to rewrite those attributes.
DO $$
DECLARE
    role_name text := current_setting('devhub.app_role');
    attrs record;
BEGIN
    SELECT * INTO attrs FROM pg_roles WHERE rolname = role_name;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Role % was not created', role_name;
    END IF;
    IF attrs.rolsuper OR attrs.rolcreatedb OR attrs.rolcreaterole
       OR attrs.rolreplication OR attrs.rolbypassrls THEN
        RAISE EXCEPTION
            'Existing role % has privileged attributes; refusing to use it. '
            'Recreate it as a least-privilege LOGIN NOINHERIT role first.',
            role_name;
    END IF;
    IF NOT attrs.rolcanlogin OR attrs.rolinherit THEN
        RAISE EXCEPTION
            'Existing role % must be LOGIN NOINHERIT; refusing to alter it implicitly.',
            role_name;
    END IF;
END
$$;

SELECT format('ALTER ROLE %I SET search_path = public, pg_catalog', :'app_role') \gexec

-- Database: connect only.  Remove any previous grants first so re-running the
-- script is idempotent and cannot leave CREATE/TEMP grants behind.
SELECT format(
    'REVOKE ALL ON DATABASE %I FROM %I', current_database(), :'app_role'
) \gexec
SELECT format(
    'GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'app_role'
) \gexec

-- Schema: usage only; no CREATE for the app role or PUBLIC (PG 15+ default).
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM :"app_role";
GRANT USAGE ON SCHEMA public TO :"app_role";

-- Current application tables: DML only.  No TRUNCATE, REFERENCES, TRIGGER,
-- DDL, or access to alembic_version.  Future migrations must explicitly grant
-- access if they add tables; access is intentionally not auto-granted.
-- users has column-level UPDATE only on password_hash so the runtime role
-- cannot promote accounts or rewrite ownership fields even if compromised.
REVOKE ALL ON TABLE
    public.users,
    public.workspaces,
    public.projects,
    public.tasks,
    public.agent_runs,
    public.evaluations,
    public.github_repos
FROM :"app_role";
REVOKE UPDATE (password_hash) ON TABLE public.users FROM :"app_role";

GRANT SELECT, INSERT, DELETE ON TABLE public.users TO :"app_role";
GRANT UPDATE (password_hash) ON TABLE public.users TO :"app_role";
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.workspaces,
    public.projects,
    public.tasks,
    public.agent_runs,
    public.evaluations,
    public.github_repos
TO :"app_role";

-- RLS helper functions are owned by the migration role and must only be
-- executable by the runtime role (and owner/administrator roles).
REVOKE ALL ON FUNCTION public.current_app_user_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.current_app_username() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.current_app_user_id() TO :"app_role";
GRANT EXECUTE ON FUNCTION public.current_app_username() TO :"app_role";

-- Sequences: USAGE and SELECT for nextval/currval.  No UPDATE, which is what
-- setval() requires; imports and sequence resets use the owner/migration role.
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM :"app_role";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO :"app_role";

COMMIT;
