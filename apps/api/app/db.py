"""Persistence.

PostgreSQL + pgvector is the primary database (SQLAlchemy engine, Alembic-applied SQL).
A SQLite file is used only when DATABASE_URL is empty or begins with sqlite — intended
for offline fallback and local experiments, not production.

Agents keep the MVP's SQL (qmark placeholders, lastrowid, INSERT OR IGNORE). This module
translates that dialect on Postgres (placeholders, RETURNING id, ON CONFLICT, instr→strpos).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from .config import get_settings

log = logging.getLogger("kin.db")

SQLITE_DIR = Path(__file__).parent / "migrations" / "sqlite"
POSTGRES_SQL = Path(__file__).parent / "migrations" / "postgres.sql"

ID_TABLES = {
    "investigations", "sources", "source_versions", "chunks", "entities", "entity_mentions",
    "relationships", "events", "claims", "claim_evidence", "findings", "agent_runs", "reports",
    "approvals", "audit_log", "documents", "hypotheses", "assessments", "alerts", "watchlists",
}

TRUNCATE_TABLES = """
audit_log, alerts, watchlists, assessments, hypotheses, documents,
claim_evidence, claims, events, relationships, entity_mentions, chunks,
findings, agent_runs, reports, approvals, investigation_sources,
source_versions, sources, entities, investigations
"""

_lock = threading.Lock()
_migrated: set[str] = set()
_engine: Engine | None = None
_engine_key: str | None = None


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def jdump(o: Any) -> str:
    return json.dumps(o, ensure_ascii=False, default=str)


def jload(s: Any, default: Any = None) -> Any:
    if s is None or s == "":
        return default
    if isinstance(s, (dict, list)):
        return s
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return default


def normalize_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def is_postgres(url: str | None = None) -> bool:
    url = url if url is not None else get_settings().resolved_database_url
    return url.startswith("postgres")


def get_engine() -> Engine:
    global _engine, _engine_key
    url = normalize_url(get_settings().resolved_database_url)
    if not url.startswith("postgresql"):
        url = "sqlite:///" + str(get_settings().db_path)
    if _engine is None or _engine_key != url:
        if _engine is not None:
            _engine.dispose()
        _engine = create_engine(url, pool_pre_ping=True, pool_size=8, max_overflow=16)
        _engine_key = url
    return _engine


def reset_migration_cache() -> None:
    global _engine, _engine_key
    _migrated.clear()
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _engine_key = None


class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class Cursor:
    def __init__(self, rows_: list[Row], lastrowid: int | None, rowcount: int):
        self._rows = rows_
        self._i = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchone(self):
        if self._i >= len(self._rows):
            return None
        row = self._rows[self._i]
        self._i += 1
        return row

    def fetchall(self):
        rest = self._rows[self._i:]
        self._i = len(self._rows)
        return rest


def _norm(value: Any) -> Any:
    if isinstance(value, memoryview):
        return bytes(value)
    return value


def _placeholders(sql: str) -> str:
    out: list[str] = []
    i = 0
    in_str = False
    while i < len(sql):
        c = sql[i]
        if in_str:
            out.append(c)
            if c == "'":
                if i + 1 < len(sql) and sql[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                in_str = False
            i += 1
            continue
        if c == "'":
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "?":
            out.append("%s")
            i += 1
            continue
        if c == "%":
            out.append("%%")
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def translate_sql(sql: str, *, returning: bool) -> str:
    """SQLite-shaped SQL → Postgres."""
    s = sql.strip().rstrip(";")
    s = re.sub(r"\binstr\s*\(", "strpos(", s, flags=re.IGNORECASE)
    if re.match(r"INSERT\s+OR\s+IGNORE\s+INTO\s+", s, re.I):
        s = re.sub(r"INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", s, count=1, flags=re.I)
        if "ON CONFLICT" not in s.upper():
            s += " ON CONFLICT DO NOTHING"
    if returning:
        m = re.match(r"INSERT\s+INTO\s+(\w+)", s, re.I)
        if m and m.group(1) in ID_TABLES and "RETURNING" not in s.upper():
            s += " RETURNING id"
    return _placeholders(s)


def _strip_leading_comments(stmt: str) -> str:
    lines = stmt.splitlines()
    i = 0
    while i < len(lines) and (not lines[i].strip() or lines[i].strip().startswith("--")):
        i += 1
    return "\n".join(lines[i:]).strip()


def split_sql(script: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_dollar = False
    in_str = False
    i = 0
    while i < len(script):
        if not in_str and script.startswith("$$", i):
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = script[i]
        if ch == "'" and not in_dollar:
            in_str = not in_str
            buf.append(ch)
            i += 1
            continue
        if ch == ";" and not in_dollar and not in_str:
            stmt = _strip_leading_comments("".join(buf))
            if stmt:
                parts.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = _strip_leading_comments("".join(buf))
    if tail:
        parts.append(tail)
    return parts


class PgConnection:
    dialect = "postgres"

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params: tuple | list = ()):
        translated = translate_sql(sql, returning=True)
        wants_returning = translated.rstrip().upper().endswith("RETURNING ID") and "RETURNING" not in sql.upper()
        cur = self.raw.cursor()
        seq = tuple(params) if params else ()
        try:
            if seq:
                cur.execute(translated, seq)
            else:
                cur.execute(translated)
        except Exception:
            log.error("SQL failed: %s", translated[:800])
            cur.close()
            raise
        lastrowid = None
        data: list[Row] = []
        if wants_returning:
            rec = cur.fetchone()
            if rec:
                lastrowid = int(rec[0])
            rowcount = 1 if rec else 0
        elif cur.description:
            cols = [d[0] for d in cur.description]
            data = [Row((c, _norm(v)) for c, v in zip(cols, rec)) for rec in cur.fetchall()]
            rowcount = len(data)
        else:
            rowcount = cur.rowcount if cur.rowcount is not None else -1
        cur.close()
        return Cursor(data, lastrowid, rowcount)

    def executemany(self, sql: str, seq):
        translated = translate_sql(sql, returning=False)
        cur = self.raw.cursor()
        try:
            cur.executemany(translated, [tuple(p) for p in seq])
        except Exception:
            log.error("SQL executemany failed: %s", translated[:800])
            cur.close()
            raise
        rowcount = cur.rowcount if cur.rowcount is not None else -1
        cur.close()
        return Cursor([], None, rowcount)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()


def _sqlite_connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.dialect = "sqlite"  # type: ignore[attr-defined]
    return conn


def _apply_sqlite(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    applied = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    for f in sorted(SQLITE_DIR.glob("*.sql")):
        if f.stem in applied:
            continue
        conn.executescript(f.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_migrations VALUES (?, ?)", (f.stem, utcnow()))
        conn.commit()


def _apply_postgres(conn: PgConnection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    if row(conn, "SELECT version FROM schema_migrations WHERE version=?", ("001_schema",)):
        return
    script = POSTGRES_SQL.read_text(encoding="utf-8")
    # Execute on the raw cursor so DDL is not rewritten as a DML RETURNING statement.
    raw_cur = conn.raw.cursor()
    try:
        for stmt in split_sql(script):
            raw_cur.execute(stmt)
    except Exception:
        raw_cur.close()
        raise
    raw_cur.close()
    conn.execute("INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)", ("001_schema", utcnow()))


def ensure_schema() -> None:
    """Apply migrations on a dedicated connection and commit before any request work."""
    key = get_settings().resolved_database_url
    if key in _migrated:
        return
    with _lock:
        if key in _migrated:
            return
        if is_postgres():
            raw = get_engine().raw_connection()
            conn = PgConnection(raw)
            try:
                _apply_postgres(conn)
                raw.commit()
            except Exception:
                raw.rollback()
                raise
            finally:
                raw.close()
        else:
            conn = _sqlite_connect(get_settings().db_path)
            try:
                _apply_sqlite(conn)
                conn.commit()
            finally:
                conn.close()
        _migrated.add(key)


@contextmanager
def get_conn() -> Iterator[Any]:
    ensure_schema()
    if is_postgres():
        raw = get_engine().raw_connection()
        conn = PgConnection(raw)
        try:
            yield conn
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()
        return
    conn = _sqlite_connect(get_settings().db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(conn, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def row(conn, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def audit(conn, actor: str | None, action: str, detail: Any = None) -> None:
    conn.execute(
        "INSERT INTO audit_log (ts, actor, action, detail) VALUES (?,?,?,?)",
        (utcnow(), actor, action, jdump(detail) if detail is not None else None),
    )


def truncate_all(conn) -> None:
    if getattr(conn, "dialect", "sqlite") == "postgres":
        conn.execute(f"TRUNCATE TABLE {TRUNCATE_TABLES} RESTART IDENTITY CASCADE")
    else:
        conn.execute("PRAGMA foreign_keys=OFF")
        for name in TRUNCATE_TABLES.replace("\n", " ").split(","):
            name = name.strip()
            if name:
                conn.execute(f"DELETE FROM {name}")
        conn.execute("PRAGMA foreign_keys=ON")
