"""Authentication routes and dependency injection for DevHub AI FastAPI app."""

from fastapi import FastAPI, HTTPException, Depends, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse
from typing import Optional, Dict, Any
import httpx

# OAuth2 password bearer token
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

# In-memory user store (replace with database)
users_db: Dict[str, Dict[str, Any]] = {}

# ==========================================
# Authentication Routes
# ==========================================

@app.post("/api/auth/register")
async def register(
    form: OAuth2PasswordRequestForm = Depends()
) -> Dict[str, Any]:
    """Register a new user."""
    # Hash password
    import hashlib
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
    from devhub.auth import create_access_token
    access_token = create_access_token(data={"sub": form.username})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {"username": form.username, "role": "viewer"}
    }

@app.post("/api/auth/login")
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

@app.get("/api/auth/me")
async def me(current_user: Optional[dict] = Depends(lambda: ...)) -> Dict[str, Any]:
    """Get current user info."""
    # This will be injected by the dependency
    if not current_user:
        return {"username": "anonymous", "role": "guest"}
    return {"username": current_user["username"], "role": current_user["role"]}

# ==========================================
# Permission Dependency
# ==========================================

def get_current_user(
    token: str = Depends(oauth2_scheme)
) -> Optional[dict]:
    """Get current user from JWT token."""
    if not token:
        return None
    
    payload = decode_token(token)
    if payload is None:
        return None
    
    username: str = payload.get("sub")
    if username is None:
        return None
    
    user = authenticate_user(username, "")
    if user is None:
        return None
    
    return user

# ==========================================
# GitHub OAuth (Authlib)
# ==========================================

GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "your_github_client_id")
GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "your_github_client_secret")
GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_INFO_URL = "https://api.github.com/user"

async def github_login():
    """Initiate GitHub OAuth login."""
    params = {
        "client_id": GITHUB_CLIENT_ID,
        "redirect_uri": os.getenv("GITHUB_REDIRECT_URI", "http://localhost:8000/auth/github/callback"),
        "scope": "repo,user:email",
    }
    authorize_url = f"{GITHUB_AUTHORIZE_URL}?{httpx.QueryParams(params).encode()}"
    return JSONResponse(content={"authorize_url": authorize_url})

async def github_callback(code: str) -> Dict[str, Any]:
    """Handle GitHub OAuth callback."""
    async with httpx.AsyncClient() as client:
        # Exchange code for token
        token_resp = await client.post(
            GITHUB_TOKEN_URL,
            data={
                "client_id": GITHUB_CLIENT_ID,
                "client_secret": GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": os.getenv("GITHUB_REDIRECT_URI", "http://localhost:8000/auth/github/callback"),
            },
        )
        
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail="Failed to exchange GitHub authorization code",
            )
        
        token_data = token_resp.json()
        
        # Get user info
        user_resp = await client.get(
            GITHUB_USER_INFO_URL,
            headers={"Authorization": f"token {token_data['access_token']}"},
        )
        
        if user_resp.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail="Failed to fetch GitHub user info",
            )
        
        github_user = user_resp.json()
        
        # Create or login user
        username = github_user.get("login")
        email = github_user.get("email")
        
        if username not in users_db:
            users_db[username] = {
                "hash": hashlib.pbkdf2_hmac(
                    "sha256",
                    "temp_password".encode("utf-8"),
                    os.getenv("PBKDF2_SALT", secrets.token_hex(16)).encode("utf-8"),
                    100000
                ).hex(),
                "role": "developer",
                "permissions": {},
            }
        
        # Create access token
        from devhub.auth import create_access_token
        access_token = create_access_token(data={"sub": username})
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {"username": username, "role": "developer"},
            "github_profile": {
                "id": github_user.get("id"),
                "login": github_user.get("login"),
                "name": github_user.get("name"),
                "email": email,
                "avatar_url": github_user.get("avatar_url"),
            }
        }
