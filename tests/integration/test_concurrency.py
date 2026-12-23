"""Concurrency regression tests against PostgreSQL."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor


def test_concurrent_user_and_workspace_creation(database_url):
    from devhub.database import create_user, create_workspace, get_workspaces

    def work(index: int) -> tuple[int, int]:
        user = create_user(f"user{index}@test.com", f"user{index}", "password1")
        workspace = create_workspace(f"Workspace {index}", "", user["id"])
        return user["id"], workspace["id"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(work, range(40)))

    user_ids = [item[0] for item in results]
    workspace_ids = [item[1] for item in results]
    assert len(set(user_ids)) == 40
    assert len(set(workspace_ids)) == 40
    for user_id in user_ids:
        assert len(get_workspaces(user_id)) == 1


def test_concurrent_upsert_of_same_repository(database_url):
    from devhub.database import create_project, create_user, create_workspace, upsert_github_repo
    from devhub.db import session_scope
    from devhub.orm import GithubRepo
    from sqlalchemy import func, select

    user = create_user("concurrent@test.com", "concurrent", "password1")
    workspace = create_workspace("Concurrent", "", user["id"])
    project = create_project("Concurrent project", "", workspace["id"], user["id"])

    def work(index: int) -> int:
        return upsert_github_repo(
            name=f"repo-{index}",
            full_name="owner/shared",
            description=f"attempt {index}",
            private=False,
            html_url="https://github.com/owner/shared",
            clone_url="https://github.com/owner/shared.git",
            language="Python",
            stars=index,
            fork_count=index,
            project_id=project["id"],
        )["id"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(work, range(20)))

    assert len(set(ids)) == 1
    with session_scope() as session:
        count = session.scalar(select(func.count()).select_from(GithubRepo))
    assert count == 1
