# -*- coding: utf-8 -*-
"""DLP policy storage."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS dlp_policies(
  tenant_id TEXT PRIMARY KEY,
  mode TEXT DEFAULT 'redact',
  types JSON DEFAULT '["id_card","phone","bank_card"]',
  enabled INTEGER DEFAULT 0,
  updated_at TEXT
);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    conn.commit()