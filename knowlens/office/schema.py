# -*- coding: utf-8 -*-
"""Schema for Office document transactions and versions."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS office_documents(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  grant_id TEXT NOT NULL,
  path TEXT NOT NULL,
  format TEXT NOT NULL,
  current_version INTEGER DEFAULT 1,
  hash TEXT DEFAULT '',
  bytes INTEGER DEFAULT 0,
  created_at TEXT,
  updated_at TEXT,
  UNIQUE (grant_id, path)
);
CREATE INDEX IF NOT EXISTS idx_office_docs_user
  ON office_documents(user_id, updated_at);
CREATE TABLE IF NOT EXISTS office_versions(
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  backup_path TEXT DEFAULT '',
  hash TEXT DEFAULT '',
  bytes INTEGER DEFAULT 0,
  created_by TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_office_versions_doc
  ON office_versions(document_id, version DESC);
CREATE TABLE IF NOT EXISTS office_changesets(
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL,
  base_version INTEGER NOT NULL,
  status TEXT DEFAULT 'draft',
  ops JSON DEFAULT '[]',
  rejected JSON DEFAULT '[]',
  summary TEXT DEFAULT '',
  diff TEXT DEFAULT '',
  created_by TEXT DEFAULT '',
  created_at TEXT,
  committed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_office_changesets_doc
  ON office_changesets(document_id, created_at DESC);
CREATE TABLE IF NOT EXISTS office_templates(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '',
  version INTEGER DEFAULT 1, hash TEXT DEFAULT '', path TEXT DEFAULT '',
  placeholders JSON DEFAULT '[]', created_by TEXT DEFAULT '',
  created_at TEXT, updated_at TEXT,
  UNIQUE(name)
);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    cols = {row[1] for row in conn.execute(
        "PRAGMA table_info(office_changesets)")}
    if "rejected" not in cols:
        conn.execute("ALTER TABLE office_changesets "
                     "ADD COLUMN rejected JSON DEFAULT '[]'")
    conn.commit()