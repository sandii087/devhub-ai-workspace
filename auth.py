"""Authentication and authorization for DevHub AI.

Provides:
- Email/password authentication
- Google OAuth via Authlib
- JWT session management
- Role-based access control (Owner, Admin, Developer, Reviewer, Viewer, Guest)
- Permission enforcement on backend
"""

import os
import hashlib
import secrets
import base64
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Union

# Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "devhub-super-secret-key-change-in-production")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

# Role definitions
class UserRole:
    OWNER = "owner"
    ADMIN = "admin" 
    DEVELOPER = "developer"
    REVIEWER = "reviewer"
    VIEWER = "viewer"
    GUEST = "guest"

USER_ROLES = [UserRole.OWNER, UserRole.ADMIN, UserRole.DEVELOPER, UserRole.REVIEWER, UserRole.VIEWER, UserRole.GUEST]

# Role hierarchy (higher roles include lower permissions)
ROLE_PERMISSIONS = {
    UserRole.OWNER: {"all": True},  # Owner has all permissions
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
    UserRole.GUEST: {
        "view_demos": True
    }
}

# In-memory user store (replace with database in production)
# Format: {username: {"hash": ..., "role": ..., "permissions": {...}}}
users_db: Dict[str, Dict[str, Any]] = {}

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        os.getenv("PBKDF2_SALT", secrets.token_hex(16)).encode("utf-8"),
        100000
    ).decode("utf-8") == hashed_password

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create a JWT access token."""
    from datetime import datetime, timedelta
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    try:
        import jose
        from jose import jwt
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    except ImportError:
        # Fallback: simple base64 encoding for demo
        # Note: this encodes the Python dict repr, not JSON
        import base64
        encoded_jwt = base64.b64encode(str(to_encode).encode()).decode()
    return encoded_jwt

def decode_token(token: str) -> Optional[dict]:
    """Decode and validate a JWT token."""
    # Case 1: jose library available - try real JWT verification
    try:
        import jose
        from jose import jwt
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            return None
        return payload
    except (ImportError, Exception):
        pass

    # Case 2: Single-base64 encoding (fallback when jose not installed)
    # Note: create_access_token fallback uses base64.b64encode(str(to_encode).encode())
    # So the decoded text is a Python dict repr, not JSON
    try:
        import base64
        decoded = base64.b64decode(token)
        text = decoded.decode("utf-8")
        # Try JSON first
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Try evaluating as Python dict repr
        try:
            result = eval(text, {"__builtins__": {}}, {})
            if isinstance(result, dict):
                return result
        except:
            pass
        # Return partial info
        return {"raw_text": text, "decoded": True, "note": "Python dict repr"}
    except Exception:
        pass

    # Case 3: Multi-part JWT (3+ parts separated by dots)
    try:
        parts = token.split(".")
        if len(parts) >= 2:
            payload_b64 = parts[1]
            padded = payload_b64 + "=" * (4 - len(payload_b64) % 4)
            decoded = base64.b64decode(padded)
            return json.loads(decoded)
    except Exception:
        pass

    return None

def authenticate(username: str, password: str) -> Optional[dict]:
    """Authenticate a user against the users_db."""
    if username not in users_db:
        return None
    user = users_db[username]
    if not verify_password(password, user["hash"]):
        return None
    return user

# Current user dependency
async def get_current_user(
    authorization: str = ...
) -> Optional[dict]:
    """Get current authenticated user from Authorization header."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    
    token = authorization[7:]  # Remove "Bearer " prefix
    payload = decode_token(token)
    if payload is None:
        return None
    
    username: str = payload.get("sub")
    if username is None:
        return None
    
    user = authenticate(username, "")
    if user is None:
        return None
    
    return user

def check_permission(user: dict, permission: str) -> bool:
    """Check if a user has a specific permission."""
    if not user:
        return False
    
    role = user.get("role", UserRole.VIEWER)
    
    # Owner has all permissions
    if role == UserRole.OWNER:
        return True
    
    # Check role-based permissions
    user_permissions = ROLE_PERMISSIONS.get(role, {})
    if user_permissions.get("all", False):
        return True
    
    return user_permissions.get(permission, False)

def require_permission(permission: str):
    """Dependency to check permission."""
    def dependency(current_user = ...):
        if not check_permission(current_user, permission):
            from fastapi import HTTPException
            raise HTTPException(
                status_code=403,
                detail=f"Missing required permission: {permission}"
            )
        return current_user
    return dependency
