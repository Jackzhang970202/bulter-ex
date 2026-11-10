# -*- coding: utf-8 -*-
"""Harness sessions: metadata plus history projected from events."""
from .. import db
from ..platform import services
from . import events


def create(kind="agent", ref_id="", user_id="", title="", profile="kb",
           model="", meta=None):
    session_id = services.uid("hs_")
    now = services.now()
    db.x("INSERT INTO harness_sessions(id,kind,ref_id,user_id,title,status,"
         "profile,model,meta,created_at,updated_at) "
         "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
         (session_id, kind or "agent", ref_id or "", user_id or "",
          (title or "")[:120], "idle", profile or "kb", model or "",
          services.jdump(meta or {}), now, now))
    return get(session_id)


def get(session_id):
    row = db.one("SELECT * FROM harness_sessions WHERE id=?", (session_id,))
    if row:
        row["meta"] = services.jload(row.get("meta"), {})
    return row


def list_sessions(user_id="", kind="", limit=50):
    sql = "SELECT * FROM harness_sessions WHERE 1=1 "
    args = []
    if user_id:
        sql += "AND user_id=? "
        args.append(user_id)
    if kind:
        sql += "AND kind=? "
        args.append(kind)
    sql += "ORDER BY updated_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 200)))
    rows = db.q(sql, tuple(args))
    for row in rows:
        row["meta"] = services.jload(row.get("meta"), {})
    return rows


def fork(session_id, title=""):
    """Copy a session's event history into a new branch."""
    source = get(session_id)
    if not source:
        return None
    meta = dict(source.get("meta") or {})
    meta["forked_from"] = session_id
    branch = create(kind=source.get("kind") or "agent",
                    ref_id=source.get("ref_id") or "",
                    user_id=source.get("user_id") or "",
                    title=(title or (source.get("title") or "未命名") + " · 分叉"),
                    profile=source.get("profile") or "kb",
                    model=source.get("model") or "", meta=meta)
    for row in events.list_events(session_id, limit=5000):
        if row["type"] in (events.APPROVAL_REQUIRED, events.APPROVAL_DECIDED,
                           events.ARTIFACT, events.FORKED):
            continue
        events.append(branch["id"], row["type"], row["payload"],
                      row.get("turn") or 0, row.get("step") or 0)
    events.append(branch["id"], events.FORKED,
                  {"from": session_id, "title": source.get("title") or ""})
    return get(branch["id"])


def set_status(session_id, status):
    db.x("UPDATE harness_sessions SET status=?,updated_at=? WHERE id=?",
         (status, services.now(), session_id))


def cancel(session_id):
    set_status(session_id, "cancelling")


def is_cancelled(session_id):
    row = db.one("SELECT status FROM harness_sessions WHERE id=?",
                 (session_id,))
    return bool(row and row["status"] in ("cancelling", "cancelled"))


def history(session_id, max_turns=8):
    """Project model-visible history from the event log (user/assistant only)."""
    rows = events.list_events(session_id, limit=4000,
                              types=[events.USER_MESSAGE, events.RESULT])
    turns = []
    for row in rows:
        payload = row.get("payload") or {}
        content = payload.get("text") or payload.get("output") or ""
        if not content:
            continue
        role = "user" if row["type"] == events.USER_MESSAGE else "assistant"
        turns.append({"role": role, "content": content})
    return turns[-max_turns * 2:]


def replay_history(session_id):
    """Rebuild model messages from the event log, including completed tool steps.

    Only steps whose tool calls all have results are replayed; an interrupted
    step is dropped, so the model never sees a dangling tool call.
    """
    rows = events.list_events(session_id, limit=5000)
    messages = []
    step = None

    def flush(current):
        if not current:
            return
        calls = current["calls"]
        results = current["results"]
        if not calls or len(results) < len(calls):
            return
        messages.append({"role": "assistant", "content": "",
                         "tool_calls": calls})
        for call, result in zip(calls, results):
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": result})

    for row in rows:
        typ = row["type"]
        payload = row.get("payload") or {}
        if typ == events.USER_MESSAGE:
            flush(step)
            step = None
            messages.append({"role": "user",
                             "content": payload.get("text") or ""})
        elif typ == events.STEP_START:
            flush(step)
            step = {"calls": [], "results": []}
        elif typ == events.TOOL_CALL and step is not None:
            step["calls"].append({
                "id": f"call_{row['seq']}", "name": payload.get("name") or "",
                "arguments": payload.get("arguments") or {}})
        elif typ == events.TOOL_RESULT and step is not None:
            step["results"].append(str(payload.get("preview") or ""))
        elif typ == events.RESULT:
            flush(step)
            step = None
            messages.append({"role": "assistant",
                             "content": payload.get("output") or ""})
        elif typ in (events.ERROR, events.CANCELLED):
            flush(step)
            step = None
    flush(step)
    return messages


def text_size(messages):
    return sum(len(m.get("content") or "") for m in messages)


def compact_history(session_id, budget=24000):
    """Drop the oldest turns when history exceeds the budget.

    Compaction only changes the model-visible projection; events stay intact.
    Returns (messages, compacted_count).
    """
    messages = history(session_id, max_turns=40)
    if text_size(messages) <= budget:
        return messages, 0
    dropped = 0
    while messages and text_size(messages) > budget and len(messages) > 2:
        messages.pop(0)
        dropped += 1
    if dropped:
        events.append(session_id, events.COMPACTED,
                      {"dropped_messages": dropped, "budget": budget})
    return messages, dropped