"""Shared pytest fixtures.

Backend tests run against an isolated, throwaway PostgreSQL cluster started in
a temporary directory.  No cloud database or developer database is touched.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import uuid
from pathlib import Path

import pytest

# Force test settings before application modules are imported.
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("PBKDF2_SALT", "devhub-salt")
os.environ["DEVHUB_AUTO_CREATE"] = "0"


def _binary(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        pytest.skip(f"{name} is required for PostgreSQL integration tests")
    return path


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def postgres_server(tmp_path_factory: pytest.TempPathFactory) -> str:
    initdb = _binary("initdb")
    pg_ctl = _binary("pg_ctl")
    base = tmp_path_factory.mktemp("postgres")
    data_dir = base / "data"
    log_path = base / "postgres.log"

    subprocess.run(
        [initdb, "-D", str(data_dir), "-U", "postgres", "-A", "trust", "--no-locale", "--encoding=UTF8"],
        check=True,
        capture_output=True,
        text=True,
    )
    port = _free_port()
    subprocess.run(
        [
            pg_ctl,
            "-D",
            str(data_dir),
            "-o",
            f"-p {port} -c listen_addresses=127.0.0.1",
            "-l",
            str(log_path),
            "-w",
            "start",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        yield f"postgresql://postgres@127.0.0.1:{port}"
    finally:
        subprocess.run(
            [pg_ctl, "-D", str(data_dir), "-m", "fast", "-w", "stop"],
            check=False,
            capture_output=True,
            text=True,
        )


@pytest.fixture()
def database_url(postgres_server: str):
    """Create a fresh database per test and bind the application to it."""
    import psycopg

    from devhub.db import configure_database, get_engine, reset_database
    from devhub.orm import Base

    name = f"devhub_test_{uuid.uuid4().hex[:12]}"
    admin_url = f"{postgres_server}/postgres"
    with psycopg.connect(admin_url, autocommit=True) as connection:
        connection.execute(f'CREATE DATABASE "{name}"')
    url = f"{postgres_server}/{name}"
    configure_database(url)
    Base.metadata.create_all(get_engine())
    try:
        yield url
    finally:
        reset_database()
        with psycopg.connect(admin_url, autocommit=True) as connection:
            connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Keep per-minute in-memory rate-limit buckets isolated between tests."""
    from devhub.rate_limit import rate_limiter

    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture()
def client(database_url: str):
    from fastapi.testclient import TestClient

    from devhub.main import app

    with TestClient(app) as test_client:
        yield test_client
