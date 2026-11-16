# -*- coding: utf-8 -*-
"""Orchestrator tables: tickets, lifecycle events, triggers, connectors, outbox."""
from .. import db

DDL = """
CREATE TABLE IF NOT EXISTS orch_tickets(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, goal TEXT NOT NULL,
  tenant_id TEXT DEFAULT 't_default',
  user_id TEXT DEFAULT '', status TEXT DEFAULT 'queued',
  profile TEXT DEFAULT 'worker',
  agent_id TEXT DEFAULT '', skill_ids JSON DEFAULT '[]',
  space_id TEXT DEFAULT '', kb_ids JSON DEFAULT '[]',
  file_ids JSON DEFAULT '[]', project_id TEXT DEFAULT '',
  workspace TEXT DEFAULT '',
  connector_id TEXT DEFAULT '', trigger_id TEXT DEFAULT '',
  approval_mode TEXT DEFAULT 'auto', mode TEXT DEFAULT 'craft',
  model TEXT DEFAULT '', origin TEXT DEFAULT 'manual',
  origin_ref TEXT DEFAULT '', session_id TEXT DEFAULT '',
  progress TEXT DEFAULT '', output TEXT DEFAULT '', error TEXT DEFAULT '',
  pending_reply TEXT DEFAULT '',
  tokens_in INTEGER DEFAULT 0, tokens_out INTEGER DEFAULT 0,
  ms INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0,
  created_at TEXT, updated_at TEXT, started_at TEXT, finished_at TEXT);
CREATE TABLE IF NOT EXISTS orch_comments(
  id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL,
  tenant_id TEXT DEFAULT 't_default', user_id TEXT DEFAULT '',
  author TEXT DEFAULT '', body TEXT NOT NULL, created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_orch_comments_ticket
  ON orch_comments(ticket_id, created_at);
CREATE TABLE IF NOT EXISTS orch_shares(
  id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL,
  token_hash TEXT NOT NULL, created_by TEXT DEFAULT '',
  password_hash TEXT DEFAULT '',
  expires_at TEXT DEFAULT '', revoked_at TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_orch_shares_token
  ON orch_shares(token_hash);
CREATE TABLE IF NOT EXISTS orch_event_keys(
  key TEXT PRIMARY KEY, event TEXT DEFAULT '', created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_notifications(
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, ticket_id TEXT DEFAULT '',
  comment_id TEXT DEFAULT '', kind TEXT DEFAULT 'mention',
  body TEXT DEFAULT '', read_at TEXT DEFAULT '', created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_orch_notify_user
  ON orch_notifications(user_id, read_at);
CREATE TABLE IF NOT EXISTS orch_projects(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '',
  tenant_id TEXT DEFAULT 't_default', created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_remote_channels(
  id TEXT PRIMARY KEY, name TEXT, kind TEXT DEFAULT 'generic',
  owner_id TEXT DEFAULT '', token TEXT, reply_url TEXT DEFAULT '',
  secret TEXT DEFAULT '', enabled INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_remote_messages(
  id TEXT PRIMARY KEY, channel_id TEXT, external_user TEXT DEFAULT '',
  external_id TEXT DEFAULT '', text TEXT DEFAULT '', reply TEXT DEFAULT '',
  status TEXT DEFAULT 'handled', created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_project_members(
  project_id TEXT NOT NULL, user_id TEXT NOT NULL,
  role TEXT DEFAULT 'editor', created_at TEXT,
  PRIMARY KEY(project_id, user_id));
CREATE TABLE IF NOT EXISTS orch_project_activity(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT DEFAULT '',
  type TEXT NOT NULL, payload JSON DEFAULT '{}', created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_events(
  id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL, type TEXT NOT NULL,
  payload JSON DEFAULT '{}', created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_triggers(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT DEFAULT 'schedule',
  cron TEXT DEFAULT '', event_name TEXT DEFAULT '', enabled INTEGER DEFAULT 1,
  title TEXT DEFAULT '', goal TEXT DEFAULT '', profile TEXT DEFAULT 'worker',
  agent_id TEXT DEFAULT '', skill_ids JSON DEFAULT '[]',
  space_id TEXT DEFAULT '', kb_ids JSON DEFAULT '[]',
  connector_id TEXT DEFAULT '', approval_mode TEXT DEFAULT 'auto',
  mode TEXT DEFAULT 'craft', model TEXT DEFAULT '',
  token TEXT DEFAULT '', next_run TEXT DEFAULT '', last_run TEXT DEFAULT '',
  created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_connectors(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT DEFAULT 'webhook',
  tenant_id TEXT DEFAULT 't_default',
  config JSON DEFAULT '{}', enabled INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS orch_outbox(
  id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL, connector_id TEXT DEFAULT '',
  status TEXT DEFAULT 'pending', payload JSON DEFAULT '{}',
  attempts INTEGER DEFAULT 0, error TEXT DEFAULT '', created_at TEXT,
  sent_at TEXT);
CREATE INDEX IF NOT EXISTS idx_orch_ticket_status
  ON orch_tickets(status, updated_at);
CREATE INDEX IF NOT EXISTS idx_orch_event_ticket
  ON orch_events(ticket_id, created_at);
CREATE INDEX IF NOT EXISTS idx_orch_outbox_status ON orch_outbox(status);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    share_cols = {r[1] for r in conn.execute(
        "PRAGMA table_info(orch_shares)")}
    if "password_hash" not in share_cols:
        conn.execute("ALTER TABLE orch_shares ADD COLUMN "
                     "password_hash TEXT DEFAULT ''")
    trigger_cols = {r[1] for r in conn.execute(
        "PRAGMA table_info(orch_triggers)")}
    if "event_name" not in trigger_cols:
        conn.execute("ALTER TABLE orch_triggers ADD COLUMN event_name "
                     "TEXT DEFAULT ''")
    for table in ("orch_tickets", "orch_projects", "orch_triggers",
                  "orch_connectors", "orch_remote_channels"):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if "tenant_id" not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN tenant_id "
                         "TEXT DEFAULT 't_default'")
        for name, ddl in (("mode", "TEXT DEFAULT 'craft'"),
                          ("model", "TEXT DEFAULT ''")):
            if name not in cols:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
        if table == "orch_tickets" and "file_ids" not in cols:
            conn.execute("ALTER TABLE orch_tickets ADD COLUMN file_ids "
                         "JSON DEFAULT '[]'")
        if table == "orch_tickets" and "project_id" not in cols:
            conn.execute("ALTER TABLE orch_tickets ADD COLUMN project_id "
                         "TEXT DEFAULT ''")
        if table == "orch_tickets" and "pending_reply" not in cols:
            conn.execute("ALTER TABLE orch_tickets ADD COLUMN pending_reply "
                         "TEXT DEFAULT ''")
        if table == "orch_tickets" and "workspace" not in cols:
            conn.execute("ALTER TABLE orch_tickets ADD COLUMN workspace "
                         "TEXT DEFAULT ''")
    conn.execute(
        "INSERT OR IGNORE INTO orch_project_members(project_id,user_id,role,"
        "created_at) SELECT id,'u_admin','owner',created_at FROM "
        "orch_projects WHERE id NOT IN (SELECT project_id FROM "
        "orch_project_members)")
    conn.commit()