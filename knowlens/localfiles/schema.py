# -*- coding: utf-8 -*-
"""Schema for locally granted folders, file versions and recycle bin."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS local_grants(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  tenant_id TEXT DEFAULT 't_default',
  root TEXT NOT NULL,
  label TEXT DEFAULT '',
  mode TEXT DEFAULT 'read,write,delete,watch',
  status TEXT DEFAULT 'active',
  expires_at TEXT DEFAULT '',
  created_at TEXT,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_local_grants_user
  ON local_grants(user_id, status, created_at);
CREATE TABLE IF NOT EXISTS local_file_versions(
  id TEXT PRIMARY KEY,
  grant_id TEXT NOT NULL,
  user_id TEXT DEFAULT '',
  path TEXT NOT NULL,
  hash TEXT NOT NULL,
  bytes INTEGER DEFAULT 0,
  backup_path TEXT DEFAULT '',
  action TEXT DEFAULT 'write',
  reason TEXT DEFAULT '',
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_local_versions_file
  ON local_file_versions(grant_id, path, created_at);
CREATE TABLE IF NOT EXISTS local_recycle(
  id TEXT PRIMARY KEY,
  grant_id TEXT NOT NULL,
  user_id TEXT DEFAULT '',
  path TEXT NOT NULL,
  recycle_path TEXT NOT NULL,
  bytes INTEGER DEFAULT 0,
  created_at TEXT,
  restored_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_local_recycle_grant
  ON local_recycle(grant_id, created_at);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    cols = {row[1] for row in conn.execute(
        "PRAGMA table_info(local_grants)")}
    if "tenant_id" not in cols:
        conn.execute("ALTER TABLE local_grants ADD COLUMN tenant_id "
                     "TEXT DEFAULT 't_default'")
    conn.commit()