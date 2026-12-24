"""Unit tests for DevHub AI authentication and password handling."""

from __future__ import annotations

import asyncio
import base64
import hashlib
from datetime import datetime, timedelta, timezone

import jwt
from fastapi.security import HTTPAuthorizationCredentials


def _legacy_hash(password: str, salt: str = "devhub-salt") -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()


def test_pbkdf2_password_hashing(database_url):
    from devhub.database import authenticate_user, create_user

    user = create_user("test@verify.com", "testuser", "mysecretpassword", "developer")
    assert user["role"] == "developer"

    auth = authenticate_user("testuser", "mysecretpassword")
    assert auth is not None
    assert auth["username"] == "testuser"
    assert auth["role"] == "developer"
    assert authenticate_user("testuser", "wrongpassword") is None
    assert authenticate_user("missing", "whatever") is None


def test_legacy_password_hash_still_works_and_is_upgraded(database_url):
    from devhub.database import authenticate_user
    from devhub.db import session_scope
    from devhub.orm import User
    from devhub.security import password_needs_rehash

    legacy = _legacy_hash("legacy-password")
    assert password_needs_rehash(legacy)

    with session_scope() as session:
        user = User(
            email="legacy@test.com",
            username="legacy",
            role="viewer",
            password_hash=legacy,
        )
        session.add(user)
        session.flush()
        user_id = user.id

    assert authenticate_user("legacy", "legacy-password") is not None
    with session_scope() as session:
        upgraded = session.get(User, user_id).password_hash
    assert upgraded.startswith("scrypt-v1$")
    assert not password_needs_rehash(upgraded)
    assert authenticate_user("legacy", "legacy-password") is not None


def test_legacy_pbkdf2_hash_uses_configured_salt(monkeypatch):
    from devhub.config import get_settings
    from devhub.security import verify_password

    monkeypatch.setenv("PBKDF2_SALT", "custom-legacy-salt")
    configured = _legacy_hash("legacy-password", salt="custom-legacy-salt")
    default_salt_hash = _legacy_hash("legacy-password")

    assert get_settings().pbkdf2_salt == "custom-legacy-salt"
    assert verify_password("legacy-password", configured)
    assert not verify_password("legacy-password", default_salt_hash)


def test_disabled_user_cannot_authenticate(database_url):
    from devhub.database import create_user
    from devhub.db import session_scope
    from devhub.orm import User

    created = create_user("disabled@test.com", "disabled", "password1")
    with session_scope() as session:
        user = session.get(User, created["id"])
        user.disabled = True

    from devhub.database import authenticate_user

    assert authenticate_user("disabled", "password1") is None


def test_password_hash_roundtrip():
    from devhub.security import hash_password, verify_password

    encoded = hash_password("correct horse battery staple")
    assert encoded.startswith("scrypt-v1$")
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong", encoded)
    assert not verify_password("whatever", None)


def test_access_token_roundtrip_and_tampering():
    from devhub.auth import create_access_token, decode_token

    token = create_access_token({"sub": "alice"})
    payload = decode_token(token)
    assert payload["sub"] == "alice"
    assert payload["exp"] > datetime.now(timezone.utc).timestamp()

    assert decode_token(token + "tampered") is None
    assert decode_token(base64.b64encode(b"{'sub': 'alice'}").decode()) is None

    forged = jwt.encode(
        {"sub": "alice", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "wrong-secret-that-is-long-enough-for-hs256",
        algorithm="HS256",
    )
    assert decode_token(forged) is None

    unsigned = jwt.encode({"sub": "alice", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, None, algorithm="none")
    assert decode_token(unsigned) is None


def test_current_user_dependency(database_url):
    from devhub.auth import create_access_token, get_current_user
    from devhub.database import create_user

    user = create_user("current@test.com", "current", "password1", "reviewer")
    token = create_access_token({"sub": user["username"]})
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    resolved = asyncio.run(get_current_user(credentials))
    assert resolved["username"] == "current"
    assert resolved["role"] == "reviewer"
    assert asyncio.run(get_current_user(None)) is None


def test_auth_role_permissions():
    from devhub.auth import ROLE_PERMISSIONS, UserRole, check_permission

    assert check_permission({"role": "owner"}, "any") is True
    assert check_permission({"role": "developer"}, "manage_projects") is True
    assert check_permission({"role": "developer"}, "import_github") is True
    assert check_permission({"role": "viewer"}, "view_projects") is True
    assert check_permission({"role": "viewer"}, "manage_projects") is False
    assert check_permission({"role": "reviewer"}, "submit_evaluations") is True
    assert check_permission({"role": "guest"}, "view_demos") is True
    assert check_permission({"role": "guest"}, "view_projects") is False
    assert check_permission(None, "view_projects") is False
    assert set(ROLE_PERMISSIONS) >= {UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER}


def test_require_permission_dependency(database_url):
    from fastapi import HTTPException

    from devhub.auth import require_permission

    dependency = require_permission("manage_projects")
    assert asyncio.run(dependency({"role": "developer", "username": "dev"}))["username"] == "dev"

    import pytest

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(dependency(None))
    assert exc_info.value.status_code == 401

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(dependency({"role": "viewer", "username": "viewer"}))
    assert exc_info.value.status_code == 403
