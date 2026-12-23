"""PostgreSQL RLS regression tests through the least-privilege runtime role."""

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


def _prepare_migrated_database(database_url: str) -> None:
    from devhub.db import get_engine
    from devhub.orm import Base

    Base.metadata.drop_all(get_engine())
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["ENVIRONMENT"] = "test"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _provision_role(database_url: str) -> None:
    psql = shutil.which("psql")
    if psql is None:
        pytest.skip("psql is required for RLS role tests")
    result = subprocess.run(
        [psql, "-X", "-v", "ON_ERROR_STOP=1", "-f", str(SCRIPT), database_url],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _connect_as_app(database_url: str) -> psycopg.Connection:
    parts = urlsplit(database_url)
    return psycopg.connect(
        host=parts.hostname,
        port=parts.port or 5432,
        dbname=parts.path.lstrip("/"),
        user="devhub_app",
        autocommit=True,
    )


def _with_user(app: psycopg.Connection, user_id: int, callback):
    with app.transaction():
        app.execute(
            "SELECT set_config('app.current_user_id', %s, true)",
            (str(user_id),),
        )
        return callback()


def _collect_users(app: psycopg.Connection, user_id: int) -> set[int]:
    rows = _with_user(
        app,
        user_id,
        lambda: app.execute("SELECT id FROM public.users ORDER BY id").fetchall(),
    )
    return {row[0] for row in rows}


def test_rls_enforces_ownership_and_visibility(database_url):
    _prepare_migrated_database(database_url)
    _provision_role(database_url)

    with psycopg.connect(database_url, autocommit=True) as admin:
        def insert_user(username: str) -> int:
            return admin.execute(
                "INSERT INTO public.users (email, username, role, password_hash) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (f"{username}@test.com", username, "viewer", "scrypt-v1$synthetic"),
            ).fetchone()[0]

        alice = insert_user("alice")
        bob = insert_user("bob")
        charlie = insert_user("charlie")

        def insert_workspace(name: str, owner: int, private: bool) -> int:
            return admin.execute(
                "INSERT INTO public.workspaces (name, owner_id, is_private) "
                "VALUES (%s, %s, %s) RETURNING id",
                (name, owner, private),
            ).fetchone()[0]

        ws_alice_private = insert_workspace("Alice private", alice, True)
        ws_alice_public = insert_workspace("Alice public", alice, False)
        ws_bob_private = insert_workspace("Bob private", bob, True)

        def insert_project(
            name: str, workspace: int | None, owner: int | None, private: bool
        ) -> int:
            return admin.execute(
                "INSERT INTO public.projects (name, workspace_id, owner_id, is_private) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (name, workspace, owner, private),
            ).fetchone()[0]

        p_alice_private = insert_project("Alice private project", ws_alice_private, alice, True)
        p_alice_hidden_public = insert_project(
            "Alice hidden public project", ws_alice_private, alice, False
        )
        p_alice_public = insert_project("Alice public project", ws_alice_public, alice, False)
        p_bob_private = insert_project("Bob private project", ws_bob_private, bob, True)
        p_bob_cross = insert_project("Bob cross-workspace project", ws_alice_private, bob, True)

        def insert_task(title: str, project: int | None, owner: int) -> int:
            return admin.execute(
                "INSERT INTO public.tasks (title, project_id, owner_id) "
                "VALUES (%s, %s, %s) RETURNING id",
                (title, project, owner),
            ).fetchone()[0]

        t_alice_private = insert_task("Alice private task", p_alice_private, alice)
        t_alice_hidden = insert_task("Alice hidden task", p_alice_hidden_public, alice)
        t_alice_public = insert_task("Alice public task", p_alice_public, alice)
        t_bob_private = insert_task("Bob private task", p_bob_private, bob)
        t_bob_projectless = insert_task("Bob projectless task", None, bob)

        def insert_evaluation(name: str, owner: int | None) -> int:
            return admin.execute(
                "INSERT INTO public.evaluations (name, owner_id, actual_output, agent_name) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (name, owner, "output", "code-review"),
            ).fetchone()[0]

        e_alice = insert_evaluation("Alice evaluation", alice)
        e_bob = insert_evaluation("Bob evaluation", bob)
        e_legacy = insert_evaluation("Legacy unowned evaluation", None)

        def insert_run(name: str, owner: int | None, project: int | None) -> int:
            return admin.execute(
                "INSERT INTO public.agent_runs (name, owner_id, project_id) "
                "VALUES (%s, %s, %s) RETURNING id",
                (name, owner, project),
            ).fetchone()[0]

        r_alice = insert_run("Alice run", alice, p_alice_private)
        r_bob = insert_run("Bob run", bob, p_bob_private)
        r_bob_public = insert_run("Bob public project run", bob, p_alice_public)

        def insert_repo(name: str, owner: int | None, project: int | None) -> int:
            return admin.execute(
                "INSERT INTO public.github_repos (name, owner_id, project_id) "
                "VALUES (%s, %s, %s) RETURNING id",
                (name, owner, project),
            ).fetchone()[0]

        g_alice = insert_repo("alice-repo", alice, p_alice_private)
        g_bob = insert_repo("bob-repo", bob, p_bob_private)
        g_legacy = insert_repo("legacy-repo", None, None)

    with _connect_as_app(database_url) as app:
        # No identity means deny-by-default on every application table.
        for table in APP_TABLES:
            rows = app.execute(f'SELECT * FROM public."{table}"').fetchall()
            assert rows == [], (table, rows)

        def ids(query: str) -> set[int]:
            return {row[0] for row in app.execute(query).fetchall()}

        alice_workspaces = _with_user(
            app, alice, lambda: ids("SELECT id FROM public.workspaces")
        )
        alice_projects = _with_user(app, alice, lambda: ids("SELECT id FROM public.projects"))
        alice_tasks = _with_user(app, alice, lambda: ids("SELECT id FROM public.tasks"))
        alice_evals = _with_user(app, alice, lambda: ids("SELECT id FROM public.evaluations"))
        alice_runs = _with_user(app, alice, lambda: ids("SELECT id FROM public.agent_runs"))
        alice_repos = _with_user(app, alice, lambda: ids("SELECT id FROM public.github_repos"))
        assert _collect_users(app, alice) == {alice}
        assert alice_workspaces == {ws_alice_private, ws_alice_public}
        assert alice_projects == {
            p_alice_private,
            p_alice_hidden_public,
            p_alice_public,
            p_bob_cross,
        }
        assert alice_tasks == {t_alice_private, t_alice_hidden, t_alice_public}
        assert alice_evals == {e_alice}
        assert alice_runs == {r_alice, r_bob_public}
        assert alice_repos == {g_alice}

        bob_workspaces = _with_user(app, bob, lambda: ids("SELECT id FROM public.workspaces"))
        bob_projects = _with_user(app, bob, lambda: ids("SELECT id FROM public.projects"))
        bob_tasks = _with_user(app, bob, lambda: ids("SELECT id FROM public.tasks"))
        bob_evals = _with_user(app, bob, lambda: ids("SELECT id FROM public.evaluations"))
        bob_runs = _with_user(app, bob, lambda: ids("SELECT id FROM public.agent_runs"))
        bob_repos = _with_user(app, bob, lambda: ids("SELECT id FROM public.github_repos"))
        assert _collect_users(app, bob) == {bob}
        assert bob_workspaces == {ws_alice_public, ws_bob_private}
        assert bob_projects == {p_alice_public, p_bob_private, p_bob_cross}
        assert bob_tasks == {t_alice_public, t_bob_private, t_bob_projectless}
        assert bob_evals == {e_bob}
        assert bob_runs == {r_bob, r_bob_public}
        assert bob_repos == {g_bob}

        charlie_workspaces = _with_user(
            app, charlie, lambda: ids("SELECT id FROM public.workspaces")
        )
        charlie_projects = _with_user(
            app, charlie, lambda: ids("SELECT id FROM public.projects")
        )
        charlie_tasks = _with_user(app, charlie, lambda: ids("SELECT id FROM public.tasks"))
        charlie_evals = _with_user(
            app, charlie, lambda: ids("SELECT id FROM public.evaluations")
        )
        assert _collect_users(app, charlie) == {charlie}
        assert charlie_workspaces == {ws_alice_public}
        assert charlie_projects == {p_alice_public}
        assert charlie_tasks == {t_alice_public}
        assert charlie_evals == set()

        # Cross-user writes are rejected or affect zero rows.
        def alice_inserts_own() -> tuple[int, int, int, int]:
            workspace_id = app.execute(
                "INSERT INTO public.workspaces (name, owner_id, is_private) "
                "VALUES ('Alice new workspace', %s, true) RETURNING id",
                (alice,),
            ).fetchone()[0]
            project_id = app.execute(
                "INSERT INTO public.projects (name, workspace_id, owner_id, is_private) "
                "VALUES ('Alice new project', %s, %s, true) RETURNING id",
                (workspace_id, alice),
            ).fetchone()[0]
            task_id = app.execute(
                "INSERT INTO public.tasks (title, project_id, owner_id) "
                "VALUES ('Alice new task', %s, %s) RETURNING id",
                (project_id, alice),
            ).fetchone()[0]
            evaluation_id = app.execute(
                "INSERT INTO public.evaluations "
                "(name, owner_id, actual_output, agent_name) "
                "VALUES ('Alice new evaluation', %s, 'output', 'code-review') RETURNING id",
                (alice,),
            ).fetchone()[0]
            return workspace_id, project_id, task_id, evaluation_id

        inserted_workspace, inserted_project, inserted_task, inserted_eval = _with_user(
            app, alice, alice_inserts_own
        )
        assert all(
            isinstance(value, int)
            for value in (inserted_workspace, inserted_project, inserted_task, inserted_eval)
        )

        for statement, params in (
            (
                "INSERT INTO public.workspaces (name, owner_id, is_private) "
                "VALUES ('Spoof', %s, true)",
                (bob,),
            ),
            (
                "INSERT INTO public.projects (name, workspace_id, owner_id, is_private) "
                "VALUES ('Spoof', %s, %s, true)",
                (ws_bob_private, alice),
            ),
            (
                "INSERT INTO public.tasks (title, project_id, owner_id) "
                "VALUES ('Spoof', %s, %s)",
                (p_bob_private, alice),
            ),
            (
                "INSERT INTO public.evaluations "
                "(name, owner_id, actual_output, agent_name) "
                "VALUES ('Spoof', %s, 'output', 'code-review')",
                (bob,),
            ),
            (
                "INSERT INTO public.users (email, username, role, password_hash) "
                "VALUES ('spoof@test.com', 'spoof', 'owner', 'scrypt-v1$synthetic')",
                (),
            ),
        ):
            with pytest.raises(psycopg.Error) as exc_info:
                _with_user(app, alice, lambda: app.execute(statement, params))
            assert exc_info.value.sqlstate == "42501", (statement, exc_info.value)

        def attempt_cross_user_changes() -> tuple[int, int]:
            updated = app.execute(
                "UPDATE public.evaluations SET verdict = 'fail' WHERE id = %s",
                (e_bob,),
            ).rowcount
            deleted = app.execute(
                "DELETE FROM public.evaluations WHERE id = %s",
                (e_bob,),
            ).rowcount
            return updated, deleted

        assert _with_user(app, alice, attempt_cross_user_changes) == (0, 0)
        with psycopg.connect(database_url, autocommit=True) as admin:
            assert admin.execute(
                "SELECT verdict FROM public.evaluations WHERE id = %s", (e_bob,)
            ).fetchone()[0] == "needs_review"
            assert admin.execute(
                "SELECT count(*) FROM public.evaluations WHERE id = %s", (e_bob,)
            ).fetchone()[0] == 1
            # Legacy rows without ownership remain invisible to runtime users.
            assert admin.execute(
                "SELECT count(*) FROM public.evaluations WHERE id = %s", (e_legacy,)
            ).fetchone()[0] == 1
            assert admin.execute(
                "SELECT count(*) FROM public.github_repos WHERE id = %s", (g_legacy,)
            ).fetchone()[0] == 1

        # Transaction-local context does not leak into the next transaction.
        with app.transaction():
            app.execute("SELECT set_config('app.current_user_id', %s, true)", (str(alice),))
            assert app.execute("SELECT count(*) FROM public.workspaces").fetchone()[0] >= 2
        assert app.execute("SELECT count(*) FROM public.workspaces").fetchone()[0] == 0
