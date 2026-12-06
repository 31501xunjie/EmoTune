"""Small DB-API layer for the SQLite demo and the agreed PostgreSQL schema."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3


ROOT = Path(__file__).resolve().parent


class Database:
    def __init__(self, url=None):
        self.url = url or os.getenv("EMOTUNE_DATABASE_URL", "sqlite:///./emotune_demo.db")
        self.is_postgres = self.url.startswith(("postgresql://", "postgres://"))

    def _connect(self):
        if self.is_postgres:
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError("PostgreSQL needs psycopg; install requirements-postgres.txt") from exc
            return psycopg.connect(self.url, row_factory=dict_row)

        if not self.url.startswith("sqlite:///"):
            raise ValueError("EMOTUNE_DATABASE_URL must start with sqlite:/// or postgresql://")
        name = self.url[len("sqlite:///"):]
        if name == ":memory:":
            path = ":memory:"
        else:
            path = Path(name)
            if not path.is_absolute():
                path = (Path.cwd() / path).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            path = str(path)
        conn = sqlite3.connect(path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        return conn

    def execute(self, conn, query, params=()):
        if self.is_postgres:
            query = query.replace("?", "%s")
        return conn.execute(query, params)

    def insert_id(self, conn, query, params, column):
        if self.is_postgres:
            row = self.execute(conn, query.rstrip().rstrip(";") + f" RETURNING {column}", params).fetchone()
            return row[column]
        return self.execute(conn, query, params).lastrowid

    def json_value(self, value):
        if self.is_postgres:
            from psycopg.types.json import Jsonb
            return Jsonb(value)
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    @contextmanager
    def transaction(self):
        conn = self._connect()
        try:
            if not self.is_postgres:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def read(self):
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    def init_demo_schema(self):
        if self.is_postgres:
            raise RuntimeError("Apply the PostgreSQL schema before starting the service")
        if self.url.endswith(":memory:"):
            raise RuntimeError("Use a temporary SQLite file; each request opens its own connection")
        conn = self._connect()
        try:
            conn.executescript((ROOT.parent / "database/test_schema.sql").read_text(encoding="utf-8"))
        finally:
            conn.close()
