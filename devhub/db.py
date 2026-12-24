"""Engine, pooling and session management for DevHub AI.

The engine is created lazily so tests can point the application at an isolated
temporary PostgreSQL cluster without importing configuration too early.
"""

from __future__ import annotations

import threading
from collections.abc import Generator, Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import get_settings

_lock = threading.RLock()
_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_engine_url: str | None = None


def _build_engine(url: str) -> Engine:
    settings = get_settings(database_url=url)
    url = settings.database_url
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url or url in {"sqlite://", "sqlite:///"}:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs.update(
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
        )
    engine = create_engine(url, **kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection, _record):  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def configure_database(url: str | None = None) -> Engine:
    """Create (or replace) the process-wide engine.

    Passing the same URL twice is a no-op.  Tests use this to bind to a
    throwaway database; production uses ``DATABASE_URL``.
    """
    global _engine, _session_factory, _engine_url
    target = get_settings(database_url=url).database_url
    with _lock:
        if _engine is not None and _engine_url == target:
            return _engine
        if _engine is not None:
            _engine.dispose()
        _engine = _build_engine(target)
        _session_factory = sessionmaker(
            bind=_engine, expire_on_commit=False, autoflush=False, future=True
        )
        _engine_url = target
        return _engine


def get_engine() -> Engine:
    with _lock:
        if _engine is None:
            return configure_database()
        return _engine


def get_session_factory() -> sessionmaker[Session]:
    with _lock:
        if _session_factory is None:
            configure_database()
        assert _session_factory is not None
        return _session_factory


@contextmanager
def session_scope(
    *, user_id: int | None = None, auth_username: str | None = None
) -> Iterator[Session]:
    """Transactional session: commit on success, roll back on error.

    On PostgreSQL the Row-Level Security identity is set transaction-locally
    with ``set_config(..., true)`` so pooled connections never retain another
    request's identity after commit/rollback.
    """
    session = get_session_factory()()
    try:
        if session.get_bind().dialect.name == "postgresql":
            session.execute(
                text(
                    "SELECT set_config('app.current_user_id', :user_id, true), "
                    "set_config('app.auth_username', :auth_username, true)"
                ),
                {
                    "user_id": str(user_id) if user_id is not None else "",
                    "auth_username": auth_username or "",
                },
            )
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional session."""
    with session_scope() as session:
        yield session


def reset_database() -> None:
    """Dispose the engine and clear cached state (used by tests)."""
    global _engine, _session_factory, _engine_url
    with _lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _session_factory = None
        _engine_url = None
