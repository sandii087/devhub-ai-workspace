"""Unit tests for environment/configuration handling."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from devhub.config import get_settings, normalize_database_url

STRONG_SECRET = "r7Yp2Qm9Xk4Lz8Wn3Vb6Tc1Hd5Jf0SgA4eU"
STAGING_ORIGIN = "https://devhub-ai-staging.vercel.app"


def _set_production_env(monkeypatch, *, database_url: str, secret: str | None = STRONG_SECRET) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    if secret is None:
        monkeypatch.delenv("SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("SECRET_KEY", secret)


def test_production_requires_database_url(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        get_settings()


def test_production_rejects_sqlite(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./devhub.db")
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    with pytest.raises(RuntimeError, match="SQLite is not supported"):
        get_settings()


def test_production_requires_non_default_secret(monkeypatch):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@127.0.0.1:5432/devhub",
        secret=None,
    )
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        get_settings()


@pytest.mark.parametrize(
    "weak_secret",
    [
        "devhub-super-secret-key-change-in-production",
        "change-me",
        "short-secret",
        "a" * 40,
        "ab" * 20,
        "        ",
    ],
)
def test_production_rejects_weak_or_short_secret(monkeypatch, weak_secret):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@db.example.com:5432/devhub",
        secret=weak_secret,
    )
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        get_settings()


def test_production_adds_ssl_require_for_remote_host(monkeypatch):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@db.example.com:5432/devhub",
    )
    monkeypatch.delenv("DB_SSL_MODE", raising=False)
    settings = get_settings()
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert parse_qs(urlsplit(settings.database_url).query)["sslmode"] == ["require"]
    assert settings.cors_origins == ("https://app.example.com",)


def test_staging_fails_closed_like_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("CORS_ORIGINS", STAGING_ORIGIN)
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        get_settings()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///./devhub.db")
    with pytest.raises(RuntimeError, match="SQLite is not supported"):
        get_settings()

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com:5432/devhub")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        get_settings()

    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        get_settings()

    monkeypatch.setenv("CORS_ORIGINS", STAGING_ORIGIN)
    monkeypatch.delenv("DB_SSL_MODE", raising=False)
    settings = get_settings()
    assert settings.environment == "staging"
    assert settings.is_production is False
    assert settings.is_fail_closed is True
    assert parse_qs(urlsplit(settings.database_url).query)["sslmode"] == ["require"]


def test_production_rejects_weak_cors_configuration(monkeypatch):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@db.example.com:5432/devhub",
    )
    for bad_origin in (
        "*",
        "http://app.example.com",
        "https://localhost:3000",
        "https://127.0.0.1",
        "https://app.example.com/path",
        "https://app.example.com,*",
    ):
        monkeypatch.setenv("CORS_ORIGINS", bad_origin)
        with pytest.raises(RuntimeError):
            get_settings()


def test_production_requires_explicit_cors_origins(monkeypatch):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@db.example.com:5432/devhub",
    )
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        get_settings()


def test_production_rejects_insecure_ssl_and_algorithm(monkeypatch):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@db.example.com:5432/devhub?sslmode=disable",
    )
    with pytest.raises(RuntimeError, match="DB_SSL_MODE"):
        get_settings()

    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@db.example.com:5432/devhub",
    )
    monkeypatch.setenv("DB_SSL_MODE", "prefer")
    with pytest.raises(RuntimeError, match="DB_SSL_MODE"):
        get_settings()

    monkeypatch.setenv("DB_SSL_MODE", "require")
    monkeypatch.setenv("ALGORITHM", "none")
    with pytest.raises(RuntimeError, match="ALGORITHM"):
        get_settings()


def test_unknown_environment_and_invalid_rate_limit_rejected(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prod-ish")
    with pytest.raises(RuntimeError, match="Unknown ENVIRONMENT"):
        get_settings()

    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "0")
    with pytest.raises(RuntimeError, match="RATE_LIMIT_WINDOW_SECONDS"):
        get_settings()


def test_hosted_platform_without_environment_fails_closed(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        get_settings()


def test_staging_rejects_http_remote_cors_origin(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com:5432/devhub")
    monkeypatch.setenv("SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("CORS_ORIGINS", "https://devhub-ai-staging.vercel.app,http://localhost:3000")
    assert get_settings().cors_origins == (
        "https://devhub-ai-staging.vercel.app",
        "http://localhost:3000",
    )
    monkeypatch.setenv("CORS_ORIGINS", "http://staging.example.com")
    with pytest.raises(RuntimeError, match="https"):
        get_settings()


def test_production_localhost_does_not_force_ssl(monkeypatch):
    _set_production_env(
        monkeypatch,
        database_url="postgresql://user:pass@127.0.0.1:5432/devhub",
    )
    monkeypatch.delenv("DB_SSL_MODE", raising=False)
    assert "sslmode" not in get_settings().database_url


def test_explicit_ssl_mode_and_root_cert(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com/devhub?sslmode=verify-full")
    monkeypatch.setenv("DB_SSL_MODE", "require")
    monkeypatch.setenv("DB_SSL_ROOT_CERT", "/tmp/root.crt")
    query = parse_qs(urlsplit(get_settings().database_url).query)
    assert query["sslmode"] == ["verify-full"]
    assert query["sslrootcert"] == ["/tmp/root.crt"]


def test_development_falls_back_to_sqlite(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("DEVHUB_DB_PATH", "/tmp/devhub-test.db")
    settings = get_settings()
    assert settings.database_url == "sqlite:////tmp/devhub-test.db"
    assert settings.cors_origins == ("http://localhost:3000", "http://127.0.0.1:3000")


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@h/d").startswith("postgresql+psycopg://")
    assert normalize_database_url("postgresql://u:p@h/d").startswith("postgresql+psycopg://")
    assert (
        normalize_database_url("postgresql+psycopg2://u:p@h/d").startswith("postgresql+psycopg://")
    )
    assert normalize_database_url("sqlite:///./devhub.db") == "sqlite:///./devhub.db"
