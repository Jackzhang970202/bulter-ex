# -*- coding: utf-8 -*-
"""Model provider, model catalog and usage tables."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS llm_providers(
  id TEXT PRIMARY KEY, tenant_id TEXT DEFAULT 't_default',
  name TEXT NOT NULL, kind TEXT DEFAULT 'openai',
  base_url TEXT DEFAULT '', protocol TEXT DEFAULT 'openai',
  source TEXT DEFAULT 'db', enabled INTEGER DEFAULT 1,
  created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_llm_providers_tenant
  ON llm_providers(tenant_id, enabled);
CREATE TABLE IF NOT EXISTS llm_credentials(
  provider_id TEXT PRIMARY KEY, secret_enc TEXT DEFAULT '',
  key_version INTEGER DEFAULT 1, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS llm_models(
  id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, model TEXT NOT NULL,
  label TEXT DEFAULT '', capabilities JSON DEFAULT '[]',
  context_window INTEGER DEFAULT 0, max_output INTEGER DEFAULT 0,
  price_in REAL DEFAULT 0, price_out REAL DEFAULT 0,
  enabled INTEGER DEFAULT 1, created_at TEXT,
  UNIQUE(provider_id, model)
);
CREATE TABLE IF NOT EXISTS llm_usage(
  id TEXT PRIMARY KEY, tenant_id TEXT DEFAULT 't_default',
  user_id TEXT DEFAULT '', task_id TEXT DEFAULT '',
  provider_id TEXT DEFAULT '', model TEXT DEFAULT '',
  in_tokens INTEGER DEFAULT 0, out_tokens INTEGER DEFAULT 0,
  cost REAL DEFAULT 0, currency TEXT DEFAULT 'USD', created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_llm_usage_tenant
  ON llm_usage(tenant_id, created_at);
CREATE TABLE IF NOT EXISTS llm_budgets(
  tenant_id TEXT PRIMARY KEY,
  daily_tokens INTEGER DEFAULT 0,
  updated_at TEXT
);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    conn.commit()
