"""Validate the Alembic chain and its guards against the legacy database."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import inspect, text

ROOT = Path(__file__).resolve().parents[2]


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


def test_upgrade_and_check(database_url):
    from devhub.db import get_engine
    from devhub.orm import Base

    Base.metadata.drop_all(get_engine())
    result = _alembic(database_url, "upgrade", "head")
    assert result.returncode == 0, result.stderr

    tables = set(inspect(get_engine()).get_table_names())
    assert tables == {
        "agent_runs",
        "alembic_version",
        "evaluations",
        "github_repos",
        "projects",
        "tasks",
        "users",
        "workspaces",
    }
    check = _alembic(database_url, "check")
    assert check.returncode == 0, check.stdout + check.stderr


def test_downgrade_to_base(database_url):
    from devhub.db import get_engine
    from devhub.orm import Base

    Base.metadata.drop_all(get_engine())
    assert _alembic(database_url, "upgrade", "head").returncode == 0
    result = _alembic(database_url, "downgrade", "base")
    assert result.returncode == 0, result.stderr
    assert set(inspect(get_engine()).get_table_names()) == {"alembic_version"}


def test_refuses_legacy_22_table_database(database_url):
    from devhub.db import get_engine
    from devhub.orm import Base

    engine = get_engine()
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE organizations (id integer PRIMARY KEY)"))

    result = _alembic(database_url, "upgrade", "head")
    assert result.returncode != 0
    assert "Refusing to migrate the legacy 22-table DevHub database" in (
        result.stdout + result.stderr
    )


def test_refuses_unknown_alembic_revision(database_url):
    from devhub.db import get_engine
    from devhub.orm import Base

    engine = get_engine()
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('0004_profile')"))

    result = _alembic(database_url, "upgrade", "head")
    assert result.returncode != 0
    assert "unknown revision" in (result.stdout + result.stderr)
