"""Unit tests for environment/configuration handling."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from devhub.config import get_settings, normalize_database_url


def test_production_requires_database_url(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", "production-secret")
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        get_settings()


def test_production_rejects_sqlite(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./devhub.db")
    monkeypatch.setenv("SECRET_KEY", "production-secret")
    with pytest.raises(RuntimeError, match="SQLite is not supported"):
        get_settings()


def test_production_requires_non_default_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@127.0.0.1:5432/devhub")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        get_settings()


def test_production_adds_ssl_require_for_remote_host(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com:5432/devhub")
    monkeypatch.setenv("SECRET_KEY", "production-secret")
    monkeypatch.delenv("DB_SSL_MODE", raising=False)
    settings = get_settings()
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert parse_qs(urlsplit(settings.database_url).query)["sslmode"] == ["require"]


def test_staging_fails_closed_like_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", "staging-secret")
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        get_settings()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///./devhub.db")
    with pytest.raises(RuntimeError, match="SQLite is not supported"):
        get_settings()

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com:5432/devhub")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        get_settings()

    monkeypatch.setenv("SECRET_KEY", "staging-secret")
    monkeypatch.delenv("DB_SSL_MODE", raising=False)
    settings = get_settings()
    assert settings.environment == "staging"
    assert settings.is_production is False
    assert settings.is_fail_closed is True
    assert parse_qs(urlsplit(settings.database_url).query)["sslmode"] == ["require"]


def test_production_localhost_does_not_force_ssl(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@127.0.0.1:5432/devhub")
    monkeypatch.setenv("SECRET_KEY", "production-secret")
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
    monkeypatch.setenv("DEVHUB_DB_PATH", "/tmp/devhub-test.db")
    assert get_settings().database_url == "sqlite:////tmp/devhub-test.db"


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@h/d").startswith("postgresql+psycopg://")
    assert normalize_database_url("postgresql://u:p@h/d").startswith("postgresql+psycopg://")
    assert (
        normalize_database_url("postgresql+psycopg2://u:p@h/d").startswith("postgresql+psycopg://")
    )
    assert normalize_database_url("sqlite:///./devhub.db") == "sqlite:///./devhub.db"
