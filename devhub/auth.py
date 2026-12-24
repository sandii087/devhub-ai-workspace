"""Authentication and authorization for DevHub AI.

Provides password authentication backed by the database, signed JWT sessions
and role-based access control.  Legacy insecure token fallbacks were removed.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings
from .database import authenticate_user, get_user, get_user_by_username
from .security import hash_password, verify_password

_settings = get_settings()

# Kept as module-level names for backwards compatibility with existing imports.
SECRET_KEY = _settings.secret_key
ALGORITHM = _settings.jwt_algorithm
ACCESS_TOKEN_EXPIRE_MINUTES = _settings.access_token_expire_minutes
REFRESH_TOKEN_EXPIRE_DAYS = _settings.refresh_token_expire_days

bearer_scheme = HTTPBearer(auto_error=False)


class UserRole:
    OWNER = "owner"
    ADMIN = "admin"
    DEVELOPER = "developer"
    REVIEWER = "reviewer"
    VIEWER = "viewer"
    GUEST = "guest"


USER_ROLES = [
    UserRole.OWNER,
    UserRole.ADMIN,
    UserRole.DEVELOPER,
    UserRole.REVIEWER,
    UserRole.VIEWER,
    UserRole.GUEST,
]

ROLE_PERMISSIONS = {
    UserRole.OWNER: {"all": True},
    UserRole.ADMIN: {
        "manage_workspaces": True,
        "manage_projects": True,
        "manage_tasks": True,
        "view_analytics": True,
        "use_ai_assistant": True,
    },
    UserRole.DEVELOPER: {
        "manage_projects": True,
        "manage_tasks": True,
        "view_analytics": True,
        "use_ai_assistant": True,
        "import_github": True,
    },
    UserRole.REVIEWER: {
        "view_projects": True,
        "view_analytics": True,
        "use_ai_assistant": True,
        "submit_evaluations": True,
    },
    UserRole.VIEWER: {
        "view_projects": True,
        "view_analytics": True,
        "use_ai_assistant": True,
    },
    UserRole.GUEST: {"view_demos": True},
}

# Deprecated in-memory store retained only for import compatibility.
users_db: Dict[str, Dict[str, Any]] = {}


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    settings = get_settings()
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> Optional[dict]:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        return None


def authenticate(username: str, password: str) -> Optional[dict]:
    """Authenticate against the persistent user store."""
    return authenticate_user(username, password)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[dict]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    payload = decode_token(credentials.credentials)
    if not payload:
        return None
    subject = payload.get("sub")
    if subject is None:
        return None
    user = get_user_by_username(str(subject))
    if user is None and str(subject).isdigit():
        user = get_user(int(subject))
    if user is None or user.get("disabled") or not user.get("is_active", True):
        return None
    return user


async def require_authenticated_user(
    current_user: Optional[dict] = Depends(get_current_user),
) -> dict:
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return current_user


def check_permission(user: dict | None, permission: str) -> bool:
    if not user:
        return False
    role = user.get("role", UserRole.VIEWER)
    if role == UserRole.OWNER:
        return True
    permissions = ROLE_PERMISSIONS.get(role, {})
    if permissions.get("all", False):
        return True
    return bool(permissions.get(permission, False))


def require_permission(permission: str):
    async def dependency(current_user: dict = Depends(require_authenticated_user)) -> dict:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not check_permission(current_user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return current_user

    return dependency


__all__ = [
    "SECRET_KEY",
    "ALGORITHM",
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "UserRole",
    "USER_ROLES",
    "ROLE_PERMISSIONS",
    "users_db",
    "hash_password",
    "verify_password",
    "create_access_token",
    "decode_token",
    "authenticate",
    "get_current_user",
    "require_authenticated_user",
    "check_permission",
    "require_permission",
]
