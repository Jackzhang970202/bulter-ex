# -*- coding: utf-8 -*-
"""Active-passive business-data replication through PostgreSQL.

The active node pushes a JSON snapshot of all business tables into PG on an
interval; a standby node (or a wiped primary) can restore the latest snapshot
in seconds. This is failover/restore HA, not active-active database
clustering: SQLite remains the single writer.
"""
import json
import os
import threading
import time

from .. import config, db, pg

SNAPSHOT_DIR = os.path.join(config.DATA, "ha")
MAX_SNAPSHOTS = 5
_thread = None
_lock = threading.Lock()
_state = {"role": "disabled", "leader_conn": None, "last_version": ""}
LOCK_KEY = 90317


def _business_tables():
    rows = db.q("SELECT name,sql FROM sqlite_master WHERE type='table'")
    tables = []
    for row in rows:
        name = row["name"]
        sql = (row.get("sql") or "").upper()
        if name.startswith("sqlite_") or "_fts" in name.lower():
            continue
        if "VIRTUAL TABLE" in sql:
            continue
        tables.append(name)
    return tables


def snapshot():
    payload = {}
    total = 0
    for table in _business_tables():
        rows = db.q('SELECT * FROM "%s"' % table.replace('"', '""'))
        payload[table] = rows
        total += len(rows)
    return {"version": time.strftime("%Y%m%d%H%M%S"), "rows": total,
            "tables": payload}


def push():
    if not pg.enabled():
        raise RuntimeError("未配置 PostgreSQL")
    pg.ensure_schema()
    data = snapshot()
    with pg.connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS ha_snapshots(
                id TEXT PRIMARY KEY, created_at TEXT, rows INTEGER,
                payload JSONB)""")
            cur.execute("INSERT INTO ha_snapshots(id,created_at,rows,payload) "
                        "VALUES(%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET "
                        "created_at=EXCLUDED.created_at,rows=EXCLUDED.rows,"
                        "payload=EXCLUDED.payload",
                        (data["version"], time.strftime(
                            "%Y-%m-%d %H:%M:%S"), data["rows"],
                         json.dumps(data["tables"], ensure_ascii=False)))
            cur.execute("DELETE FROM ha_snapshots WHERE id NOT IN (SELECT id "
                        "FROM ha_snapshots ORDER BY created_at DESC LIMIT %s)",
                        (MAX_SNAPSHOTS,))
    return {"ok": True, "version": data["version"], "rows": data["rows"],
            "tables": len(data["tables"])}


def latest():
    if not pg.enabled():
        return None
    try:
        with pg.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id,created_at,rows,payload FROM "
                            "ha_snapshots ORDER BY created_at DESC, id DESC "
                            "LIMIT 1")
                row = cur.fetchone()
                if not row:
                    return None
                return {"version": row[0], "created_at": row[1],
                        "rows": row[2], "tables": row[3]}
    except Exception:
        return None


def restore(version=""):
    data = latest() if not version else _load(version)
    if not data:
        raise RuntimeError("没有可恢复的快照")
    tables = data["tables"] or {}
    conn = db.conn()
    conn.execute("PRAGMA foreign_keys=OFF")
    restored = {}
    for table, rows in tables.items():
        exists = conn.execute("SELECT name FROM sqlite_master WHERE "
                              "type='table' AND name=?", (table,)).fetchone()
        if not exists:
            continue
        conn.execute('DELETE FROM "%s"' % table.replace('"', '""'))
        if rows:
            columns = list(rows[0].keys())
            placeholders = ",".join("?" for _ in columns)
            quoted = ",".join('"%s"' % col.replace('"', '""')
                              for col in columns)
            statements = ['INSERT INTO "%s" (%s) VALUES (%s)'
                          % (table.replace('"', '""'), quoted, placeholders)]
            conn.executemany(statements[0],
                             [[row.get(col) for col in columns]
                              for row in rows])
        restored[table] = len(rows)
    conn.commit()
    return {"ok": True, "version": data["version"],
            "restored": restored, "rows": sum(restored.values())}


def _load(version):
    with pg.connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id,created_at,rows,payload FROM ha_snapshots "
                        "WHERE id=%s", (version,))
            row = cur.fetchone()
            if not row:
                return None
            return {"version": row[0], "created_at": row[1], "rows": row[2],
                    "tables": row[3]}


def role():
    return _state["role"]


def is_replica():
    return _state["role"] == "replica"


def _acquire_leader():
    if not pg.enabled():
        return False
    conn = pg.connect()
    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,))
        ok = bool(cur.fetchone()[0])
    if ok:
        _state["leader_conn"] = conn
        return True
    conn.close()
    return False


def promote():
    if not pg.enabled():
        raise RuntimeError("未配置 PostgreSQL")
    if _state["role"] == "leader":
        return {"ok": True, "role": "leader", "already": True}
    if not _acquire_leader():
        raise RuntimeError("另一个节点持有主节点锁")
    _state["role"] = "leader"
    _start_loop("leader")
    return {"ok": True, "role": "leader"}


def demote():
    conn = _state.get("leader_conn")
    _state["leader_conn"] = None
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    _state["role"] = "replica" if pg.enabled() else "disabled"
    if pg.enabled():
        _start_loop("replica")
    return {"ok": True, "role": _state["role"]}


def status():
    data = latest()
    return {"enabled": pg.enabled(), "role": _state["role"],
            "interval_s": interval(),
            "latest": {"version": data["version"],
                       "created_at": str(data["created_at"]),
                       "rows": data["rows"]} if data else None}


def interval():
    try:
        return max(15, int(os.environ.get("KNOWLENS_HA_SECONDS") or 60))
    except ValueError:
        return 60


def _loop():
    while True:
        try:
            if pg.enabled():
                if _state["role"] == "leader":
                    push()
                elif _state["role"] == "replica":
                    data = latest()
                    if data and data["version"] != _state["last_version"]:
                        restore(data["version"])
                        _state["last_version"] = data["version"]
        except Exception as exc:
            print("[ha] replication failed:", exc)
        time.sleep(interval())


def _start_loop(kind=""):
    global _thread
    with _lock:
        if _thread and _thread.is_alive():
            return
        _thread = threading.Thread(target=_loop, daemon=True,
                                   name="knowlens-ha")
        _thread.start()


def ensure_loop():
    if not pg.enabled():
        _state["role"] = "disabled"
        return False
    wanted = (os.environ.get("KNOWLENS_HA_ROLE") or "auto").lower()
    if wanted == "replica":
        _state["role"] = "replica"
        _start_loop("replica")
        return True
    if _acquire_leader():
        _state["role"] = "leader"
        _start_loop("leader")
        return True
    _state["role"] = "replica"
    _start_loop("replica")
    return True