# -*- coding: utf-8 -*-
"""Optional PostgreSQL identity store (shared accounts/sessions across nodes).

Configure with KNOWLENS_PG_HOST/PORT/DB/USER/PASSWORD and
KNOWLENS_PG_SCHEMA (default askbi_table). When not configured every helper
reports ``enabled() == False`` and callers fall back to SQLite.
"""
import os
import re

SCHEMA_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


def config():
    return {
        "host": os.environ.get("KNOWLENS_PG_HOST") or "",
        "port": int(os.environ.get("KNOWLENS_PG_PORT") or 5432),
        "dbname": os.environ.get("KNOWLENS_PG_DB") or "postgres",
        "user": os.environ.get("KNOWLENS_PG_USER") or "postgres",
        "password": os.environ.get("KNOWLENS_PG_PASSWORD") or "",
        "schema": os.environ.get("KNOWLENS_PG_SCHEMA") or "askbi_table",
    }


def enabled():
    cfg = config()
    return bool(cfg["host"] and cfg["user"] and cfg["dbname"])


def _check_schema(schema):
    if not SCHEMA_RE.match(schema or ""):
        raise ValueError("非法 PG schema: " + str(schema))
    return schema


def connect():
    import psycopg2
    cfg = config()
    _check_schema(cfg["schema"])
    conn = psycopg2.connect(host=cfg["host"], port=cfg["port"],
                            dbname=cfg["dbname"], user=cfg["user"],
                            password=cfg["password"], connect_timeout=10)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute('CREATE SCHEMA IF NOT EXISTS "%s"' % cfg["schema"])
        cur.execute('SET search_path TO "%s", public' % cfg["schema"])
    return conn


DDL = """
CREATE TABLE IF NOT EXISTS id_users(
  id TEXT PRIMARY KEY, email TEXT, name TEXT, role TEXT,
  active INTEGER DEFAULT 1, updated_at TEXT);
CREATE TABLE IF NOT EXISTS id_tenants(
  id TEXT PRIMARY KEY, name TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS id_memberships(
  id TEXT PRIMARY KEY, tenant_id TEXT, user_id TEXT, role TEXT,
  status TEXT, updated_at TEXT, UNIQUE (tenant_id, user_id));
CREATE TABLE IF NOT EXISTS id_sessions(
  id TEXT PRIMARY KEY, user_id TEXT, tenant_id TEXT, token_hash TEXT,
  device TEXT, ip TEXT, created_at TEXT, expires_at TEXT,
  revoked_at TEXT);
CREATE INDEX IF NOT EXISTS idx_id_sessions_hash ON id_sessions(token_hash);
"""


def ensure_schema():
    if not enabled():
        return False
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(DDL)
    return True


def health():
    if not enabled():
        return {"enabled": False, "ok": False}
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return {"enabled": True, "ok": True, "schema": config()["schema"]}
    except Exception as exc:
        return {"enabled": True, "ok": False, "error": str(exc)[:200]}
