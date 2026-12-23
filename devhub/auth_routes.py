"""Authentication routes for the DevHub AI FastAPI app."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Form, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from .auth import create_access_token, get_current_user
from .database import authenticate_user, create_user

router = APIRouter(prefix="/api/auth", tags=["auth"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


@router.post("/register")
async def register(
    form: OAuth2PasswordRequestForm = Depends(),
    email: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    """Register a user and return a bearer token."""
    username = form.username.strip()
    if not username or not form.password:
        raise HTTPException(status_code=422, detail="Username and password are required")
    resolved_email = (email or f"{username}@devhub.local").strip().lower()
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
async def login(form: OAuth2PasswordRequestForm = Depends()) -> Dict[str, Any]:
    """Authenticate and return a bearer token."""
    user = authenticate_user(form.username, form.password)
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
