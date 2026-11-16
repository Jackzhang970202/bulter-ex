# -*- coding: utf-8 -*-
"""Schema for the workspace code index."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS code_index(
  id TEXT PRIMARY KEY, grant_id TEXT NOT NULL, path TEXT NOT NULL,
  symbol TEXT NOT NULL, kind TEXT DEFAULT '', line INTEGER DEFAULT 0,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_code_index_grant
  ON code_index(grant_id, path);
CREATE INDEX IF NOT EXISTS idx_code_index_symbol
  ON code_index(grant_id, symbol);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    conn.commit()