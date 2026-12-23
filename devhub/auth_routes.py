"""Authentication routes for the DevHub AI FastAPI app."""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from .auth import create_access_token, get_current_user
from .config import get_settings
from .database import authenticate_user, create_user
from .rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/auth", tags=["auth"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,100}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def _client_host(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register")
async def register(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    email: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    """Register a user and return a bearer token."""
    settings = get_settings()
    enforce_rate_limit(
        f"register:{_client_host(request)}",
        settings.register_rate_limit_per_minute,
        settings.rate_limit_window_seconds,
    )
    username = form.username.strip()
    if not username or not form.password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username and password are required",
        )
    if len(form.username) > 100 or len(form.password) > MAX_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username or password is too long",
        )
    if not USERNAME_PATTERN.fullmatch(username):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must be 3-100 letters, digits, dots, dashes or underscores",
        )
    if not MIN_PASSWORD_LENGTH <= len(form.password) <= MAX_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Password must be {MIN_PASSWORD_LENGTH}-{MAX_PASSWORD_LENGTH} characters",
        )
    resolved_email = (email or f"{username}@devhub.local").strip().lower()
    if len(resolved_email) > 320 or not EMAIL_PATTERN.fullmatch(resolved_email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A valid email address is required",
        )
    try:
        user = create_user(resolved_email, username, form.password, "viewer")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    access_token = create_access_token(data={"sub": user["username"]})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {"username": user["username"], "role": user["role"]},
    }


@router.post("/login")
async def login(
    request: Request, form: OAuth2PasswordRequestForm = Depends()
) -> Dict[str, Any]:
    """Authenticate and return a bearer token."""
    settings = get_settings()
    username = form.username.strip()
    enforce_rate_limit(
        f"login:{_client_host(request)}:{username[:100].lower()}",
        settings.login_rate_limit_per_minute,
        settings.rate_limit_window_seconds,
    )
    if not username or len(username) > 100 or not form.password or len(form.password) > MAX_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid username or password format",
        )
    user = authenticate_user(username, form.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": user["username"]})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {"username": user["username"], "role": user["role"]},
    }


@router.get("/me")
async def me(current_user: Optional[dict] = Depends(get_current_user)) -> Dict[str, Any]:
    """Return the current user, or the anonymous shape used by the old API."""
    if not current_user:
        return {"username": "anonymous", "role": "guest"}
    return {"username": current_user["username"], "role": current_user["role"]}
