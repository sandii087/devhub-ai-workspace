"""End-to-end tests for the SQLite -> PostgreSQL migration script."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "migrate_sqlite_to_postgres.py"

LEGACY_SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, username TEXT UNIQUE,
    role TEXT DEFAULT 'viewer', is_active INTEGER DEFAULT 1, disabled INTEGER DEFAULT 0,
    password_hash TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE workspaces (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
    owner_id INTEGER, is_private INTEGER DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (owner_id) REFERENCES users(id));
CREATE TABLE projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
    workspace_id INTEGER, owner_id INTEGER, is_private INTEGER DEFAULT 1,
    github_repo_url TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (workspace_id) REFERENCES workspaces(id),
    FOREIGN KEY (owner_id) REFERENCES users(id));
CREATE TABLE tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT,
    project_id INTEGER, owner_id INTEGER, assignee_id INTEGER, status TEXT DEFAULT 'todo',
    priority TEXT DEFAULT 'medium', due_date TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (owner_id) REFERENCES users(id),
    FOREIGN KEY (assignee_id) REFERENCES users(id));
CREATE TABLE agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, project_id INTEGER,
    agent_type TEXT DEFAULT 'general', status TEXT DEFAULT 'pending', output TEXT,
    error TEXT, started_at TEXT, completed_at TEXT, FOREIGN KEY (project_id) REFERENCES projects(id));
CREATE TABLE evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, prompt TEXT,
    expected_output TEXT, actual_output TEXT, verdict TEXT DEFAULT 'needs_review',
    evidence TEXT, agent_name TEXT, run_id INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (run_id) REFERENCES agent_runs(id));
CREATE TABLE github_repos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, full_name TEXT UNIQUE,
    description TEXT, private INTEGER DEFAULT 0, html_url TEXT UNIQUE, clone_url TEXT,
    language TEXT, stars INTEGER DEFAULT 0, fork_count INTEGER DEFAULT 0, last_sync TEXT,
    project_id INTEGER, FOREIGN KEY (project_id) REFERENCES projects(id));
"""


def _legacy_password_hash(password: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), b"devhub-salt", 100_000).hex()


def _make_sqlite(path: Path) -> str:
    password_hash = _legacy_password_hash("legacy-password")
    connection = sqlite3.connect(path)
    connection.executescript(LEGACY_SCHEMA)
    connection.executemany(
        "INSERT INTO users (id,email,username,role,is_active,disabled,password_hash,created_at) VALUES (?,?,?,?,?,?,?,?)",
        [
            (1, "alice@test.com", "alice", "developer", 1, 0, password_hash, "2026-01-01 00:00:00"),
            (2, "bob@test.com", "bob", "viewer", 0, 1, _legacy_password_hash("bob-pass"), "2026-01-02 00:00:00"),
        ],
    )
    connection.executemany(
        "INSERT INTO workspaces (id,name,description,owner_id,is_private,created_at) VALUES (?,?,?,?,?,?)",
        [
            (1, "Private WS", "private", 1, 1, "2026-01-03 00:00:00"),
            (2, "Public WS", "public", 1, 0, "2026-01-04 00:00:00"),
        ],
    )
    connection.executemany(
        "INSERT INTO projects (id,name,description,workspace_id,owner_id,is_private,github_repo_url,created_at) VALUES (?,?,?,?,?,?,?,?)",
        [
            (1, "Private Project", "", 1, 1, 1, None, "2026-01-05 00:00:00"),
            (2, "Public Project", "", 2, 1, 0, "https://github.com/owner/repo", "2026-01-06 00:00:00"),
        ],
    )
    connection.execute(
        "INSERT INTO tasks (id,title,description,project_id,owner_id,assignee_id,status,priority,due_date,created_at) VALUES (1,'Task', '',1,1,2,'todo','high','2026-02-01','2026-01-07 00:00:00')"
    )
    connection.execute(
        "INSERT INTO agent_runs (id,name,project_id,agent_type,status,output,error,started_at,completed_at) VALUES (1,'Run',1,'code_review','completed','ok',NULL,'2026-01-08 00:00:00','2026-01-08 00:01:00')"
    )
    connection.execute(
        "INSERT INTO evaluations (id,name,prompt,expected_output,actual_output,verdict,evidence,agent_name,run_id,created_at) VALUES (1,'Eval','p','e','a','pass','ev','code-review',1,'2026-01-09 00:00:00')"
    )
    connection.execute(
        "INSERT INTO github_repos (id,name,full_name,description,private,html_url,clone_url,language,stars,fork_count,last_sync,project_id) VALUES (1,'repo','owner/repo','d',0,'https://github.com/owner/repo','https://github.com/owner/repo.git','Python',5,2,NULL,1)"
    )
    connection.commit()
    connection.close()
    return password_hash


def _run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**os.environ, "ENVIRONMENT": "test", **(env or {})},
    )


def test_dry_run_then_import_and_idempotent_rerun(database_url, tmp_path):
    from devhub.database import authenticate_user, create_user, get_evaluations, get_tasks
    from devhub.db import session_scope
    from devhub.orm import User

    sqlite_path = tmp_path / "legacy.db"
    legacy_hash = _make_sqlite(sqlite_path)
    archive_dir = tmp_path / "archive"
    report_path = tmp_path / "report.json"

    dry = _run(
        "--sqlite-path",
        str(sqlite_path),
        "--database-url",
        database_url,
        "--dry-run",
        "--report",
        str(report_path),
    )
    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert "dry run rolled back" in dry.stdout
    with session_scope() as session:
        assert session.query(User).count() == 0
    assert json.loads(report_path.read_text())["dry_run"] is True

    real = _run(
        "--sqlite-path",
        str(sqlite_path),
        "--database-url",
        database_url,
        "--archive-dir",
        str(archive_dir),
        "--report",
        str(report_path),
    )
    assert real.returncode == 0, real.stdout + real.stderr
    report = json.loads(report_path.read_text())
    assert report["verified"] is True
    assert report["tables"]["users"]["inserted"] == 2

    archives = list(archive_dir.glob("*.json"))
    assert len(archives) == 1
    assert stat.S_IMODE(archives[0].stat().st_mode) == 0o600
    archived = json.loads(archives[0].read_text())
    assert archived["users"][0]["password_hash"] == legacy_hash

    with session_scope() as session:
        alice = session.get(User, 1)
        assert alice.password_hash == legacy_hash
        assert alice.is_active is True
        assert alice.disabled is False
        assert alice.created_at is not None

    assert authenticate_user("alice", "legacy-password") is not None
    with session_scope() as session:
        assert session.get(User, 1).password_hash.startswith("scrypt-v1$")

    assert get_tasks(project_id=1)[0]["due_date"] == "2026-02-01"
    assert get_evaluations(agent_name="code-review")[0]["run_id"] == 1

    rerun = _run(
        "--sqlite-path",
        str(sqlite_path),
        "--database-url",
        database_url,
        "--mode",
        "upsert",
        "--no-archive",
        "--report",
        str(report_path),
    )
    assert rerun.returncode == 0, rerun.stdout + rerun.stderr
    rerun_report = json.loads(report_path.read_text())
    assert rerun_report["tables"]["users"]["inserted"] == 0
    assert rerun_report["tables"]["users"]["updated"] == 2

    # Upsert must not downgrade a password that was already re-hashed.
    with session_scope() as session:
        assert session.get(User, 1).password_hash.startswith("scrypt-v1$")

    # Explicit IDs are preserved and the sequence continues after the max id.
    new_user = create_user("new@test.com", "newuser", "password1")
    assert new_user["id"] == 3


def test_refuses_orphaned_sqlite_rows(database_url, tmp_path):
    sqlite_path = tmp_path / "orphan.db"
    _make_sqlite(sqlite_path)
    connection = sqlite3.connect(sqlite_path)
    connection.execute(
        "INSERT INTO tasks (id,title,project_id,owner_id) VALUES (2,'Orphan',999,1)"
    )
    connection.commit()
    connection.close()

    result = _run(
        "--sqlite-path", str(sqlite_path), "--database-url", database_url, "--dry-run"
    )
    assert result.returncode != 0
    assert "orphaned foreign-key" in (result.stdout + result.stderr)


def test_refuses_legacy_target(database_url, tmp_path):
    from devhub.db import get_engine
    from devhub.orm import Base
    from sqlalchemy import text

    sqlite_path = tmp_path / "legacy.db"
    _make_sqlite(sqlite_path)
    engine = get_engine()
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE organizations (id integer PRIMARY KEY)"))

    result = _run(
        "--sqlite-path",
        str(sqlite_path),
        "--database-url",
        database_url,
        "--dry-run",
    )
    assert result.returncode != 0
    assert "legacy 22-table" in (result.stdout + result.stderr)
