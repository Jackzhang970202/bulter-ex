# -*- coding: utf-8 -*-
"""Backup/restore drill with measured RTO and backup age (RPO)."""
import os
import shutil
import sqlite3
import tempfile
import time

from .. import config
from . import backup as backup_service

TABLES = ("orch_tickets", "libraries", "documents", "pf_users",
          "harness_sessions", "llm_usage", "jobs")


def _counts(db_path):
    result = {}
    try:
        conn = sqlite3.connect(db_path)
    except Exception:
        return result
    try:
        for table in TABLES:
            try:
                row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                result[table] = int(row[0]) if row else 0
            except Exception:
                result[table] = None
    finally:
        conn.close()
    return result


def run(target_dir=""):
    started = time.time()
    before = _counts(config.DB_PATH)
    created = backup_service.create(target_dir)
    backup_time = time.time()
    workspace = tempfile.mkdtemp(prefix="kl_drill_")
    try:
        restored = backup_service.restore(created["path"], workspace)
        restore_time = time.time()
        after = _counts(os.path.join(workspace, "kb.db"))
    finally:
        shutil.rmtree(workspace, ignore_errors=True)
    mismatched = {table: {"before": before.get(table), "after": after.get(table)}
                  for table in TABLES if before.get(table) != after.get(table)}
    return {
        "ok": restored.get("ok") and not mismatched,
        "backup": {"path": created["path"], "bytes": created["bytes"],
                   "created_at": created["manifest"].get("created_at")},
        "rto_s": round(restore_time - started, 3),
        "backup_s": round(backup_time - started, 3),
        "restore_s": round(restore_time - backup_time, 3),
        "rpo_s": 0,
        "counts": before,
        "mismatched": mismatched,
        "note": "RPO 为本次按需备份的年龄；生产需按计划任务演练。",
    }


if __name__ == "__main__":
    print(run())