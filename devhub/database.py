"""Database operations for DevHub AI.

The public function signatures and returned dictionaries are kept compatible
with the original SQLite implementation.  SQLAlchemy handles both PostgreSQL
(production) and SQLite (local development/tests); PostgreSQL is the only
supported production backend.

Every database session on PostgreSQL sets the transaction-local RLS identity
(``app.current_user_id`` / ``app.auth_username``) so row-level policies mirror
the application-level ownership and visibility rules below.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError

from .db import get_engine, session_scope
from .orm import (
    AgentRun,
    Base,
    Evaluation,
    GithubRepo,
    Project,
    Task,
    User,
    Workspace,
)
from .security import hash_password, password_needs_rehash, verify_password

__all__ = [
    "init_db",
    "get_connection",
    "verify_password",
    "create_user",
    "get_user",
    "get_user_by_username",
    "authenticate_user",
    "create_workspace",
    "get_workspace",
    "get_workspaces",
    "create_project",
    "get_project",
    "get_projects",
    "create_task",
    "get_tasks",
    "create_agent_run",
    "update_agent_run",
    "create_evaluation",
    "get_evaluations",
    "upsert_github_repo",
]


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "role": user.role,
        "is_active": bool(user.is_active),
        "disabled": bool(user.disabled),
        "created_at": _iso(user.created_at),
    }


def _workspace_dict(workspace: Workspace) -> dict:
    return {
        "id": workspace.id,
        "name": workspace.name,
        "description": workspace.description,
        "owner_id": workspace.owner_id,
        "is_private": bool(workspace.is_private),
        "created_at": _iso(workspace.created_at),
    }


def _project_dict(project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "workspace_id": project.workspace_id,
        "owner_id": project.owner_id,
        "is_private": bool(project.is_private),
        "github_repo_url": project.github_repo_url,
        "created_at": _iso(project.created_at),
    }


def _task_dict(task: Task) -> dict:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "project_id": task.project_id,
        "owner_id": task.owner_id,
        "assignee_id": task.assignee_id,
        "status": task.status,
        "priority": task.priority,
        "due_date": task.due_date,
        "created_at": _iso(task.created_at),
    }


def _agent_run_dict(run: AgentRun) -> dict:
    return {
        "id": run.id,
        "name": run.name,
        "owner_id": run.owner_id,
        "project_id": run.project_id,
        "agent_type": run.agent_type,
        "status": run.status,
        "output": run.output,
        "error": run.error,
        "started_at": _iso(run.started_at),
        "completed_at": _iso(run.completed_at),
    }


def _evaluation_dict(item: Evaluation) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "owner_id": item.owner_id,
        "prompt": item.prompt,
        "expected_output": item.expected_output,
        "actual_output": item.actual_output,
        "verdict": item.verdict,
        "evidence": item.evidence,
        "agent_name": item.agent_name,
        "run_id": item.run_id,
        "created_at": _iso(item.created_at),
    }


def _github_repo_dict(repo: GithubRepo) -> dict:
    return {
        "id": repo.id,
        "name": repo.name,
        "owner_id": repo.owner_id,
        "full_name": repo.full_name,
        "description": repo.description,
        "private": bool(repo.private),
        "html_url": repo.html_url,
        "clone_url": repo.clone_url,
        "language": repo.language,
        "stars": repo.stars,
        "fork_count": repo.fork_count,
        "project_id": repo.project_id,
    }


def _project_visibility_clause(user_id: int):
    """Projects visible to ``user_id``.

    A project is visible when the user owns it, owns its workspace, or when
    both the project and its workspace (if any) are public.  A public project
    inside a private workspace is *not* visible to unrelated users.
    """
    return or_(
        Project.owner_id == user_id,
        Workspace.owner_id == user_id,
        and_(
            Project.is_private.is_(False),
            or_(Project.workspace_id.is_(None), Workspace.is_private.is_(False)),
        ),
    )


def _visible_project_ids(user_id: int):
    return (
        select(Project.id)
        .outerjoin(Workspace, Project.workspace_id == Workspace.id)
        .where(_project_visibility_clause(user_id))
    )


def _project_write_allowed(session, project_id: int, user_id: int) -> bool:
    project = session.get(Project, project_id)
    if project is None:
        return False
    if project.owner_id == user_id:
        return True
    if project.workspace_id is None:
        return False
    workspace = session.get(Workspace, project.workspace_id)
    return workspace is not None and workspace.owner_id == user_id


def _ensure_project_write_access(session, project_id: int, owner_id: int) -> None:
    project = session.get(Project, project_id)
    if project is None:
        raise ValueError("Project not found")
    if not _project_write_allowed(session, project_id, owner_id):
        raise ValueError("Not authorized to modify this project")


def get_connection():
    """Backward-compatible engine connection (prefer ``session_scope``)."""
    return get_engine().connect()


def init_db() -> None:
    engine = get_engine()
    Base.metadata.create_all(engine)
    print("Database initialized at: " + engine.url.render_as_string(hide_password=True))


def create_user(email: str, username: str, password: str, role: str = "viewer") -> dict:
    hashed = hash_password(password)
    try:
        with session_scope(auth_username=username) as session:
            user = User(
                email=email,
                username=username,
                role=role,
                password_hash=hashed,
            )
            session.add(user)
            session.flush()
            return {"id": user.id, "email": email, "username": username, "role": role}
    except IntegrityError as exc:
        raise ValueError("User with this email or username already exists") from exc


def get_user(user_id: int) -> Optional[dict]:
    with session_scope(user_id=user_id) as session:
        user = session.get(User, user_id)
        return _user_dict(user) if user else None


def get_user_by_username(username: str) -> Optional[dict]:
    with session_scope(auth_username=username) as session:
        user = session.scalar(select(User).where(User.username == username))
        return _user_dict(user) if user else None


def authenticate_user(username: str, password: str) -> Optional[dict]:
    with session_scope(auth_username=username) as session:
        user = session.scalar(select(User).where(User.username == username))
        if user is None or not user.password_hash:
            return None
        if not verify_password(password, user.password_hash):
            return None
        if user.disabled or not user.is_active:
            return None
        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        return {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "role": user.role,
        }


def create_workspace(
    name: str, description: Optional[str], owner_id: int, is_private: bool = True
) -> dict:
    with session_scope(user_id=owner_id) as session:
        workspace = Workspace(
            name=name,
            description=description,
            owner_id=owner_id,
            is_private=bool(is_private),
        )
        session.add(workspace)
        session.flush()
        return {
            "id": workspace.id,
            "name": name,
            "description": description,
            "owner_id": owner_id,
            "is_private": bool(is_private),
        }


def get_workspace(workspace_id: int, user_id: Optional[int] = None) -> Optional[dict]:
    with session_scope(user_id=user_id) as session:
        statement = select(Workspace).where(Workspace.id == workspace_id)
        if user_id is not None:
            statement = statement.where(
                or_(Workspace.owner_id == user_id, Workspace.is_private.is_(False))
            )
        workspace = session.scalar(statement)
        return _workspace_dict(workspace) if workspace else None


def get_workspaces(user_id: int) -> List[dict]:
    with session_scope(user_id=user_id) as session:
        rows = session.scalars(
            select(Workspace)
            .where(or_(Workspace.owner_id == user_id, Workspace.is_private.is_(False)))
            .order_by(Workspace.id)
        ).all()
        return [_workspace_dict(row) for row in rows]


def create_project(
    name: str,
    description: Optional[str],
    workspace_id: int,
    owner_id: int,
    is_private: bool = True,
    github_repo_url: Optional[str] = None,
) -> dict:
    with session_scope(user_id=owner_id) as session:
        workspace = session.get(Workspace, workspace_id)
        if workspace is None:
            raise ValueError("Workspace not found")
        if workspace.owner_id != owner_id:
            raise ValueError("Not authorized to create projects in this workspace")
        project = Project(
            name=name,
            description=description,
            workspace_id=workspace_id,
            owner_id=owner_id,
            is_private=bool(is_private),
            github_repo_url=github_repo_url,
        )
        session.add(project)
        session.flush()
        return {
            "id": project.id,
            "name": name,
            "description": description,
            "workspace_id": workspace_id,
            "owner_id": owner_id,
            "is_private": bool(is_private),
            "github_repo_url": github_repo_url,
        }


def get_project(project_id: int, user_id: Optional[int] = None) -> Optional[dict]:
    with session_scope(user_id=user_id) as session:
        statement = (
            select(Project)
            .outerjoin(Workspace, Project.workspace_id == Workspace.id)
            .where(Project.id == project_id)
        )
        if user_id is not None:
            statement = statement.where(_project_visibility_clause(user_id))
        project = session.scalars(statement).first()
        return _project_dict(project) if project else None


def get_projects(
    workspace_id: Optional[int] = None, user_id: Optional[int] = None
) -> List[dict]:
    with session_scope(user_id=user_id) as session:
        statement = select(Project).outerjoin(Workspace, Project.workspace_id == Workspace.id)
        if workspace_id is not None:
            statement = statement.where(Project.workspace_id == workspace_id)
        if user_id is not None:
            statement = statement.where(_project_visibility_clause(user_id))
        rows = session.scalars(statement.order_by(Project.id)).all()
        return [_project_dict(row) for row in rows]


def create_task(
    title: str,
    description: Optional[str],
    project_id: int,
    owner_id: int,
    assignee_id: int = None,
    status: str = "todo",
    priority: str = "medium",
    due_date: Optional[str] = None,
) -> dict:
    with session_scope(user_id=owner_id) as session:
        _ensure_project_write_access(session, project_id, owner_id)
        task = Task(
            title=title,
            description=description,
            project_id=project_id,
            owner_id=owner_id,
            assignee_id=assignee_id,
            status=status,
            priority=priority,
            due_date=due_date,
        )
        session.add(task)
        session.flush()
        return {
            "id": task.id,
            "title": title,
            "description": description,
            "project_id": project_id,
            "owner_id": owner_id,
            "assignee_id": assignee_id,
            "status": status,
            "priority": priority,
            "due_date": due_date,
        }


def get_tasks(
    project_id: int = None,
    assignee_id: int = None,
    status: str = None,
    user_id: int = None,
) -> List[dict]:
    with session_scope(user_id=user_id) as session:
        statement = select(Task)
        if project_id is not None:
            statement = statement.where(Task.project_id == project_id)
        if assignee_id is not None:
            statement = statement.where(Task.assignee_id == assignee_id)
        if status is not None:
            statement = statement.where(Task.status == status)
        if user_id is not None:
            visible_projects = _visible_project_ids(user_id)
            statement = statement.where(
                or_(
                    and_(
                        Task.project_id.is_not(None),
                        Task.project_id.in_(visible_projects),
                    ),
                    and_(
                        Task.project_id.is_(None),
                        or_(Task.owner_id == user_id, Task.assignee_id == user_id),
                    ),
                )
            )
        rows = session.scalars(statement.order_by(Task.id)).all()
        return [_task_dict(row) for row in rows]


def create_agent_run(
    name: str,
    project_id: int = None,
    agent_type: str = "general",
    owner_id: Optional[int] = None,
) -> dict:
    with session_scope(user_id=owner_id) as session:
        if project_id is not None and owner_id is not None:
            _ensure_project_write_access(session, project_id, owner_id)
        run = AgentRun(
            name=name,
            owner_id=owner_id,
            project_id=project_id,
            agent_type=agent_type,
            status="pending",
            started_at=datetime.now(timezone.utc),
        )
        session.add(run)
        session.flush()
        return {
            "id": run.id,
            "name": name,
            "owner_id": owner_id,
            "project_id": project_id,
            "agent_type": agent_type,
            "status": "pending",
        }


def update_agent_run(
    run_id: int,
    status: str,
    output: Optional[str] = None,
    error: Optional[str] = None,
    user_id: Optional[int] = None,
) -> dict:
    with session_scope(user_id=user_id) as session:
        run = session.get(AgentRun, run_id)
        if user_id is not None:
            allowed = run is not None and (
                run.owner_id == user_id
                or (
                    run.project_id is not None
                    and _project_write_allowed(session, run.project_id, user_id)
                )
            )
            if not allowed:
                raise ValueError("Not authorized to update this agent run")
        if run is not None:
            run.status = status
            if output is not None:
                run.output = output
            if error is not None:
                run.error = error
            if status in {"completed", "failed", "cancelled"}:
                run.completed_at = datetime.now(timezone.utc)
        return {"id": run_id, "status": status, "output": output, "error": error}


def create_evaluation(
    name: str,
    prompt: str,
    expected_output: str,
    actual_output: str,
    verdict: str = "needs_review",
    evidence: Optional[str] = None,
    agent_name: Optional[str] = None,
    run_id: int = None,
    owner_id: Optional[int] = None,
) -> dict:
    with session_scope(user_id=owner_id) as session:
        if run_id is not None:
            run = session.get(AgentRun, run_id)
            if run is None:
                raise ValueError("Agent run not found")
            if owner_id is not None and run.owner_id is not None and run.owner_id != owner_id:
                raise ValueError("Not authorized to evaluate this agent run")
        evaluation = Evaluation(
            name=name,
            owner_id=owner_id,
            prompt=prompt,
            expected_output=expected_output,
            actual_output=actual_output,
            verdict=verdict,
            evidence=evidence,
            agent_name=agent_name,
            run_id=run_id,
        )
        session.add(evaluation)
        session.flush()
        return {
            "id": evaluation.id,
            "name": name,
            "owner_id": owner_id,
            "prompt": prompt,
            "expected_output": expected_output,
            "actual_output": actual_output,
            "verdict": verdict,
            "evidence": evidence,
            "agent_name": agent_name,
            "run_id": run_id,
        }


def get_evaluations(
    agent_name: str = None, verdict: str = None, user_id: Optional[int] = None
) -> List[dict]:
    with session_scope(user_id=user_id) as session:
        statement = select(Evaluation)
        if agent_name is not None:
            statement = statement.where(Evaluation.agent_name == agent_name)
        if verdict is not None:
            statement = statement.where(Evaluation.verdict == verdict)
        if user_id is not None:
            statement = statement.where(Evaluation.owner_id == user_id)
        rows = session.scalars(statement.order_by(Evaluation.id)).all()
        return [_evaluation_dict(row) for row in rows]


def upsert_github_repo(
    name: str,
    full_name: str,
    description: Optional[str],
    private: bool,
    html_url: str,
    clone_url: Optional[str],
    language: Optional[str],
    stars: int,
    fork_count: int,
    project_id: int = None,
    owner_id: Optional[int] = None,
) -> dict:
    values = {
        "name": name,
        "owner_id": owner_id,
        "full_name": full_name,
        "description": description,
        "private": bool(private),
        "html_url": html_url,
        "clone_url": clone_url,
        "language": language,
        "stars": stars,
        "fork_count": fork_count,
        "project_id": project_id,
    }
    for attempt in range(2):
        try:
            with session_scope(user_id=owner_id) as session:
                if project_id is not None and owner_id is not None:
                    _ensure_project_write_access(session, project_id, owner_id)
                repo = session.scalar(select(GithubRepo).where(GithubRepo.full_name == full_name))
                if repo is None:
                    repo = GithubRepo(**values)
                    session.add(repo)
                else:
                    for key, value in values.items():
                        setattr(repo, key, value)
                session.flush()
                return _github_repo_dict(repo)
        except IntegrityError:
            if attempt == 1:
                raise
            # A concurrent insert won the race; retry as an update.
    raise RuntimeError("unreachable")  # pragma: no cover
