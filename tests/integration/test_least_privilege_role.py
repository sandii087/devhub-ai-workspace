"""Validate the least-privilege PostgreSQL application role on a throwaway cluster."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "postgres_least_privilege.sql"
APP_TABLES = (
    "users",
    "workspaces",
    "projects",
    "tasks",
    "agent_runs",
    "evaluations",
    "github_repos",
)


def _alembic(database_url: str, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["ENVIRONMENT"] = "test"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def _psql_script(
    database_url: str, role: str | None = None
) -> subprocess.CompletedProcess:
    psql = shutil.which("psql")
    if psql is None:
        pytest.skip("psql is required for least-privilege role tests")
    command = [psql, "-X", "-v", "ON_ERROR_STOP=1"]
    if role is not None:
        command.extend(["-v", f"app_role={role}"])
    command.extend(["-f", str(SCRIPT), database_url])
    return subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def _prepare_migrated_database(database_url: str) -> None:
    from devhub.db import get_engine
    from devhub.orm import Base

    Base.metadata.drop_all(get_engine())
    result = _alembic(database_url, "upgrade", "head")
    assert result.returncode == 0, result.stdout + result.stderr


def _connect_as_app(database_url: str, user: str = "devhub_app") -> psycopg.Connection:
    parts = urlsplit(database_url)
    return psycopg.connect(
        host=parts.hostname,
        port=parts.port or 5432,
        dbname=parts.path.lstrip("/"),
        user=user,
        autocommit=True,
    )


def test_least_privilege_role_grants_and_denials(database_url):
    _prepare_migrated_database(database_url)

    first = _psql_script(database_url)
    assert first.returncode == 0, first.stdout + first.stderr
    # The script must be safe to re-run after future migrations.
    second = _psql_script(database_url)
    assert second.returncode == 0, second.stdout + second.stderr

    with psycopg.connect(database_url, autocommit=True) as admin:
        attributes = admin.execute(
            "SELECT rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin, "
            "rolreplication, rolbypassrls FROM pg_roles WHERE rolname = 'devhub_app'"
        ).fetchone()
        assert attributes == (False, False, False, False, True, False, False)

        assert admin.execute(
            "SELECT has_database_privilege('devhub_app', current_database(), 'CONNECT')"
        ).fetchone()[0] is True
        assert admin.execute(
            "SELECT has_database_privilege('devhub_app', current_database(), 'CREATE')"
        ).fetchone()[0] is False
        assert admin.execute(
            "SELECT has_schema_privilege('devhub_app', 'public', 'USAGE')"
        ).fetchone()[0] is True
        assert admin.execute(
            "SELECT has_schema_privilege('devhub_app', 'public', 'CREATE')"
        ).fetchone()[0] is False
        for table in APP_TABLES:
            expected = ("SELECT", "INSERT", "DELETE") if table == "users" else (
                "SELECT",
                "INSERT",
                "UPDATE",
                "DELETE",
            )
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                assert admin.execute(
                    "SELECT has_table_privilege('devhub_app', %s, %s)",
                    (f"public.{table}", privilege),
                ).fetchone()[0] is (privilege in expected), (table, privilege)
            for privilege in ("TRUNCATE", "REFERENCES", "TRIGGER"):
                assert admin.execute(
                    "SELECT has_table_privilege('devhub_app', %s, %s)",
                    (f"public.{table}", privilege),
                ).fetchone()[0] is False
        assert admin.execute(
            "SELECT has_column_privilege('devhub_app', 'public.users', 'password_hash', 'UPDATE')"
        ).fetchone()[0] is True
        for column in ("role", "id", "username", "email", "is_active", "disabled"):
            assert admin.execute(
                "SELECT has_column_privilege('devhub_app', 'public.users', %s, 'UPDATE')",
                (column,),
            ).fetchone()[0] is False, column
        assert admin.execute(
            "SELECT has_table_privilege('devhub_app', 'public.alembic_version', 'SELECT')"
        ).fetchone()[0] is False
        assert admin.execute(
            "SELECT has_sequence_privilege('devhub_app', "
            "pg_get_serial_sequence('public.users', 'id'), 'USAGE')"
        ).fetchone()[0] is True
        assert admin.execute(
            "SELECT has_sequence_privilege('devhub_app', "
            "pg_get_serial_sequence('public.users', 'id'), 'UPDATE')"
        ).fetchone()[0] is False

        rls = admin.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relnamespace = 'public'::regnamespace AND relname = ANY(%s) "
            "ORDER BY relname",
            (list(APP_TABLES),),
        ).fetchall()
        assert len(rls) == len(APP_TABLES)
        assert all(enabled is True and forced is True for _, enabled, forced in rls)

        for function in ("current_app_user_id", "current_app_username"):
            assert admin.execute(
                "SELECT has_function_privilege('devhub_app', %s, 'EXECUTE')",
                (f"public.{function}()",),
            ).fetchone()[0] is True
            assert admin.execute(
                "SELECT EXISTS ("
                "  SELECT 1 FROM pg_proc p, "
                "  aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) acl "
                "  WHERE p.oid = %s::regprocedure "
                "    AND acl.grantee = 0 AND acl.privilege_type = 'EXECUTE'"
                ")",
                (f"public.{function}()",),
            ).fetchone()[0] is False

    with _connect_as_app(database_url) as app:
        # RLS is deny-by-default without a transaction-local identity.
        for table in APP_TABLES:
            assert app.execute(f'SELECT * FROM public."{table}"').fetchall() == []

        with app.transaction():
            app.execute("SELECT set_config('app.auth_username', %s, true)", ("approle",))
            user_id = app.execute(
                "INSERT INTO public.users (email, username, role, password_hash) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                ("app-role@test.com", "approle", "viewer", "scrypt-v1$synthetic"),
            ).fetchone()[0]
            # The runtime role may only rehash passwords, never elevate roles.
            app.execute(
                "UPDATE public.users SET password_hash = %s WHERE id = %s",
                ("scrypt-v1$rehashed", user_id),
            )
            assert app.execute(
                "SELECT password_hash FROM public.users WHERE id = %s", (user_id,)
            ).fetchone()[0] == "scrypt-v1$rehashed"
            with pytest.raises(psycopg.Error) as exc_info:
                with app.transaction():
                    app.execute(
                        "UPDATE public.users SET role = %s WHERE id = %s", ("admin", user_id)
                    )
            assert exc_info.value.sqlstate == "42501"
            app.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))
            app.execute("DELETE FROM public.users WHERE id = %s", (user_id,))

        # Registration cannot spoof another account's username or role.
        for username, role in (("approle", "admin"), ("someone-else", "viewer")):
            with pytest.raises(psycopg.Error) as exc_info:
                with app.transaction():
                    app.execute(
                        "SELECT set_config('app.auth_username', %s, true)", ("approle",)
                    )
                    app.execute(
                        "INSERT INTO public.users (email, username, role, password_hash) "
                        "VALUES (%s, %s, %s, %s)",
                        (f"{username}@test.com", username, role, "scrypt-v1$synthetic"),
                    )
            assert exc_info.value.sqlstate == "42501", (username, role, exc_info.value)

        denied = [
            "SELECT * FROM public.alembic_version",
            "CREATE TABLE public.should_fail (id integer)",
            "ALTER TABLE public.users ADD COLUMN should_fail text",
            "TRUNCATE TABLE public.users",
            "DROP TABLE public.users",
            "SELECT setval(pg_get_serial_sequence('public.users', 'id'), 999)",
            "CREATE ROLE should_fail",
            "UPDATE public.users SET role = 'admin'",
            "INSERT INTO public.users (email, username, role, password_hash) "
            "VALUES ('nosession@test.com', 'nosession', 'viewer', 'scrypt-v1$synthetic')",
        ]
        for statement in denied:
            with pytest.raises(psycopg.Error) as exc_info:
                app.execute(statement)
            assert exc_info.value.sqlstate == "42501", (statement, exc_info.value)


def test_role_script_supports_custom_role_name(database_url):
    _prepare_migrated_database(database_url)

    result = _psql_script(database_url, role="devhub_app_staging")
    assert result.returncode == 0, result.stdout + result.stderr

    with psycopg.connect(database_url, autocommit=True) as admin:
        attributes = admin.execute(
            "SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls "
            "FROM pg_roles WHERE rolname = 'devhub_app_staging'"
        ).fetchone()
        assert attributes == (False, False, False, False)
        assert admin.execute(
            "SELECT has_table_privilege('devhub_app_staging', 'public.users', 'SELECT')"
        ).fetchone()[0] is True
        assert admin.execute(
            "SELECT has_table_privilege('devhub_app_staging', 'public.alembic_version', 'SELECT')"
        ).fetchone()[0] is False

    with _connect_as_app(database_url, user="devhub_app_staging") as app:
        app.execute("SELECT * FROM public.users").fetchall()
        with pytest.raises(psycopg.Error) as exc_info:
            app.execute("CREATE TABLE public.should_fail (id integer)")
        assert exc_info.value.sqlstate == "42501"


def test_role_script_refuses_privileged_existing_role(database_url):
    _prepare_migrated_database(database_url)
    role = "devhub_app_privileged"
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute("DROP ROLE IF EXISTS devhub_app_privileged")
        admin.execute("CREATE ROLE devhub_app_privileged LOGIN CREATEDB")
    try:
        result = _psql_script(database_url, role=role)
        assert result.returncode != 0
        assert "privileged attributes" in (result.stdout + result.stderr)
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute("DROP ROLE IF EXISTS devhub_app_privileged")


def test_role_script_refuses_legacy_schema(database_url):
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("CREATE TABLE organizations (id integer PRIMARY KEY)")

    result = _psql_script(database_url)
    assert result.returncode != 0
    assert "legacy 22-table" in (result.stdout + result.stderr)
