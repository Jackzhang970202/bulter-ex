# -*- coding: utf-8 -*-
"""Durable local job queue."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL, kind TEXT DEFAULT 'ticket',
  payload JSON DEFAULT '{}', status TEXT DEFAULT 'queued',
  priority INTEGER DEFAULT 0, run_at TEXT, lease_until TEXT,
  worker_id TEXT DEFAULT '', attempts INTEGER DEFAULT 0,
  max_attempts INTEGER DEFAULT 3, last_error TEXT DEFAULT '',
  idempotency_key TEXT DEFAULT '', created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_claim
  ON jobs(status, run_at, priority);
CREATE INDEX IF NOT EXISTS idx_jobs_task
  ON jobs(task_id, status);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    conn.commit()
