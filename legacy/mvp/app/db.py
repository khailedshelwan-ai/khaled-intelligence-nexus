"""SQLite persistence: connection management + versioned migrations.

SQLite (WAL mode, FTS5) was chosen over PostgreSQL for the MVP because it needs no
server, is fully reproducible on a single host, and supports full-text search natively.
All SQL lives behind this module so a Postgres backend can replace it later.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import get_settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_lock = threading.Lock()
_migrated: set[str] = set()


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def migrate(conn: sqlite3.Connection) -> list[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    done = []
    for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if f.stem in applied:
            continue
        conn.executescript(f.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_migrations VALUES (?, ?)", (f.stem, utcnow()))
        conn.commit()
        done.append(f.stem)
    return done


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    path = get_settings().db_path
    conn = _connect(path)
    key = str(path)
    if key not in _migrated:
        with _lock:
            if key not in _migrated:
                migrate(conn)
                _migrated.add(key)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def reset_migration_cache() -> None:
    _migrated.clear()


def rows(conn: sqlite3.Connection, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn: sqlite3.Connection, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def jdump(o: Any) -> str:
    return json.dumps(o, ensure_ascii=False, default=str)


def jload(s: str | None, default: Any = None) -> Any:
    if not s:
        return default
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return default


def audit(conn: sqlite3.Connection, actor: str | None, action: str, detail: Any = None) -> None:
    conn.execute(
        "INSERT INTO audit_log (ts, actor, action, detail) VALUES (?,?,?,?)",
        (utcnow(), actor, action, jdump(detail) if detail is not None else None),
    )
