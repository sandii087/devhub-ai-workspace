"""Data models for DevHub AI using Pydantic-like schemas (plain Python classes)."""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any


class User:
    """User model with role-based access control."""
    def __init__(self, id: int, email: str, username: str, 
                 role: str = "viewer", is_active: bool = True,
                 disabled: bool = False):
        self.id = id
        self.email = email
        self.username = username
        self.role = role
        self.is_active = is_active
        self.disabled = disabled
        self.created_at = datetime.now(timezone.utc)
    
    def has_permission(self, permission: str) -> bool:
        """Check if this user has a specific permission."""
        from .auth import check_permission, ROLE_PERMISSIONS, UserRole
        return check_permission({"role": self.role}, permission)
    
    def __str__(self):
        return f"User({self.username}, role={self.role})"


class Workspace:
    """Workspace model for organizing projects."""
    def __init__(self, id: int, name: str, description: Optional[str] = None,
                 owner_id: int = None, is_private: bool = True):
        self.id = id
        self.name = name
        self.description = description
        self.owner_id = owner_id
        self.is_private = is_private
        self.created_at = datetime.now(timezone.utc)
        self.projects: List["Project"] = []
    
    def has_permission(self, user_role: str, permission: str) -> bool:
        """Check if a user with given role can perform this action."""
        from .auth import check_permission
        return check_permission({"role": user_role}, permission)


class Project:
    """Project model for developer collaboration."""
    def __init__(self, id: int, name: str, description: Optional[str] = None,
                 workspace_id: int = None, owner_id: int = None,
                 is_private: bool = True, github_repo_url: Optional[str] = None):
        self.id = id
        self.name = name
        self.description = description
        self.workspace_id = workspace_id
        self.owner_id = owner_id
        self.is_private = is_private
        self.github_repo_url = github_repo_url
        self.tasks: List["Task"] = []
        self.created_at = datetime.now(timezone.utc)
    
    def has_permission(self, user_role: str, permission: str) -> bool:
        """Check if a user with given role can perform this action."""
        from .auth import check_permission
        return check_permission({"role": user_role}, permission)


class Task:
    """Task model for tracking work items."""
    STATUS_CHOICES = ["todo", "in_progress", "done", "blocked"]
    PRIORITY_CHOICES = ["low", "medium", "high", "critical"]
    
    def __init__(self, id: int, title: str, description: Optional[str] = None,
                 project_id: int = None, owner_id: int = None,
                 assignee_id: int = None, status: str = "todo",
                 priority: str = "medium", due_date: Optional[datetime] = None):
        self.id = id
        self.title = title
        self.description = description
        self.project_id = project_id
        self.owner_id = owner_id
        self.assignee_id = assignee_id
        self.status = status
        self.priority = priority
        self.due_date = due_date
        self.created_at = datetime.now(timezone.utc)
    
    def has_permission(self, user_role: str, permission: str) -> bool:
        """Check if a user with given role can perform this action."""
        from .auth import check_permission
        return check_permission({"role": user_role}, permission)


class AgentRun:
    """Model for AI agent execution runs."""
    STATUS_CHOICES = ["pending", "running", "completed", "failed", "cancelled"]
    
    def __init__(self, id: int, name: str, project_id: int = None,
                 agent_type: str = "general", status: str = "pending",
                 output: Optional[str] = None, error: Optional[str] = None):
        self.id = id
        self.name = name
        self.project_id = project_id
        self.agent_type = agent_type
        self.status = status
        self.output = output
        self.error = error
        self.started_at = datetime.now(timezone.utc) if status in ["pending", "running"] else None
        self.completed_at = datetime.now(timezone.utc) if status in ["completed", "failed", "cancelled"] else None
    
    def has_permission(self, user_role: str, permission: str) -> bool:
        """Check if a user with given role can view this agent run."""
        from .auth import check_permission
        return check_permission({"role": user_role}, f"view_{self.agent_type}_results")


class Evaluation:
    """Model for AI evaluation results."""
    VERDICT_CHOICES = ["pass", "fail", "needs_review"]
    
    def __init__(self, id: int, name: str, prompt: str,
                 expected_output: str, actual_output: str,
                 verdict: str = "needs_review", evidence: Optional[str] = None,
                 agent_name: Optional[str] = None, run_id: int = None):
        self.id = id
        self.name = name
        self.prompt = prompt
        self.expected_output = expected_output
        self.actual_output = actual_output
        self.verdict = verdict
        self.evidence = evidence
        self.agent_name = agent_name
        self.run_id = run_id
        self.created_at = datetime.now(timezone.utc)
    
    def has_permission(self, user_role: str, permission: str) -> bool:
        """Check if a user with given role can view this evaluation."""
        from .auth import check_permission
        return check_permission({"role": user_role}, "view_evaluations")
