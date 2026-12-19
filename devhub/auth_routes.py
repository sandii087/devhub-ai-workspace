"""Authentication routes for DevHub AI FastAPI app."""

from fastapi import FastAPI, HTTPException, Depends, Request, status, APIRouter
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse
from typing import Optional, Dict, Any
import hashlib
import os
import httpx
import secrets

from database import authenticate_user

# Use APIRouter instead of creating a whole FastAPI app
router = APIRouter(prefix="/api/auth", tags=["auth"])

# OAuth2 password bearer token
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

# In-memory user store (replace with database)
users_db: Dict[str, Dict[str, Any]] = {}

# ==========================================
# Authentication Routes
# ==========================================

@router.post("/register")
async def register(
    form: OAuth2PasswordRequestForm = Depends()
) -> Dict[str, Any]:
    """Register a new user."""
    # Hash password
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        form.password.encode("utf-8"),
        os.getenv("PBKDF2_SALT", secrets.token_hex(16)).encode("utf-8"),
        100000
    ).hex()
    
    # Store user
    users_db[form.username] = {
        "hash": hashed,
        "role": "viewer",  # Default role
        "permissions": {},
    }
    
    # Create access token
    from auth import create_access_token
    access_token = create_access_token(data={"sub": form.username})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {"username": form.username, "role": "viewer"}
    }

@router.post("/login")
async def login(
    form: OAuth2PasswordRequestForm = Depends()
) -> Dict[str, Any]:
    """Login and get JWT access token."""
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
        "user": {"username": user["username"], "role": user["role"]}
    }

@router.get("/me")
async def me(current_user: Optional[dict] = Depends(lambda: ...)) -> Dict[str, Any]:
    """Get current user info."""
    if not current_user:
        return {"username": "anonymous", "role": "guest"}
    return {"username": current_user["username"], "role": current_user["role"]}
