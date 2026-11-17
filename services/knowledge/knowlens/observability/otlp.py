# -*- coding: utf-8 -*-
"""Optional OTLP/HTTP (JSON) span export from harness events.

Enable with ``KNOWLENS_OTLP_ENDPOINT`` (e.g. http://127.0.0.1:4318/v1/traces).
Export is best-effort: failures never affect a running task.
"""
import hashlib
import json
import os
import threading
import time
import urllib.request

from .. import db


def _hex(value, length):
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:length]


def _epoch_nano(text, fallback=None):
    try:
        from datetime import datetime
        stamp = datetime.strptime(str(text)[:19], "%Y-%m-%d %H:%M:%S")
        return int(stamp.timestamp() * 1e9)
    except Exception:
        return int((fallback or time.time()) * 1e9)


def build_spans(session_id):
    session = db.one("SELECT * FROM harness_sessions WHERE id=?", (session_id,))
    if not session:
        return None
    rows = db.q("SELECT seq,turn,step,type,payload,created_at "
                "FROM harness_events WHERE session_id=? ORDER BY seq",
                (session_id,))
    trace_id = _hex("trace:" + session_id, 32)
    spans = []
    first = _epoch_nano(rows[0]["created_at"]) if rows else None
    last = _epoch_nano(rows[-1]["created_at"]) if rows else None
    step_spans = {}
    tool_pending = {}
    for row in rows:
        payload = {}
        try:
            payload = json.loads(row["payload"] or "{}")
        except Exception:
            pass
        start = _epoch_nano(row["created_at"])
        if row["type"] == "step/start":
            step_spans[(row["turn"], row["step"])] = len(spans)
            spans.append({
                "traceId": trace_id, "spanId": _hex("step:%s:%s:%s" % (
                    session_id, row["turn"], row["step"]), 16),
                "name": "knowlens.step", "kind": 1,
                "startTimeUnixNano": str(start),
                "endTimeUnixNano": str(start),
                "attributes": _attrs({"session.id": session_id,
                                      "step": row["step"]}),
            })
        elif row["type"] == "step/end":
            index = step_spans.get((row["turn"], row["step"]))
            if index is not None:
                ms = int(payload.get("ms") or 0)
                spans[index]["endTimeUnixNano"] = str(start + ms * 1_000_000)
                spans[index]["attributes"] = _attrs({
                    "session.id": session_id, "step": row["step"],
                    "model_ms": payload.get("model_ms") or 0,
                    "approval_ms": payload.get("approval_ms") or 0,
                    "in_tokens": (payload.get("usage") or {}).get("in") or 0,
                    "out_tokens": (payload.get("usage") or {}).get("out") or 0})
        elif row["type"] == "tool/call":
            name = str(payload.get("name") or "tool")
            spans.append({
                "traceId": trace_id,
                "spanId": _hex("tool:%s:%s" % (session_id, row["seq"]), 16),
                "name": "knowlens.tool." + name,
                "kind": 1, "startTimeUnixNano": str(start),
                "endTimeUnixNano": str(start),
                "attributes": _attrs({"session.id": session_id,
                                      "tool": name,
                                      "risk": payload.get("risk") or ""}),
            })
            tool_pending.setdefault(name, []).append(len(spans) - 1)
        elif row["type"] == "tool/result":
            name = str(payload.get("name") or "")
            queue = tool_pending.get(name) or []
            index = queue.pop(0) if queue else None
            if index is not None:
                ms = int(payload.get("ms") or 0)
                spans[index]["endTimeUnixNano"] = str(
                    int(spans[index]["startTimeUnixNano"]) + ms * 1_000_000)
                spans[index]["attributes"].append({
                    "key": "ok", "value": {"boolValue": bool(payload.get("ok"))}})
    spans.insert(0, {
        "traceId": trace_id, "spanId": _hex("root:" + session_id, 16),
        "name": "knowlens.session", "kind": 1,
        "startTimeUnixNano": str(first or time.time_ns()),
        "endTimeUnixNano": str(last or time.time_ns()),
        "attributes": _attrs({"session.id": session_id,
                              "session.kind": session.get("kind") or "",
                              "session.status": session.get("status") or ""}),
    })
    return {"resourceSpans": [{
        "resource": {"attributes": _attrs({"service.name": "knowlens"})},
        "scopeSpans": [{"scope": {"name": "knowlens.harness"},
                        "spans": spans}]}]}


def _attrs(mapping):
    out = []
    for key, value in mapping.items():
        if isinstance(value, bool):
            out.append({"key": key, "value": {"boolValue": value}})
        elif isinstance(value, (int, float)):
            out.append({"key": key, "value": {"intValue": str(int(value))}})
        else:
            out.append({"key": key, "value": {"stringValue": str(value)}})
    return out


def export_session(session_id, endpoint=None, timeout=10):
    endpoint = endpoint or os.environ.get("KNOWLENS_OTLP_ENDPOINT")
    if not endpoint:
        return {"ok": False, "reason": "not_configured"}
    payload = build_spans(session_id)
    if not payload:
        return {"ok": False, "reason": "no_session"}
    try:
        request = urllib.request.Request(
            endpoint, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return {"ok": resp.status < 400, "status": resp.status,
                    "spans": len(payload["resourceSpans"][0]["scopeSpans"][0]
                                 ["spans"])}
    except Exception as exc:
        return {"ok": False, "reason": str(exc)[:200]}


def maybe_export(session_id):
    if not os.environ.get("KNOWLENS_OTLP_ENDPOINT"):
        return
    threading.Thread(target=export_session, args=(session_id,),
                     daemon=True).start()