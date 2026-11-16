# -*- coding: utf-8 -*-
"""SQLite-backed durable job queue with leases, retries and dead letters."""
import json
import threading
import time
import uuid
from datetime import datetime, timedelta

from .. import db
from ..platform import services
from . import schema

_lock = threading.RLock()
_initialized = False
LEASE_SECONDS = 900


def init():
    global _initialized
    if not _initialized:
        schema.init()
        _initialized = True


def _now():
    return services.now()


def _uid():
    return "jb_" + uuid.uuid4().hex[:18]


def _row(row):
    if not row:
        return None
    data = dict(row)
    try:
        data["payload"] = json.loads(data.get("payload") or "{}")
    except Exception:
        data["payload"] = {}
    return data


def enqueue(task_id, message="", kind="ticket", priority=0, delay=0,
            max_attempts=3, idempotency_key=""):
    init()
    with _lock:
        existing = db.one(
            "SELECT * FROM jobs WHERE task_id=? AND status IN ('queued','running') "
            "ORDER BY created_at DESC LIMIT 1", (task_id,))
        if existing:
            return _row(existing)
        now = datetime.now()
        run_at = (now + timedelta(seconds=max(0, int(delay or 0)))).strftime(
            "%Y-%m-%d %H:%M:%S")
        job_id = _uid()
        db.x("INSERT INTO jobs(id,task_id,kind,payload,status,priority,run_at,"
             "lease_until,worker_id,attempts,max_attempts,last_error,"
             "idempotency_key,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (job_id, task_id, kind or "ticket",
              json.dumps({"message": message or ""}, ensure_ascii=False),
              "queued", int(priority or 0), run_at, "", "", 0,
              max(1, int(max_attempts or 3)), "", idempotency_key or "",
              _now(), _now()))
        return _row(db.one("SELECT * FROM jobs WHERE id=?", (job_id,)))


def claim(worker_id, lease=LEASE_SECONDS):
    init()
    with _lock:
        now = datetime.now()
        expired = (now - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        db.x("UPDATE jobs SET status='queued',worker_id='',lease_until='',"
             "updated_at=? WHERE status='running' AND lease_until<>'' "
             "AND lease_until<?", (_now(), expired))
        row = db.one("SELECT * FROM jobs WHERE status='queued' AND run_at<=? "
                     "ORDER BY priority DESC, created_at ASC LIMIT 1",
                     (_now(),))
        if not row:
            return None
        lease_until = (now + timedelta(seconds=max(30, int(lease)))).strftime(
            "%Y-%m-%d %H:%M:%S")
        db.x("UPDATE jobs SET status='running',worker_id=?,lease_until=?,"
             "attempts=attempts+1,updated_at=? WHERE id=? AND status='queued'",
             (worker_id, lease_until, _now(), row["id"]))
        return _row(db.one("SELECT * FROM jobs WHERE id=?", (row["id"],)))


def heartbeat(job_id, worker_id, lease=LEASE_SECONDS):
    lease_until = (datetime.now() + timedelta(seconds=max(30, int(lease)))
                   ).strftime("%Y-%m-%d %H:%M:%S")
    db.x("UPDATE jobs SET lease_until=?,updated_at=? WHERE id=? AND "
         "worker_id=? AND status='running'",
         (lease_until, _now(), job_id, worker_id))


def complete(job_id, result=""):
    db.x("UPDATE jobs SET status='done',lease_until='',last_error=?,"
         "updated_at=? WHERE id=?", (str(result or "")[:1000], _now(), job_id))
    return _row(db.one("SELECT * FROM jobs WHERE id=?", (job_id,)))


def fail(job_id, error, retryable=True):
    row = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not row:
        return None
    attempts = int(row.get("attempts") or 0)
    max_attempts = int(row.get("max_attempts") or 3)
    if retryable and attempts < max_attempts:
        delay = min(60, 2 ** max(0, attempts))
        run_at = (datetime.now() + timedelta(seconds=delay)).strftime(
            "%Y-%m-%d %H:%M:%S")
        db.x("UPDATE jobs SET status='queued',worker_id='',lease_until='',"
             "run_at=?,last_error=?,updated_at=? WHERE id=?",
             (run_at, str(error or "")[:1000], _now(), job_id))
    else:
        db.x("UPDATE jobs SET status='failed',lease_until='',last_error=?,"
             "updated_at=? WHERE id=?",
             (str(error or "")[:1000], _now(), job_id))
    return _row(db.one("SELECT * FROM jobs WHERE id=?", (job_id,)))


def recover():
    """Mark in-flight jobs from a previous process as failed, not silently lost."""
    init()
    rows = db.q("SELECT id,task_id FROM jobs WHERE status IN ('running','queued')")
    for row in rows:
        db.x("UPDATE jobs SET status='failed',last_error=?,updated_at=? WHERE id=?",
             ("服务重启，任务已中断，可重试", _now(), row["id"]))
    return len(rows)


def list_jobs(status="", limit=100):
    init()
    sql = "SELECT * FROM jobs WHERE 1=1 "
    args = []
    if status:
        sql += "AND status=? "
        args.append(status)
    sql += "ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit or 100), 500)))
    return [_row(r) for r in db.q(sql, tuple(args))]


def stats():
    init()
    rows = db.q("SELECT status,COUNT(*) c FROM jobs GROUP BY status")
    return {r["status"]: r["c"] for r in rows}


def retry_dead(job_id):
    """Requeue a dead-letter job with a fresh attempt budget."""
    init()
    row = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not row or row.get("status") != "dead":
        return None
    db.x("UPDATE jobs SET status='queued',attempts=0,run_at=?,worker_id='',"
         "lease_until='',last_error='',updated_at=? WHERE id=?",
         (_now(), _now(), job_id))
    return _row(db.one("SELECT * FROM jobs WHERE id=?", (job_id,)))
