"""Runtime configuration for DevHub AI.

Secrets are read from the environment only.  Production and staging fail
closed when a required setting is missing, weak, or insecure.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PRODUCTION_ENVIRONMENTS = {"production", "prod"}
STAGING_ENVIRONMENTS = {"staging", "stage"}
# Staging must enforce the same fail-closed database/secret rules as production.
FAIL_CLOSED_ENVIRONMENTS = PRODUCTION_ENVIRONMENTS | STAGING_ENVIRONMENTS
KNOWN_ENVIRONMENTS = {
    "development",
    "dev",
    "local",
    "test",
    "testing",
} | PRODUCTION_ENVIRONMENTS | STAGING_ENVIRONMENTS
DEFAULT_SECRET_KEY = "devhub-super-secret-key-change-in-production"
DEFAULT_PBKDF2_SALT = "devhub-salt"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}
ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}
INSECURE_SSL_MODES = {"disable", "allow", "prefer"}
SECURE_SSL_MODES = {"require", "verify-ca", "verify-full"}
MIN_SECRET_KEY_BYTES = 32
MIN_SECRET_KEY_DISTINCT_CHARS = 8
WEAK_SECRET_VALUES = {
    DEFAULT_SECRET_KEY,
    "change-me-to-a-long-random-value",
    "changeme",
    "change-me",
    "secret",
    "secret-key",
    "devhub-secret",
    "your-secret-key",
    "test-secret-key",
    "development-secret",
}
DEFAULT_DEV_CORS_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def _env_int(name: str, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        value = default
    else:
        try:
            value = int(raw)
        except ValueError as exc:  # pragma: no cover - configuration error
            raise RuntimeError(f"{name} must be an integer") from exc
    if minimum is not None and value < minimum:
        raise RuntimeError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise RuntimeError(f"{name} must be <= {maximum}")
    return value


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


def _validate_secret_key(secret_key: str, *, fail_closed: bool) -> None:
    if not fail_closed:
        return
    normalized = secret_key.strip().lower()
    if normalized in {value.lower() for value in WEAK_SECRET_VALUES}:
        raise RuntimeError(
            "SECRET_KEY must be replaced with a strong random value before production/staging"
        )
    if len(secret_key.encode("utf-8")) < MIN_SECRET_KEY_BYTES:
        raise RuntimeError(
            f"SECRET_KEY must be at least {MIN_SECRET_KEY_BYTES} bytes in production/staging"
        )
    if len(set(secret_key)) < MIN_SECRET_KEY_DISTINCT_CHARS:
        raise RuntimeError("SECRET_KEY has insufficient entropy for production/staging")


def _parse_cors_origins(raw: str, *, fail_closed: bool, is_production: bool) -> tuple[str, ...]:
    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip()
        if not origin:
            continue
        if origin == "*" or "*" in origin:
            raise RuntimeError("CORS_ORIGINS must not contain wildcards")
        parts = urlsplit(origin)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.netloc
            or parts.path not in {"", "/"}
            or parts.query
            or parts.fragment
            or parts.username
            or parts.password
        ):
            raise RuntimeError(f"Invalid CORS origin: {origin!r}")
        hostname = (parts.hostname or "").lower()
        if is_production:
            if parts.scheme != "https":
                raise RuntimeError("Production CORS_ORIGINS must use https")
            if hostname in LOCAL_HOSTS or hostname.endswith(".local"):
                raise RuntimeError("Production CORS_ORIGINS must not include localhost")
        elif fail_closed:
            # Staging may talk to a local frontend during manual testing, but
            # any other origin must use HTTPS.
            if parts.scheme != "https" and hostname not in LOCAL_HOSTS:
                raise RuntimeError("Staging CORS_ORIGINS must use https")
        normalized = f"{parts.scheme}://{parts.netloc}"
        if normalized not in origins:
            origins.append(normalized)
    if fail_closed and not origins:
        raise RuntimeError("CORS_ORIGINS must be explicitly configured in production/staging")
    return tuple(origins)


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
    code_review_rate_limit_per_minute: int
    evaluation_rate_limit_per_minute: int
    login_rate_limit_per_minute: int
    register_rate_limit_per_minute: int
    rate_limit_window_seconds: int

    @property
    def uses_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def is_fail_closed(self) -> bool:
        return self.environment in FAIL_CLOSED_ENVIRONMENTS


def _detect_environment() -> str:
    raw = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "").strip().lower()
    if raw:
        return raw
    # If a hosted platform is detected but ENVIRONMENT was not set, assume
    # production and fail closed rather than silently using development
    # defaults (notably the built-in JWT secret).
    hosted = any(
        (os.getenv(name) or "").strip().lower() not in {"", "0", "false", "no"}
        for name in ("RENDER", "RENDER_SERVICE_ID", "FLY_APP_NAME")
    )
    return "production" if hosted else "development"


def get_settings(database_url: str | None = None) -> Settings:
    """Load settings from the environment.

    ``database_url`` is an explicit override used by tests and migration
    tooling.  When omitted, ``DATABASE_URL`` is required in production.
    """
    environment = _detect_environment()
    if environment not in KNOWN_ENVIRONMENTS:
        raise RuntimeError(
            f"Unknown ENVIRONMENT {environment!r}; use development, test, staging or production"
        )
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

    ssl_mode = (os.getenv("DB_SSL_MODE") or "").strip().lower() or None
    ssl_root_cert = os.getenv("DB_SSL_ROOT_CERT") or None
    url_parts = urlsplit(normalized)
    host = (url_parts.hostname or "").lower()
    remote_postgres = normalized.startswith("postgresql") and host not in LOCAL_HOSTS
    if fail_closed and remote_postgres:
        url_query = dict(parse_qsl(url_parts.query, keep_blank_values=True))
        existing_ssl_mode = (url_query.get("sslmode") or "").strip().lower() or None
        if existing_ssl_mode in INSECURE_SSL_MODES or ssl_mode in INSECURE_SSL_MODES:
            raise RuntimeError(
                "Insecure DB_SSL_MODE is not allowed in production/staging; use require, verify-ca or verify-full"
            )
        effective_ssl_mode = existing_ssl_mode or ssl_mode
        if not effective_ssl_mode:
            ssl_mode = "require"
            effective_ssl_mode = "require"
        if effective_ssl_mode not in SECURE_SSL_MODES:
            raise RuntimeError(
                "DB_SSL_MODE must be require, verify-ca or verify-full in production/staging"
            )
    normalized = _with_ssl_options(normalized, ssl_mode, ssl_root_cert)

    secret_key = os.getenv("SECRET_KEY") or DEFAULT_SECRET_KEY
    _validate_secret_key(secret_key, fail_closed=fail_closed)

    algorithm = (os.getenv("ALGORITHM") or "HS256").strip().upper()
    if algorithm not in ALLOWED_JWT_ALGORITHMS:
        raise RuntimeError("ALGORITHM must be one of HS256, HS384 or HS512")

    raw_origins = os.getenv("CORS_ORIGINS")
    if raw_origins is None or not raw_origins.strip():
        if fail_closed:
            raise RuntimeError("CORS_ORIGINS must be explicitly configured in production/staging")
        raw_origins = ",".join(DEFAULT_DEV_CORS_ORIGINS)
    origins = _parse_cors_origins(raw_origins, fail_closed=fail_closed, is_production=is_production)

    access_token_expire_minutes = _env_int(
        "ACCESS_TOKEN_EXPIRE_MINUTES", 30, minimum=1, maximum=1440
    )
    refresh_token_expire_days = _env_int("REFRESH_TOKEN_EXPIRE_DAYS", 7, minimum=1, maximum=365)

    return Settings(
        environment=environment,
        database_url=normalized,
        is_production=is_production,
        secret_key=secret_key,
        jwt_algorithm=algorithm,
        access_token_expire_minutes=access_token_expire_minutes,
        refresh_token_expire_days=refresh_token_expire_days,
        pbkdf2_salt=os.getenv("PBKDF2_SALT", DEFAULT_PBKDF2_SALT),
        db_pool_size=_env_int("DB_POOL_SIZE", 5, minimum=1, maximum=50),
        db_max_overflow=_env_int("DB_MAX_OVERFLOW", 10, minimum=0, maximum=100),
        db_pool_timeout=_env_int("DB_POOL_TIMEOUT", 30, minimum=1, maximum=300),
        db_pool_recycle=_env_int("DB_POOL_RECYCLE", 1800, minimum=60, maximum=86400),
        cors_origins=origins,
        code_review_rate_limit_per_minute=_env_int(
            "CODE_REVIEW_RATE_LIMIT_PER_MINUTE", 20, minimum=1, maximum=10000
        ),
        evaluation_rate_limit_per_minute=_env_int(
            "EVALUATION_RATE_LIMIT_PER_MINUTE", 20, minimum=1, maximum=10000
        ),
        login_rate_limit_per_minute=_env_int(
            "LOGIN_RATE_LIMIT_PER_MINUTE", 10, minimum=1, maximum=10000
        ),
        register_rate_limit_per_minute=_env_int(
            "REGISTER_RATE_LIMIT_PER_MINUTE", 10, minimum=1, maximum=10000
        ),
        rate_limit_window_seconds=_env_int(
            "RATE_LIMIT_WINDOW_SECONDS", 60, minimum=1, maximum=3600
        ),
    )
