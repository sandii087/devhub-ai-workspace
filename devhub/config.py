"""Runtime configuration for DevHub AI.

Secrets are read from the environment only.  Production fails closed when a
required setting (notably ``DATABASE_URL``) is missing.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PRODUCTION_ENVIRONMENTS = {"production", "prod"}
STAGING_ENVIRONMENTS = {"staging", "stage"}
# Staging must enforce the same fail-closed database/secret rules as production.
FAIL_CLOSED_ENVIRONMENTS = PRODUCTION_ENVIRONMENTS | STAGING_ENVIRONMENTS
DEFAULT_SECRET_KEY = "devhub-super-secret-key-change-in-production"
DEFAULT_PBKDF2_SALT = "devhub-salt"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - configuration error
        raise RuntimeError(f"{name} must be an integer") from exc


def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy URL, defaulting PostgreSQL to the psycopg driver."""
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgresql+psycopg2://"):
        url = "postgresql+psycopg://" + url[len("postgresql+psycopg2://") :]
    return url


def _with_ssl_options(url: str, ssl_mode: str | None, ssl_root_cert: str | None) -> str:
    if not url.startswith("postgresql"):
        return url
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    if ssl_mode and "sslmode" not in query:
        query["sslmode"] = ssl_mode
    if ssl_root_cert and "sslrootcert" not in query:
        query["sslrootcert"] = ssl_root_cert
    if query == dict(parse_qsl(parts.query, keep_blank_values=True)):
        return url
    return urlunsplit(parts._replace(query=urlencode(query)))


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    is_production: bool
    secret_key: str
    jwt_algorithm: str
    access_token_expire_minutes: int
    refresh_token_expire_days: int
    pbkdf2_salt: str
    db_pool_size: int
    db_max_overflow: int
    db_pool_timeout: int
    db_pool_recycle: int
    cors_origins: tuple[str, ...]

    @property
    def uses_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def is_fail_closed(self) -> bool:
        return self.environment in FAIL_CLOSED_ENVIRONMENTS


def get_settings(database_url: str | None = None) -> Settings:
    """Load settings from the environment.

    ``database_url`` is an explicit override used by tests and migration
    tooling.  When omitted, ``DATABASE_URL`` is required in production.
    """
    environment = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "development").lower()
    is_production = environment in PRODUCTION_ENVIRONMENTS
    fail_closed = environment in FAIL_CLOSED_ENVIRONMENTS

    raw_url = database_url or os.getenv("DATABASE_URL")
    if not raw_url:
        if fail_closed:
            raise RuntimeError(
                "DATABASE_URL is required in production/staging; refusing to start without a database"
            )
        raw_url = f"sqlite:///{os.getenv('DEVHUB_DB_PATH', './devhub.db')}"

    normalized = normalize_database_url(raw_url)
    if fail_closed and normalized.startswith("sqlite"):
        raise RuntimeError(
            "SQLite is not supported in production/staging; set DATABASE_URL to PostgreSQL"
        )

    ssl_mode = os.getenv("DB_SSL_MODE") or None
    if fail_closed and not ssl_mode and normalized.startswith("postgresql"):
        host = urlsplit(normalized).hostname or ""
        if host not in LOCAL_HOSTS:
            ssl_mode = "require"
    normalized = _with_ssl_options(normalized, ssl_mode, os.getenv("DB_SSL_ROOT_CERT") or None)

    secret_key = os.getenv("SECRET_KEY") or DEFAULT_SECRET_KEY
    if fail_closed and secret_key == DEFAULT_SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be set to a non-default value in production/staging")

    origins = tuple(
        origin.strip()
        for origin in (
            os.getenv("CORS_ORIGINS")
            or "https://devhub-ai-workspace.vercel.app,"
            "https://sandeep-ai-portfolio.vercel.app,"
            "http://localhost:3000,http://127.0.0.1:3000"
        ).split(",")
        if origin.strip()
    )

    return Settings(
        environment=environment,
        database_url=normalized,
        is_production=is_production,
        secret_key=secret_key,
        jwt_algorithm=os.getenv("ALGORITHM", "HS256"),
        access_token_expire_minutes=_env_int("ACCESS_TOKEN_EXPIRE_MINUTES", 30),
        refresh_token_expire_days=_env_int("REFRESH_TOKEN_EXPIRE_DAYS", 7),
        pbkdf2_salt=os.getenv("PBKDF2_SALT", DEFAULT_PBKDF2_SALT),
        db_pool_size=_env_int("DB_POOL_SIZE", 5),
        db_max_overflow=_env_int("DB_MAX_OVERFLOW", 10),
        db_pool_timeout=_env_int("DB_POOL_TIMEOUT", 30),
        db_pool_recycle=_env_int("DB_POOL_RECYCLE", 1800),
        cors_origins=origins,
    )
