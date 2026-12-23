#!/usr/bin/env python3
"""Safely copy DevHub SQLite data into a PostgreSQL database.

The script is read-only with respect to the SQLite source, idempotent on the
target (``ON CONFLICT DO NOTHING`` by default), and never deletes target rows.
It refuses to run against the legacy 22-table DevHub database.

Examples:
    # Inspect without writing (rolls back at the end)
    python scripts/migrate_sqlite_to_postgres.py --sqlite-path ./devhub.db --dry-run

    # Import into an empty, migrated PostgreSQL database
    DATABASE_URL=postgresql://... python scripts/migrate_sqlite_to_postgres.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import Boolean, DateTime, Integer, create_engine, inspect, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402
from sqlalchemy.sql import case  # noqa: E402

from devhub.config import get_settings  # noqa: E402
from devhub.orm import (  # noqa: E402
    AgentRun,
    Evaluation,
    GithubRepo,
    Project,
    Task,
    User,
    Workspace,
)

TABLE_MODELS = [
    ("users", User),
    ("workspaces", Workspace),
    ("projects", Project),
    ("tasks", Task),
    ("agent_runs", AgentRun),
    ("evaluations", Evaluation),
    ("github_repos", GithubRepo),
]
TABLE_NAMES = [name for name, _ in TABLE_MODELS]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _open_sqlite(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


def _validate_sqlite(connection: sqlite3.Connection) -> None:
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise RuntimeError(f"SQLite integrity check failed: {integrity}")
    orphans = connection.execute("PRAGMA foreign_key_check").fetchall()
    if orphans:
        raise RuntimeError(f"SQLite has {len(orphans)} orphaned foreign-key rows; refusing to migrate")
    existing = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    missing = [name for name in TABLE_NAMES if name not in existing]
    if missing:
        raise RuntimeError(f"SQLite is missing expected tables: {', '.join(missing)}")


def _parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, (int, float)):
        parsed = datetime.fromtimestamp(value, tz=timezone.utc)
    else:
        raw = str(value).strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
            for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    parsed = datetime.strptime(raw, fmt)
                    break
                except ValueError:
                    continue
            if parsed is None:
                raise ValueError(f"Unsupported timestamp value: {value!r}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _convert_value(column, value: Any) -> Any:
    if value is None:
        return None
    if isinstance(column.type, Boolean):
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "t", "yes", "on"}
        return bool(value)
    if isinstance(column.type, DateTime):
        return _parse_datetime(value)
    if isinstance(column.type, Integer):
        return int(value)
    return value


def _source_rows(connection: sqlite3.Connection, table_name: str) -> list[sqlite3.Row]:
    return connection.execute(f'SELECT * FROM "{table_name}" ORDER BY id').fetchall()


def _converted_rows(connection: sqlite3.Connection, table) -> tuple[list[dict], list[str]]:
    rows = _source_rows(connection, table.name)
    expected = [column.name for column in table.columns]
    converted: list[dict] = []
    extra_columns: set[str] = set()
    for row in rows:
        keys = set(row.keys())
        extra_columns.update(keys - set(expected))
        converted.append(
            {
                column.name: _convert_value(column, row[column.name])
                if column.name in keys
                else None
                for column in table.columns
            }
        )
    return converted, sorted(extra_columns)


def _write_archive(connection: sqlite3.Connection, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        table_name: [dict(row) for row in _source_rows(connection, table_name)]
        for table_name in TABLE_NAMES
    }
    file_descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)
    os.chmod(path, 0o600)


def _normalized(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return value


def _verify(connection, source: dict[str, dict[int, dict]], report: dict) -> bool:
    ok = True
    for table_name, model in TABLE_MODELS:
        table = model.__table__
        ids = list(source[table_name])
        target_rows: dict[int, dict] = {}
        if ids:
            rows = connection.execute(
                table.select().where(table.c.id.in_(ids))
            ).mappings()
            target_rows = {row["id"]: dict(row) for row in rows}

        missing = [row_id for row_id in ids if row_id not in target_rows]
        if missing:
            ok = False
            report["tables"][table_name]["missing_in_target"] = missing[:20]

        mismatched = []
        for row_id, source_row in source[table_name].items():
            target_row = target_rows.get(row_id)
            if target_row is None:
                continue
            for column in table.columns:
                name = column.name
                if name == "password_hash":
                    target_hash = target_row.get(name)
                    if target_hash != source_row.get(name) and not (
                        target_hash or ""
                    ).startswith("scrypt-v1$"):
                        mismatched.append([row_id, name])
                    continue
                if _normalized(target_row.get(name)) != _normalized(source_row.get(name)):
                    mismatched.append([row_id, name])
        if mismatched:
            ok = False
            report["tables"][table_name]["mismatched"] = mismatched[:20]

        extra = sorted(set(target_rows) - set(ids))
        if extra:
            report["tables"][table_name]["extra_in_target"] = extra[:20]
    return ok


def _reset_sequences(connection, report: dict) -> None:
    for table_name in TABLE_NAMES:
        connection.execute(
            text(
                "SELECT setval(pg_get_serial_sequence(:table, 'id'), "
                "COALESCE((SELECT MAX(id) FROM " + table_name + "), 1), "
                "(SELECT COUNT(*) > 0 FROM " + table_name + "))"
            ),
            {"table": table_name},
        )
        report["sequences_reset"].append(table_name)


def _target_engine(database_url: str) -> Engine:
    settings = get_settings(database_url=database_url)
    if not settings.database_url.startswith("postgresql"):
        raise RuntimeError("Target must be PostgreSQL; SQLite is only the source")
    return create_engine(settings.database_url, poolclass=NullPool)


def _guard_target(connection, allow_unknown_revision: bool) -> None:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    if "organizations" in tables:
        raise RuntimeError(
            "Refusing to import into the legacy 22-table DevHub database; it must stay untouched"
        )
    missing = [name for name in TABLE_NAMES if name not in tables]
    if missing:
        raise RuntimeError(
            "Target schema is not migrated; run 'alembic upgrade head' first. "
            f"Missing: {', '.join(missing)}"
        )
    if "alembic_version" in tables:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if revision and revision != "0001_current_app" and not allow_unknown_revision:
            raise RuntimeError(
                f"Target is at unexpected Alembic revision {revision!r}; refusing to import"
            )


def migrate(
    sqlite_path: Path,
    database_url: str,
    *,
    dry_run: bool = False,
    archive_path: Path | None = None,
    report_path: Path | None = None,
    mode: str = "insert",
    allow_unknown_revision: bool = False,
) -> dict:
    sqlite_connection = _open_sqlite(sqlite_path)
    report: dict[str, Any] = {
        "source": str(sqlite_path),
        "source_sha256": _sha256(sqlite_path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dry_run": dry_run,
        "mode": mode,
        "tables": {name: {"source_rows": 0, "inserted": 0, "updated": 0, "skipped": 0} for name in TABLE_NAMES},
        "sequences_reset": [],
        "archive": str(archive_path) if archive_path else None,
        "verified": False,
    }

    try:
        _validate_sqlite(sqlite_connection)
        if archive_path is not None:
            _write_archive(sqlite_connection, archive_path)

        source: dict[str, dict[int, dict]] = {}
        for table_name, model in TABLE_MODELS:
            rows, extra = _converted_rows(sqlite_connection, model.__table__)
            source[table_name] = {row["id"]: row for row in rows}
            report["tables"][table_name]["source_rows"] = len(rows)
            if extra:
                report["tables"][table_name]["ignored_source_columns"] = extra

        engine = _target_engine(database_url)
        report["target"] = engine.url.render_as_string(hide_password=True)
        try:
            with engine.connect() as connection:
                _guard_target(connection, allow_unknown_revision)
                connection.rollback()
                transaction = connection.begin()
                try:
                    for table_name, model in TABLE_MODELS:
                        table = model.__table__
                        rows = list(source[table_name].values())
                        if not rows:
                            continue
                        if connection.dialect.name == "postgresql":
                            from sqlalchemy.dialects.postgresql import insert as dialect_insert
                        else:  # pragma: no cover - target is validated as PostgreSQL
                            from sqlalchemy.dialects.sqlite import insert as dialect_insert

                        statement = dialect_insert(table)
                        if mode == "upsert":
                            update_columns = {
                                column.name: statement.excluded[column.name]
                                for column in table.columns
                                if column.name != "id"
                            }
                            if table_name == "users":
                                update_columns["password_hash"] = case(
                                    (
                                        table.c.password_hash.like("scrypt-v1$%"),
                                        table.c.password_hash,
                                    ),
                                    else_=statement.excluded.password_hash,
                                )
                            statement = statement.on_conflict_do_update(
                                index_elements=["id"], set_=update_columns
                            )
                        else:
                            statement = statement.on_conflict_do_nothing()

                        for row in rows:
                            existed = False
                            if mode == "upsert":
                                existed = (
                                    connection.execute(
                                        table.select()
                                        .with_only_columns(table.c.id)
                                        .where(table.c.id == row["id"])
                                    ).first()
                                    is not None
                                )
                            result = connection.execute(statement, row)
                            if result.rowcount:
                                key = "updated" if existed else "inserted"
                                report["tables"][table_name][key] += 1
                            else:
                                report["tables"][table_name]["skipped"] += 1

                    report["verified"] = _verify(connection, source, report)
                    if dry_run:
                        transaction.rollback()
                    else:
                        _reset_sequences(connection, report)
                        transaction.commit()
                except Exception:
                    transaction.rollback()
                    raise
        finally:
            engine.dispose()
    finally:
        sqlite_connection.close()

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sqlite-path", default=os.getenv("DEVHUB_DB_PATH", "./devhub.db"))
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--dry-run", action="store_true", help="Perform and verify, then roll back")
    parser.add_argument("--mode", choices=["insert", "upsert"], default="insert")
    parser.add_argument("--no-archive", action="store_true", help="Do not write a JSON safety archive")
    parser.add_argument("--archive-dir", default="backups")
    parser.add_argument("--report", help="Write a JSON migration report to this path")
    parser.add_argument(
        "--allow-unknown-revision",
        action="store_true",
        help="Import even if alembic_version is not the current head (never for the legacy DB)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if not args.database_url:
        print("error: DATABASE_URL (or --database-url) is required", file=sys.stderr)
        return 2

    sqlite_path = Path(args.sqlite_path)
    archive_path = None
    if not args.no_archive and not args.dry_run:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive_path = Path(args.archive_dir) / f"devhub-sqlite-{stamp}.json"

    report = migrate(
        sqlite_path,
        args.database_url,
        dry_run=args.dry_run,
        archive_path=archive_path,
        report_path=Path(args.report) if args.report else None,
        mode=args.mode,
        allow_unknown_revision=args.allow_unknown_revision,
    )

    print(f"source: {report['source']} (sha256 {report['source_sha256']})")
    print(f"target: {report['target']}")
    for table_name, stats in report["tables"].items():
        print(
            f"  {table_name:16} source={stats['source_rows']:4} "
            f"inserted={stats['inserted']:4} updated={stats['updated']:4} "
            f"skipped={stats['skipped']:4}"
        )
    if report["archive"]:
        print(f"archive: {report['archive']} (contains password hashes; mode 0600)")
    if not report["verified"]:
        print("verification: FAILED (see report)", file=sys.stderr)
        return 1
    print("verification: OK" + (" (dry run rolled back)" if report["dry_run"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
