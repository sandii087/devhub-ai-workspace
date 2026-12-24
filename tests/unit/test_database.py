"""Unit tests for DevHub AI database operations (PostgreSQL)."""

from __future__ import annotations

import pytest


def test_full_crud_cycle(database_url):
    from devhub.database import (
        create_project,
        create_task,
        create_user,
        create_workspace,
        get_projects,
        get_tasks,
        get_workspaces,
        init_db,
    )

    init_db()
    user = create_user("crud@test.com", "cruduser", "crudpass", "developer")
    assert user["username"] == "cruduser"
    assert user["role"] == "developer"

    workspace = create_workspace("CRUD Test", "Testing CRUD", user["id"])
    assert workspace["name"] == "CRUD Test"
    assert workspace["is_private"] is True

    project = create_project("CRUD Project", "Project for CRUD", workspace["id"], user["id"])
    assert project["name"] == "CRUD Project"

    task = create_task(
        "CRUD Task",
        "Testing CRUD operations",
        project["id"],
        user["id"],
        status="todo",
        priority="high",
    )
    assert task["title"] == "CRUD Task"
    assert task["status"] == "todo"
    assert task["priority"] == "high"

    workspace_list = get_workspaces(user["id"])
    assert [item["name"] for item in workspace_list] == ["CRUD Test"]

    project_list = get_projects(workspace_id=workspace["id"])
    assert [item["name"] for item in project_list] == ["CRUD Project"]

    task_list = get_tasks(project_id=project["id"])
    assert [item["title"] for item in task_list] == ["CRUD Task"]
    assert task_list[0]["created_at"] is not None


def test_agent_run_lifecycle(database_url):
    from devhub.database import create_agent_run, update_agent_run

    run = create_agent_run("Test Review", project_id=None, agent_type="code_review")
    assert run["status"] == "pending"

    updated = update_agent_run(run["id"], "completed", "All good", None)
    assert updated == {
        "id": run["id"],
        "status": "completed",
        "output": "All good",
        "error": None,
    }


def test_update_agent_run_is_parameterized(database_url):
    from devhub.database import create_agent_run, update_agent_run
    from devhub.db import session_scope
    from devhub.orm import AgentRun

    run = create_agent_run("Injection check", agent_type="general")
    hostile_status = "running', output='hacked"
    update_agent_run(run["id"], hostile_status, "original")

    with session_scope() as session:
        stored = session.get(AgentRun, run["id"])
        assert stored.status == hostile_status
        assert stored.output == "original"


def test_evaluation_lifecycle(database_url):
    from devhub.database import create_evaluation, get_evaluations

    record = create_evaluation(
        "Test Evaluation",
        "Test prompt",
        "Expected output",
        "Actual output",
        verdict="pass",
        agent_name="TestAgent",
    )
    assert record["verdict"] == "pass"

    evaluations = get_evaluations(agent_name="TestAgent")
    assert len(evaluations) == 1
    assert evaluations[0]["name"] == "Test Evaluation"
    assert get_evaluations(verdict="pass")
    assert get_evaluations(verdict="fail") == []


def test_duplicate_user_raises_value_error(database_url):
    from devhub.database import create_user

    create_user("dupe@test.com", "dupe", "password1")
    with pytest.raises(ValueError, match="already exists"):
        create_user("dupe@test.com", "dupe2", "password2")
    with pytest.raises(ValueError, match="already exists"):
        create_user("other@test.com", "dupe", "password2")


def test_upsert_github_repo_returns_correct_columns(database_url):
    from devhub.database import create_project, create_user, create_workspace, upsert_github_repo

    user = create_user("repo@test.com", "repouser", "password1")
    workspace = create_workspace("Repo WS", "", user["id"])
    project = create_project("Repo Project", "", workspace["id"], user["id"])

    created = upsert_github_repo(
        name="devhub",
        full_name="sandii087/devhub",
        description="demo",
        private=False,
        html_url="https://github.com/sandii087/devhub",
        clone_url="https://github.com/sandii087/devhub.git",
        language="Python",
        stars=7,
        fork_count=3,
        project_id=project["id"],
    )
    assert created["language"] == "Python"
    assert created["stars"] == 7
    assert created["fork_count"] == 3
    assert created["project_id"] == project["id"]

    updated = upsert_github_repo(
        name="devhub-renamed",
        full_name="sandii087/devhub",
        description="updated",
        private=True,
        html_url="https://github.com/sandii087/devhub",
        clone_url="https://github.com/sandii087/devhub.git",
        language="TypeScript",
        stars=9,
        fork_count=4,
        project_id=project["id"],
    )
    assert updated["id"] == created["id"]
    assert updated["name"] == "devhub-renamed"
    assert updated["language"] == "TypeScript"
    assert updated["stars"] == 9
    assert updated["private"] is True


def test_workspace_visibility_isolation(database_url):
    from devhub.database import create_user, create_workspace, get_workspaces

    alice = create_user("alice@test.com", "alice", "password1")
    bob = create_user("bob@test.com", "bob", "password1")

    private_ws = create_workspace("Alice private", "", alice["id"], is_private=True)
    public_ws = create_workspace("Alice public", "", alice["id"], is_private=False)

    alice_ids = {item["id"] for item in get_workspaces(alice["id"])}
    bob_ids = {item["id"] for item in get_workspaces(bob["id"])}
    assert {private_ws["id"], public_ws["id"]} <= alice_ids
    assert public_ws["id"] in bob_ids
    assert private_ws["id"] not in bob_ids


def test_project_and_task_visibility_isolation(database_url):
    from devhub.database import (
        create_project,
        create_task,
        create_user,
        create_workspace,
        get_projects,
        get_tasks,
    )

    alice = create_user("alice2@test.com", "alice2", "password1")
    bob = create_user("bob2@test.com", "bob2", "password1")
    charlie = create_user("charlie2@test.com", "charlie2", "password1")
    alice_private_ws = create_workspace("Alice private WS", "", alice["id"], is_private=True)
    alice_public_ws = create_workspace("Alice public WS", "", alice["id"], is_private=False)
    bob_ws = create_workspace("Bob private WS", "", bob["id"], is_private=True)

    alice_private_project = create_project(
        "Alice private project", "", alice_private_ws["id"], alice["id"], is_private=True
    )
    # A public project inside a private workspace must stay hidden from
    # unrelated users along with the private workspace's tasks.
    alice_hidden_public_project = create_project(
        "Alice misplaced public project",
        "",
        alice_private_ws["id"],
        alice["id"],
        is_private=False,
    )
    alice_public_project = create_project(
        "Alice public project", "", alice_public_ws["id"], alice["id"], is_private=False
    )
    bob_project = create_project(
        "Bob private project", "", bob_ws["id"], bob["id"], is_private=True
    )

    alice_private_task = create_task(
        "Alice private task", "", alice_private_project["id"], alice["id"]
    )
    alice_hidden_task = create_task(
        "Alice hidden task", "", alice_hidden_public_project["id"], alice["id"]
    )
    alice_public_task = create_task(
        "Alice public task", "", alice_public_project["id"], alice["id"]
    )
    bob_task = create_task("Bob task", "", bob_project["id"], bob["id"])

    alice_projects = {item["id"] for item in get_projects(user_id=alice["id"])}
    bob_projects = {item["id"] for item in get_projects(user_id=bob["id"])}
    charlie_projects = {item["id"] for item in get_projects(user_id=charlie["id"])}
    assert alice_projects == {
        alice_private_project["id"],
        alice_hidden_public_project["id"],
        alice_public_project["id"],
    }
    assert bob_projects == {bob_project["id"], alice_public_project["id"]}
    assert alice_public_project["id"] in charlie_projects
    assert alice_private_project["id"] not in charlie_projects
    assert alice_hidden_public_project["id"] not in charlie_projects
    assert get_projects(workspace_id=alice_private_ws["id"], user_id=bob["id"]) == []
    assert get_projects(workspace_id=alice_private_ws["id"], user_id=charlie["id"]) == []

    alice_task_ids = {task["id"] for task in get_tasks(user_id=alice["id"])}
    bob_task_ids = {task["id"] for task in get_tasks(user_id=bob["id"])}
    charlie_task_ids = {task["id"] for task in get_tasks(user_id=charlie["id"])}
    assert alice_task_ids == {
        alice_private_task["id"],
        alice_hidden_task["id"],
        alice_public_task["id"],
    }
    assert bob_task_ids == {bob_task["id"], alice_public_task["id"]}
    assert charlie_task_ids == {alice_public_task["id"]}


def test_cross_workspace_project_creation_denied(database_url):
    from devhub.database import create_project, create_user, create_workspace

    alice = create_user("ownerws@test.com", "ownerws", "password1")
    bob = create_user("intruderws@test.com", "intruderws", "password1")
    workspace = create_workspace("Alice workspace", "", alice["id"], is_private=True)
    public_workspace = create_workspace("Alice public workspace", "", alice["id"], is_private=False)

    with pytest.raises(ValueError, match="Not authorized"):
        create_project("Intruder", "", workspace["id"], bob["id"])
    with pytest.raises(ValueError, match="Not authorized"):
        create_project("Intruder public", "", public_workspace["id"], bob["id"])

    created = create_project("Alice project", "", workspace["id"], alice["id"])
    with pytest.raises(ValueError, match="Not authorized"):
        from devhub.database import create_task

        create_task("Intruder task", "", created["id"], bob["id"])


def test_get_workspace_and_project_are_scoped(database_url):
    from devhub.database import (
        create_project,
        create_user,
        create_workspace,
        get_project,
        get_workspace,
    )

    alice = create_user("scopealice@test.com", "scopealice", "password1")
    bob = create_user("scopebob@test.com", "scopebob", "password1")
    private_ws = create_workspace("Private", "", alice["id"], is_private=True)
    public_ws = create_workspace("Public", "", alice["id"], is_private=False)
    private_project = create_project("Private project", "", private_ws["id"], alice["id"], is_private=True)
    public_project = create_project("Public project", "", public_ws["id"], alice["id"], is_private=False)

    assert get_workspace(private_ws["id"], user_id=bob["id"]) is None
    assert get_workspace(public_ws["id"], user_id=bob["id"])["id"] == public_ws["id"]
    assert get_workspace(private_ws["id"], user_id=alice["id"])["id"] == private_ws["id"]

    assert get_project(private_project["id"], user_id=bob["id"]) is None
    assert get_project(public_project["id"], user_id=bob["id"])["id"] == public_project["id"]
    assert get_project(private_project["id"], user_id=alice["id"])["id"] == private_project["id"]


def test_evaluation_and_agent_run_ownership(database_url):
    from devhub.database import (
        create_agent_run,
        create_evaluation,
        create_user,
        get_evaluations,
        update_agent_run,
    )

    alice = create_user("evalalice@test.com", "evalalice", "password1")
    bob = create_user("evalbob@test.com", "evalbob", "password1")

    alice_run = create_agent_run("Alice run", agent_type="code_review", owner_id=alice["id"])
    assert alice_run["owner_id"] == alice["id"]
    bob_run = create_agent_run("Bob run", agent_type="code_review", owner_id=bob["id"])

    alice_eval = create_evaluation(
        "Alice eval",
        "prompt",
        "expected",
        "actual",
        verdict="pass",
        agent_name="code-review",
        run_id=alice_run["id"],
        owner_id=alice["id"],
    )
    bob_eval = create_evaluation(
        "Bob eval",
        "prompt",
        "expected",
        "actual",
        verdict="fail",
        agent_name="code-review",
        run_id=bob_run["id"],
        owner_id=bob["id"],
    )
    assert alice_eval["owner_id"] == alice["id"]
    assert [item["id"] for item in get_evaluations(user_id=alice["id"])] == [alice_eval["id"]]
    assert [item["id"] for item in get_evaluations(user_id=bob["id"])] == [bob_eval["id"]]

    with pytest.raises(ValueError, match="Not authorized"):
        create_evaluation(
            "Cross-user eval",
            "prompt",
            "expected",
            "actual",
            run_id=alice_run["id"],
            owner_id=bob["id"],
        )

    updated = update_agent_run(alice_run["id"], "completed", "ok", user_id=alice["id"])
    assert updated["status"] == "completed"
    with pytest.raises(ValueError, match="Not authorized"):
        update_agent_run(alice_run["id"], "failed", user_id=bob["id"])


def test_postgres_driver_and_pool(database_url):
    from devhub.config import get_settings
    from devhub.db import get_engine

    engine = get_engine()
    assert engine.dialect.name == "postgresql"
    assert engine.url.drivername == "postgresql+psycopg"
    assert engine.pool.size() == get_settings(database_url=database_url).db_pool_size


def test_foreign_keys_are_enforced(database_url):
    from sqlalchemy.exc import IntegrityError

    from devhub.database import create_task, create_user

    user = create_user("fk@test.com", "fkuser", "password1")
    with pytest.raises(ValueError, match="Project not found"):
        create_task("Orphan", "", project_id=99999, owner_id=user["id"])

    # The database still enforces foreign keys for any direct write path.
    from devhub.db import session_scope
    from devhub.orm import Task

    with pytest.raises(IntegrityError):
        with session_scope(user_id=user["id"]) as session:
            session.add(Task(title="Orphan", project_id=99999, owner_id=user["id"]))
            session.flush()


def test_user_lookup_helpers(database_url):
    from devhub.database import get_user, get_user_by_username

    from devhub.database import create_user

    user = create_user("lookup@test.com", "lookup", "password1")
    assert get_user(user["id"])["username"] == "lookup"
    assert get_user_by_username("lookup")["id"] == user["id"]
    assert get_user(99999) is None
    assert get_user_by_username("missing") is None
