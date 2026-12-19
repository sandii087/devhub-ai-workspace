"""Database operations for DevHub AI using SQLite."""

import os
import hashlib
import json
import sqlite3
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Union

DB_PATH = os.getenv("DEVHUB_DB_PATH", "./devhub.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, username TEXT UNIQUE,
        role TEXT DEFAULT 'viewer', is_active INTEGER DEFAULT 1, disabled INTEGER DEFAULT 0,
        password_hash TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS workspaces (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
        owner_id INTEGER, is_private INTEGER DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (owner_id) REFERENCES users(id))""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT,
        workspace_id INTEGER, owner_id INTEGER, is_private INTEGER DEFAULT 1,
        github_repo_url TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id),
        FOREIGN KEY (owner_id) REFERENCES users(id))""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT,
        project_id INTEGER, owner_id INTEGER, assignee_id INTEGER, status TEXT DEFAULT 'todo',
        priority TEXT DEFAULT 'medium', due_date TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (project_id) REFERENCES projects(id),
        FOREIGN KEY (owner_id) REFERENCES users(id),
        FOREIGN KEY (assignee_id) REFERENCES users(id))""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS agent_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, project_id INTEGER,
        agent_type TEXT DEFAULT 'general', status TEXT DEFAULT 'pending', output TEXT,
        error TEXT, started_at TEXT, completed_at TEXT, FOREIGN KEY (project_id) REFERENCES projects(id))""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS evaluations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, prompt TEXT,
        expected_output TEXT, actual_output TEXT, verdict TEXT DEFAULT 'needs_review',
        evidence TEXT, agent_name TEXT, run_id INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (run_id) REFERENCES agent_runs(id))""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS github_repos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, full_name TEXT UNIQUE,
        description TEXT, private INTEGER DEFAULT 0, html_url TEXT UNIQUE, clone_url TEXT,
        language TEXT, stars INTEGER DEFAULT 0, fork_count INTEGER DEFAULT 0, last_sync TEXT,
        project_id INTEGER, FOREIGN KEY (project_id) REFERENCES projects(id))""")
    conn.commit()
    conn.close()
    print("Database initialized at: " + DB_PATH)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return hashlib.pbkdf2_hmac("sha256",
        plain_password.encode("utf-8"),
        os.getenv("PBKDF2_SALT", "devhub-salt").encode("utf-8"), 100000).hex() == hashed_password


def create_user(email: str, username: str, password: str, role: str = "viewer") -> dict:
    hashed = hashlib.pbkdf2_hmac("sha256",
        password.encode("utf-8"),
        os.getenv("PBKDF2_SALT", "devhub-salt").encode("utf-8"), 100000).hex()
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (email, username, role, password_hash) VALUES (?, ?, ?, ?)",
            (email, username, role, hashed))
        conn.commit()
        user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        raise ValueError("User with this email or username already exists")
    conn.close()
    return {"id": user_id, "email": email, "username": username, "role": role}


def get_user(user_id: int) -> Optional[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, email, username, role, is_active, disabled, created_at FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"id": row[0], "email": row[1], "username": row[2], "role": row[3],
                "is_active": bool(row[4]), "disabled": bool(row[5]), "created_at": row[6]}
    return None


def authenticate_user(username: str, password: str) -> Optional[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, email, username, role, password_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row and verify_password(password, row[4]):
        return {"id": row[0], "email": row[1], "username": row[2], "role": row[3]}
    return None


def create_workspace(name: str, description: Optional[str], owner_id: int, is_private: bool = True) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO workspaces (name, description, owner_id, is_private) VALUES (?, ?, ?, ?)",
        (name, description, owner_id, 1 if is_private else 0))
    conn.commit()
    workspace_id = cursor.lastrowid
    conn.close()
    return {"id": workspace_id, "name": name, "description": description, "owner_id": owner_id, "is_private": True}


def get_workspaces(user_id: int) -> List[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, description, owner_id, is_private, created_at FROM workspaces WHERE owner_id = ? OR is_private = 0", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "description": r[2], "owner_id": r[3],
             "is_private": bool(r[4]), "created_at": r[5]} for r in rows]


def create_project(name: str, description: Optional[str], workspace_id: int,
                   owner_id: int, is_private: bool = True, github_repo_url: Optional[str] = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO projects (name, description, workspace_id, owner_id, is_private, github_repo_url) VALUES (?, ?, ?, ?, ?, ?)",
        (name, description, workspace_id, owner_id, 1 if is_private else 0, github_repo_url))
    conn.commit()
    project_id = cursor.lastrowid
    conn.close()
    return {"id": project_id, "name": name, "description": description,
            "workspace_id": workspace_id, "owner_id": owner_id, "is_private": True,
            "github_repo_url": github_repo_url}


def get_projects(workspace_id: int = None, user_id: int = None) -> List[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    if workspace_id:
        cursor.execute("SELECT id, name, description, workspace_id, owner_id, is_private, github_repo_url, created_at FROM projects WHERE workspace_id = ?", (workspace_id,))
    elif user_id:
        cursor.execute("SELECT id, name, description, workspace_id, owner_id, is_private, github_repo_url, created_at FROM projects WHERE owner_id = ?", (user_id,))
    else:
        cursor.execute("SELECT id, name, description, workspace_id, owner_id, is_private, github_repo_url, created_at FROM projects")
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "description": r[2], "workspace_id": r[3],
             "owner_id": r[4], "is_private": bool(r[5]), "github_repo_url": r[6], "created_at": r[7]} for r in rows]


def create_task(title: str, description: Optional[str], project_id: int,
                owner_id: int, assignee_id: int = None, status: str = "todo",
                priority: str = "medium", due_date: Optional[str] = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO tasks (title, description, project_id, owner_id, assignee_id, status, priority, due_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (title, description, project_id, owner_id, assignee_id, status, priority, due_date))
    conn.commit()
    task_id = cursor.lastrowid
    conn.close()
    return {"id": task_id, "title": title, "description": description,
            "project_id": project_id, "owner_id": owner_id, "assignee_id": assignee_id,
            "status": status, "priority": priority, "due_date": due_date}


def get_tasks(project_id: int = None, assignee_id: int = None, status: str = None) -> List[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    query = "SELECT id, title, description, project_id, owner_id, assignee_id, status, priority, due_date, created_at FROM tasks WHERE 1=1"
    params = []
    if project_id:
        query += " AND project_id = ?"
        params.append(project_id)
    if assignee_id:
        query += " AND assignee_id = ?"
        params.append(assignee_id)
    if status:
        query += " AND status = ?"
        params.append(status)
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "title": r[1], "description": r[2], "project_id": r[3],
             "owner_id": r[4], "assignee_id": r[5], "status": r[6], "priority": r[7],
             "due_date": r[8], "created_at": r[9]} for r in rows]


def create_agent_run(name: str, project_id: int = None, agent_type: str = "general") -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO agent_runs (name, project_id, agent_type, status) VALUES (?, ?, ?, ?)",
        (name, project_id, agent_type, "pending"))
    conn.commit()
    run_id = cursor.lastrowid
    conn.close()
    return {"id": run_id, "name": name, "project_id": project_id, "agent_type": agent_type, "status": "pending"}


def update_agent_run(run_id: int, status: str, output: Optional[str] = None, error: Optional[str] = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    updates = [f"status = '{status}'"]
    if output is not None:
        safe_output = output.replace("'", "''") if output else ""
        updates.append(f"output = '{safe_output}'")
    if error is not None:
        safe_error = error.replace("'", "''") if error else ""
        updates.append(f"error = '{safe_error}'")
    if status in ["completed", "failed", "cancelled"]:
        updates.append(f"completed_at = '{datetime.utcnow().isoformat()}'")
    query = f"UPDATE agent_runs SET {', '.join(updates)} WHERE id = ?"
    cursor.execute(query, (run_id,))
    conn.commit()
    conn.close()
    return {"id": run_id, "status": status, "output": output, "error": error}


def create_evaluation(name: str, prompt: str, expected_output: str, actual_output: str,
                      verdict: str = "needs_review", evidence: Optional[str] = None,
                      agent_name: Optional[str] = None, run_id: int = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO evaluations (name, prompt, expected_output, actual_output, verdict, evidence, agent_name, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (name, prompt, expected_output, actual_output, verdict, evidence, agent_name, run_id))
    conn.commit()
    eval_id = cursor.lastrowid
    conn.close()
    return {"id": eval_id, "name": name, "prompt": prompt, "expected_output": expected_output,
            "actual_output": actual_output, "verdict": verdict, "evidence": evidence,
            "agent_name": agent_name, "run_id": run_id}


def get_evaluations(agent_name: str = None, verdict: str = None) -> List[dict]:
    conn = get_connection()
    cursor = conn.cursor()
    query = "SELECT id, name, prompt, expected_output, actual_output, verdict, evidence, agent_name, run_id, created_at FROM evaluations WHERE 1=1"
    params = []
    if agent_name:
        query += " AND agent_name = ?"
        params.append(agent_name)
    if verdict:
        query += " AND verdict = ?"
        params.append(verdict)
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "prompt": r[2], "expected_output": r[3],
             "actual_output": r[4], "verdict": r[5], "evidence": r[6],
             "agent_name": r[7], "run_id": r[8], "created_at": r[9]} for r in rows]


def upsert_github_repo(name: str, full_name: str, description: Optional[str],
                       private: bool, html_url: str, clone_url: Optional[str],
                       language: Optional[str], stars: int, fork_count: int,
                       project_id: int = None) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO github_repos (name, full_name, description, private, html_url, clone_url, language, stars, fork_count, project_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(full_name) DO UPDATE SET name=?, description=?, private=?, html_url=?, clone_url=?, language=?, stars=?, fork_count=?, project_id=?""",
        (name, full_name, description, 1 if private else 0, html_url, clone_url, language, stars, fork_count, project_id,
         name, description, 1 if private else 0, html_url, clone_url, language, stars, fork_count, project_id))
    conn.commit()
    cursor.execute("SELECT id, name, full_name, description, private, html_url, clone_url, language, stars, fork_count, project_id FROM github_repos WHERE full_name = ?", (full_name,))
    row = cursor.fetchone()
    conn.close()
    return {"id": row[0], "name": row[1], "full_name": row[2], "description": row[3],
            "private": bool(row[4]), "html_url": row[5], "clone_url": row[6],
            "language": row[6], "stars": row[7], "fork_count": row[8],
            "project_id": row[9]}


print("Database operations implemented with:")
print("  - init_db(): Initialize SQLite database with all tables")
print("  - User CRUD operations with password hashing (PBKDF2)")
print("  - Authentication (authenticate_user, verify_password)")
print("  - Workspace operations (create, list)")
print("  - Project operations (create, list by workspace/user)")
print("  - Task operations (create, list by project/assignee/status)")
print("  - Agent run operations (create, update)")
print("  - Evaluation operations (create, list by agent/verdict)")
print("  - GitHub repo operations (upsert)")
