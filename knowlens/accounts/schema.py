# -*- coding: utf-8 -*-
"""Accounts, tenants, sessions and API keys."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS auth_tenants(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, plan TEXT DEFAULT 'team',
  status TEXT DEFAULT 'active', created_at TEXT
);
CREATE TABLE IF NOT EXISTS auth_memberships(
  id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, user_id TEXT NOT NULL,
  role TEXT DEFAULT 'viewer', status TEXT DEFAULT 'active', created_at TEXT,
  UNIQUE (tenant_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_auth_memberships_user
  ON auth_memberships(user_id, status);
CREATE TABLE IF NOT EXISTS auth_sessions(
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, tenant_id TEXT NOT NULL,
  token_hash TEXT NOT NULL, device TEXT DEFAULT '', ip TEXT DEFAULT '',
  created_at TEXT, expires_at TEXT, revoked_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_hash
  ON auth_sessions(token_hash, revoked_at);
CREATE TABLE IF NOT EXISTS auth_api_keys(
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, tenant_id TEXT NOT NULL,
  name TEXT DEFAULT '', key_hash TEXT NOT NULL, scopes TEXT DEFAULT '',
  created_at TEXT, expires_at TEXT, revoked_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS auth_attempts(
  key TEXT PRIMARY KEY, count INTEGER DEFAULT 0, locked_until TEXT DEFAULT '',
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS auth_devices(
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, name TEXT DEFAULT '',
  os TEXT DEFAULT '', fingerprint TEXT DEFAULT '',
  trusted INTEGER DEFAULT 0, last_seen_at TEXT, revoked_at TEXT DEFAULT ''
);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(pf_users)")}
    if "password_hash" not in cols:
        conn.execute("ALTER TABLE pf_users ADD COLUMN password_hash TEXT DEFAULT ''")
    if "last_login_at" not in cols:
        conn.execute("ALTER TABLE pf_users ADD COLUMN last_login_at TEXT DEFAULT ''")
    if "mfa_secret" not in cols:
        conn.execute("ALTER TABLE pf_users ADD COLUMN mfa_secret TEXT DEFAULT ''")
    if "mfa_enabled" not in cols:
        conn.execute("ALTER TABLE pf_users ADD COLUMN mfa_enabled INTEGER DEFAULT 0")
    rows = conn.execute("SELECT id,name,role FROM pf_users").fetchall()
    now = __import__("knowlens.platform.services", fromlist=["now"]).now()
    conn.execute("INSERT OR IGNORE INTO auth_tenants(id,name,plan,status,created_at) "
                 "VALUES('t_default','默认空间','team','active',?)", (now,))
    role_map = {"admin": "owner", "editor": "editor", "viewer": "viewer"}
    for row in rows:
        uid, name, role = row[0], row[1], row[2]
        rid = "mb_" + uid
        conn.execute(
            "INSERT OR IGNORE INTO auth_memberships(id,tenant_id,user_id,role,status,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (rid, "t_default", uid, role_map.get(role, "viewer"), "active", now))
    conn.commit()
