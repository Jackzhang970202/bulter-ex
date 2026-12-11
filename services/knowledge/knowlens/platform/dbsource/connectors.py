# -*- coding: utf-8 -*-
"""Database connectors.

Drivers are imported lazily so the sidecar can start without them. Every
connection is opened read-only, used for one operation and closed again.
"""
from __future__ import annotations

import datetime as dt
import time
from contextlib import contextmanager
from decimal import Decimal

DEFAULT_CONNECT_TIMEOUT = 10
DEFAULT_STATEMENT_TIMEOUT_MS = 30_000


class DbError(Exception):
    """A database error with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class DriverMissing(DbError):
    def __init__(self, dialect: str, package: str):
        super().__init__(
            "DB_DRIVER_MISSING",
            f"当前安装包未包含 {dialect} 驱动（{package}），请安装完整版本",
        )


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<{len(value)} bytes>"
    return value


def _clamp(value, low, high, default):
    try:
        number = int(value)
    except Exception:
        return default
    return max(low, min(high, number))


class BaseConnector:
    dialect = ""

    def __init__(self, config: dict):
        self.config = dict(config or {})
        self.host = str(self.config.get("host") or "").strip()
        self.port = int(self.config.get("port") or 0)
        self.database = str(self.config.get("database") or "").strip()
        self.schema = str(self.config.get("schema_name") or "").strip()
        self.username = str(self.config.get("username") or "").strip()
        self.password = str(self.config.get("password") or "")
        self.options = dict(self.config.get("options") or {})
        self.connect_timeout = _clamp(
            self.options.get("connect_timeout"), 1, 60,
            DEFAULT_CONNECT_TIMEOUT,
        )
        self.timeout_ms = _clamp(
            self.options.get("timeout_ms"), 1000, 120_000,
            DEFAULT_STATEMENT_TIMEOUT_MS,
        )

    @contextmanager
    def connection(self, timeout_ms: int | None = None):
        raise NotImplementedError

    def test(self) -> dict:
        raise NotImplementedError

    def query(self, sql: str, max_rows: int = 200,
              timeout_ms: int | None = None) -> dict:
        started = time.time()
        limit = _clamp(max_rows, 1, 5000, 200)
        with self.connection(timeout_ms) as conn:
            cur = conn.cursor()
            try:
                cur.execute(sql)
                if cur.description is None:
                    raise DbError("SQL_REJECTED", "只允许执行查询语句")
                columns = [str(desc[0]) for desc in cur.description]
                rows = cur.fetchmany(limit + 1)
                truncated = len(rows) > limit
                rows = rows[:limit]
                return {
                    "columns": columns,
                    "rows": [[_jsonable(v) for v in row] for row in rows],
                    "row_count": len(rows),
                    "truncated": truncated,
                    "ms": int((time.time() - started) * 1000),
                }
            finally:
                try:
                    conn.rollback()
                except Exception:
                    pass


class PostgresConnector(BaseConnector):
    dialect = "postgres"

    @contextmanager
    def connection(self, timeout_ms: int | None = None):
        try:
            import psycopg2
        except ImportError as exc:  # pragma: no cover - packaging guard
            raise DriverMissing("PostgreSQL", "psycopg2-binary") from exc

        timeout = _clamp(timeout_ms or self.timeout_ms, 1000, 120_000,
                         DEFAULT_STATEMENT_TIMEOUT_MS)
        kwargs = {
            "host": self.host,
            "port": self.port,
            "dbname": self.database,
            "user": self.username,
            "password": self.password,
            "connect_timeout": self.connect_timeout,
            "application_name": "KnowLens",
            "options": (
                f"-c statement_timeout={timeout} "
                "-c default_transaction_read_only=on"
            ),
        }
        sslmode = str(self.options.get("sslmode") or "").strip()
        if sslmode:
            kwargs["sslmode"] = sslmode
        conn = None
        try:
            conn = psycopg2.connect(**kwargs)
            conn.set_session(readonly=True, autocommit=False)
            yield conn
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def test(self) -> dict:
        started = time.time()
        with self.connection(10_000) as conn:
            cur = conn.cursor()
            cur.execute("SELECT version()")
            version = str(cur.fetchone()[0])
        return {
            "ok": True,
            "version": version,
            "latency_ms": int((time.time() - started) * 1000),
        }


class MySQLConnector(BaseConnector):
    dialect = "mysql"

    @contextmanager
    def connection(self, timeout_ms: int | None = None):
        try:
            import pymysql
        except ImportError as exc:  # pragma: no cover - packaging guard
            raise DriverMissing("MySQL", "PyMySQL") from exc

        timeout = _clamp(timeout_ms or self.timeout_ms, 1000, 120_000,
                         DEFAULT_STATEMENT_TIMEOUT_MS)
        kwargs = {
            "host": self.host,
            "port": self.port,
            "user": self.username,
            "password": self.password,
            "database": self.database or None,
            "connect_timeout": self.connect_timeout,
            "charset": str(self.options.get("charset") or "utf8mb4"),
            "autocommit": False,
        }
        ssl = self.options.get("ssl")
        if ssl:
            kwargs["ssl"] = ssl if isinstance(ssl, dict) else {"ssl": True}
        conn = None
        try:
            conn = pymysql.connect(**kwargs)
            cur = conn.cursor()
            try:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
            except Exception:
                pass
            try:
                cur.execute(f"SET SESSION MAX_EXECUTION_TIME={timeout}")
            except Exception:
                # MariaDB / old MySQL may not support this variable.
                pass
            yield conn
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def test(self) -> dict:
        started = time.time()
        with self.connection(10_000) as conn:
            cur = conn.cursor()
            cur.execute("SELECT VERSION()")
            version = str(cur.fetchone()[0])
        return {
            "ok": True,
            "version": version,
            "latency_ms": int((time.time() - started) * 1000),
        }


CONNECTORS = {
    "postgres": PostgresConnector,
    "pgsql": PostgresConnector,
    "postgresql": PostgresConnector,
    "mysql": MySQLConnector,
}


def create_connector(config: dict) -> BaseConnector:
    dialect = str(config.get("dialect") or "").strip().lower()
    cls = CONNECTORS.get(dialect)
    if not cls:
        raise DbError("DB_UNSUPPORTED", f"暂不支持的数据库类型: {dialect}")
    return cls(config)