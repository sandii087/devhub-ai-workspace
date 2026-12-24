"""Password hashing with transparent upgrades from the legacy SQLite format.

New hashes use scrypt (``scrypt-v1$<salt>$<digest>``).  Existing DevHub SQLite
hashes are bare PBKDF2-HMAC-SHA256 hex digests and are still accepted so users
do not need a password reset; callers should re-hash after a successful login.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets

from .config import get_settings

SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 3
SCRYPT_MAXMEM = 64 * 1024 * 1024
SCRYPT_PREFIX = "scrypt-v1"
PBKDF2_PREFIX = "pbkdf2_sha256"
LEGACY_ITERATIONS = 100_000


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=SCRYPT_MAXMEM,
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{SCRYPT_PREFIX}${salt.hex()}${_scrypt(password, salt).hex()}"


def _verify_scrypt(password: str, encoded: str) -> bool:
    try:
        version, salt_hex, digest_hex = encoded.split("$")
        if version != SCRYPT_PREFIX:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(_scrypt(password, salt), expected)


def _legacy_salt_and_iterations(encoded: str) -> tuple[str, int]:
    if encoded.startswith(f"{PBKDF2_PREFIX}$"):
        try:
            _, iterations, salt, _digest = encoded.split("$", 3)
            return salt, int(iterations)
        except (ValueError, TypeError):
            return get_settings().pbkdf2_salt, LEGACY_ITERATIONS
    return get_settings().pbkdf2_salt, LEGACY_ITERATIONS


def _verify_legacy_pbkdf2(password: str, encoded: str) -> bool:
    salt, iterations = _legacy_salt_and_iterations(encoded)
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()
    if encoded.startswith(f"{PBKDF2_PREFIX}$"):
        expected = encoded.rsplit("$", 1)[-1]
    else:
        expected = encoded
    return hmac.compare_digest(candidate, expected)


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    if not plain_password or not hashed_password:
        return False
    if hashed_password.startswith(f"{SCRYPT_PREFIX}$"):
        return _verify_scrypt(plain_password, hashed_password)
    return _verify_legacy_pbkdf2(plain_password, hashed_password)


def password_needs_rehash(encoded: str | None) -> bool:
    return bool(encoded) and not encoded.startswith(f"{SCRYPT_PREFIX}$")


def legacy_salt_is_configured() -> bool:
    """True when the deployment explicitly sets the old PBKDF2 salt."""
    return bool(os.getenv("PBKDF2_SALT"))
