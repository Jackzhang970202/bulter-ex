# -*- coding: utf-8 -*-
"""Append-only session events and harness tables."""
import json

from .. import db
from ..platform import services

# SessionEvent types (kept compatible in spirit with dsh: turn/*, step/*, tool/*)
RUN_START = "run_start"
USER_MESSAGE = "user/message"
TURN_START = "turn/start"
STEP_START = "step/start"
MODEL_REQUEST = "model/request"
DELTA = "assistant/delta"
THINKING = "assistant/thinking"
TOOL_CALL = "tool/call"
TOOL_RESULT = "tool/result"
APPROVAL_REQUIRED = "approval/required"
APPROVAL_DECIDED = "approval/decided"
QUESTION_REQUIRED = "question/required"
QUESTION_ANSWERED = "question/answered"
ARTIFACT = "artifact"
STEP_END = "step/end"
TURN_END = "turn/end"
RESULT = "assistant/message"
ERROR = "error"
CANCELLED = "cancelled"
COMPACTED = "context/compacted"
FORKED = "session/forked"
DONE = "done"

TERMINAL = {RESULT, ERROR, CANCELLED, DONE}

DDL = """
CREATE TABLE IF NOT EXISTS harness_sessions(
  id TEXT PRIMARY KEY, kind TEXT DEFAULT 'agent', ref_id TEXT DEFAULT '',
  user_id TEXT DEFAULT '', title TEXT DEFAULT '', status TEXT DEFAULT 'idle',
  profile TEXT DEFAULT 'kb', model TEXT DEFAULT '', meta JSON DEFAULT '{}',
  created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS harness_events(
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, seq INTEGER NOT NULL,
  turn INTEGER DEFAULT 0, step INTEGER DEFAULT 0, type TEXT NOT NULL,
  payload JSON DEFAULT '{}', created_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS idx_hx_events_seq
  ON harness_events(session_id, seq);
CREATE INDEX IF NOT EXISTS idx_hx_events_type
  ON harness_events(session_id, type, created_at);
CREATE TABLE IF NOT EXISTS harness_approvals(
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, step INTEGER DEFAULT 0,
  turn INTEGER DEFAULT 0, tool TEXT NOT NULL, args JSON DEFAULT '{}',
  risk TEXT DEFAULT 'write', status TEXT DEFAULT 'pending',
  decided_by TEXT DEFAULT '', created_at TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS harness_file_revisions(
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, path TEXT NOT NULL,
  action TEXT DEFAULT 'write', before TEXT DEFAULT '', after TEXT DEFAULT '',
  created_at TEXT);
CREATE TABLE IF NOT EXISTS harness_questions(
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, step INTEGER DEFAULT 0,
  turn INTEGER DEFAULT 0, question TEXT DEFAULT '', options JSON DEFAULT '[]',
  status TEXT DEFAULT 'pending', answer TEXT DEFAULT '',
  created_at TEXT, answered_at TEXT);
CREATE TABLE IF NOT EXISTS harness_artifacts(
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, name TEXT DEFAULT '',
  kind TEXT DEFAULT 'text', path TEXT DEFAULT '', bytes INTEGER DEFAULT 0,
  created_at TEXT);
"""


def init():
    conn = db.conn()
    conn.executescript(DDL)
    conn.commit()


def recover_running():
    """Converge sessions left in running/cancelling state by a restart."""
    rows = db.q("SELECT id,status FROM harness_sessions "
                "WHERE status IN ('running','cancelling')")
    for row in rows:
        status = "cancelled" if row["status"] == "cancelling" else "interrupted"
        db.x("UPDATE harness_sessions SET status=?,updated_at=? WHERE id=?",
             (status, services.now(), row["id"]))
        append(row["id"], ERROR,
               {"message": "服务重启，本次运行已中断", "recovered": True})
    return len(rows)


def append(session_id, type_, payload=None, turn=0, step=0):
    seq = db.one("SELECT COALESCE(MAX(seq),0)+1 n FROM harness_events "
                 "WHERE session_id=?", (session_id,))["n"]
    event_id = services.uid("ev_")
    db.x("INSERT INTO harness_events(id,session_id,seq,turn,step,type,payload,"
         "created_at) VALUES(?,?,?,?,?,?,?,?)",
         (event_id, session_id, seq, int(turn), int(step), type_,
          json.dumps(payload or {}, ensure_ascii=False, default=str),
          services.now()))
    db.x("UPDATE harness_sessions SET updated_at=? WHERE id=?",
         (services.now(), session_id))
    return {"id": event_id, "seq": seq, "type": type_,
            "turn": int(turn), "step": int(step),
            "payload": payload or {}, "created_at": services.now()}


def list_events(session_id, after_seq=0, limit=2000, types=None):
    sql = ("SELECT * FROM harness_events WHERE session_id=? AND seq>? ")
    args = [session_id, int(after_seq)]
    if types:
        sql += "AND type IN (%s) " % ",".join("?" * len(types))
        args.extend(types)
    sql += "ORDER BY seq LIMIT ?"
    args.append(max(1, min(int(limit), 5000)))
    rows = db.q(sql, tuple(args))
    for row in rows:
        row["payload"] = services.jload(row.get("payload"), {})
    return rows


def export_jsonl(session_id):
    lines = []
    for row in list_events(session_id, limit=5000):
        lines.append(json.dumps({"seq": row["seq"], "type": row["type"],
                                 "turn": row["turn"], "step": row["step"],
                                 "payload": row["payload"],
                                 "created_at": row["created_at"]},
                                ensure_ascii=False, default=str))
    return "\n".join(lines)


def create_approval(session_id, tool, args, risk, turn=0, step=0):
    approval_id = services.uid("ap_")
    db.x("INSERT INTO harness_approvals(id,session_id,step,turn,tool,args,"
         "risk,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
         (approval_id, session_id, int(step), int(turn), tool,
          json.dumps(args or {}, ensure_ascii=False, default=str), risk,
          "pending", services.now()))
    return db.one("SELECT * FROM harness_approvals WHERE id=?", (approval_id,))


def decide_approval(approval_id, approved, user_id=""):
    row = db.one("SELECT * FROM harness_approvals WHERE id=?", (approval_id,))
    if not row:
        return None
    db.x("UPDATE harness_approvals SET status=?,decided_by=?,decided_at=? "
         "WHERE id=?",
         ("approved" if approved else "rejected", user_id or "",
          services.now(), approval_id))
    return db.one("SELECT * FROM harness_approvals WHERE id=?", (approval_id,))


def get_approval(approval_id):
    row = db.one("SELECT * FROM harness_approvals WHERE id=?", (approval_id,))
    if row:
        row["args"] = services.jload(row.get("args"), {})
    return row


def add_file_revision(session_id, path, action, before, after):
    revision_id = services.uid("rv_")
    db.x("INSERT INTO harness_file_revisions(id,session_id,path,action,"
         "before,after,created_at) VALUES(?,?,?,?,?,?,?)",
         (revision_id, session_id, path or "", action or "write",
          before or "", after or "", services.now()))
    return revision_id


def list_file_revisions(session_id, limit=200):
    return db.q("SELECT * FROM harness_file_revisions WHERE session_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (session_id, max(1, min(int(limit), 500))))


def change_list(session_id, limit=100):
    """Line-level diffs from recorded file revisions."""
    import difflib
    out = []
    for row in list_file_revisions(session_id, limit):
        before = (row.get("before") or "").splitlines()
        after = (row.get("after") or "").splitlines()
        lines = list(difflib.unified_diff(
            before, after, fromfile=row["path"], tofile=row["path"],
            lineterm="", n=2))
        diff = []
        for line in lines[:2000]:
            if line.startswith(("+++", "---", "@@")):
                kind = "meta"
            elif line.startswith("+"):
                kind = "add"
            elif line.startswith("-"):
                kind = "del"
            else:
                kind = "ctx"
            diff.append({"type": kind, "text": line})
        out.append({"id": row["id"], "path": row["path"],
                    "action": row["action"], "created_at": row["created_at"],
                    "diff": diff})
    return out


def create_question(session_id, question, options=None, turn=0, step=0):
    question_id = services.uid("q_")
    db.x("INSERT INTO harness_questions(id,session_id,step,turn,question,"
         "options,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
         (question_id, session_id, int(step), int(turn), question or "",
          json.dumps(options or [], ensure_ascii=False), "pending",
          services.now()))
    return get_question(question_id)


def get_question(question_id):
    row = db.one("SELECT * FROM harness_questions WHERE id=?", (question_id,))
    if row:
        row["options"] = services.jload(row.get("options"), [])
    return row


def answer_question(question_id, answer):
    row = get_question(question_id)
    if not row:
        return None
    db.x("UPDATE harness_questions SET status='answered',answer=?,"
         "answered_at=? WHERE id=?",
         (str(answer or ""), services.now(), question_id))
    return get_question(question_id)


def add_artifact(session_id, name, kind, path, size):
    artifact_id = services.uid("hx_ar_")
    db.x("INSERT INTO harness_artifacts(id,session_id,name,kind,path,bytes,"
         "created_at) VALUES(?,?,?,?,?,?,?)",
         (artifact_id, session_id, name or "", kind or "text", path, size,
          services.now()))
    return db.one("SELECT * FROM harness_artifacts WHERE id=?", (artifact_id,))


def get_artifact(artifact_id):
    return db.one("SELECT * FROM harness_artifacts WHERE id=?",
                  (artifact_id,))


def list_all_artifacts(limit=200):
    rows = db.q("SELECT a.*, s.title AS session_title, s.user_id "
                "FROM harness_artifacts a LEFT JOIN harness_sessions s "
                "ON s.id=a.session_id ORDER BY a.created_at DESC LIMIT ?",
                (max(1, min(int(limit), 500)),))
    return rows


def list_artifacts(session_id):
    return db.q("SELECT * FROM harness_artifacts WHERE session_id=? "
                "ORDER BY created_at", (session_id,))