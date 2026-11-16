# -*- coding: utf-8 -*-
"""Minimal Debug Adapter Protocol client (debugpy) inside a granted folder."""
import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid

from ..localfiles import service as localfiles
from . import service as coding

SESSIONS = {}
LOCK = threading.Lock()


def adapter_command():
    """debugpy must run under a real Python (it spawns the debuggee with it)."""
    if not getattr(sys, "frozen", False):
        return [sys.executable, "-m", "debugpy.adapter"]
    import shutil
    python = shutil.which("python") or shutil.which("python3")
    if python:
        return [python, "-m", "debugpy.adapter"]
    raise DapError("DAP_UNAVAILABLE",
                   "调试需要本机已安装 Python 与 debugpy", 501)


class DapError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Session:
    def __init__(self, user_id, grant_id, root, program, stop_on_entry):
        self.id = "dap_" + uuid.uuid4().hex[:16]
        self.user_id = user_id
        self.root = root
        self.seq = 0
        self.pending = {}
        self.events = []
        self.event_lock = threading.Lock()
        self.closed = False
        self.proc = subprocess.Popen(
            adapter_command(), cwd=root,
            env=coding._env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()
        self.request("initialize", {
            "clientID": "knowlens", "adapterID": "python",
            "linesStartAt1": True, "columnsStartAt1": True,
            "pathFormat": "path"})
        launch_seq, launch_box = self.send_request("launch", {
            "program": program, "cwd": root, "stopOnEntry": bool(stop_on_entry),
            "console": "internalConsole", "justMyCode": False})
        self.request("configurationDone", {})
        self.wait_response(launch_seq, launch_box, timeout=60)

    def _reader(self):
        stream = self.proc.stdout
        while True:
            headers = {}
            while True:
                line = stream.readline()
                if not line:
                    return
                line = line.decode("ascii", errors="ignore").strip()
                if not line:
                    break
                if ":" in line:
                    key, value = line.split(":", 1)
                    headers[key.strip().lower()] = value.strip()
            try:
                length = int(headers.get("content-length") or 0)
            except ValueError:
                continue
            body = stream.read(length) if length else b""
            try:
                message = json.loads(body.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue
            if message.get("type") == "response":
                box = self.pending.pop(message.get("request_seq"), None)
                if box:
                    box.put(message)
            elif message.get("type") == "event":
                with self.event_lock:
                    self.events.append({"event": message.get("event"),
                                        "body": message.get("body") or {},
                                        "at": time.time()})
                self.events = self.events[-200:]

    def _drain(self):
        try:
            for _ in self.proc.stderr:
                pass
        except Exception:
            pass

    def _send(self, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.proc.stdin.write(b"Content-Length: " + str(len(body)).encode() +
                              b"\r\n\r\n" + body)
        self.proc.stdin.flush()

    def send_request(self, command, arguments=None):
        self.seq += 1
        seq = self.seq
        box = queue.Queue()
        self.pending[seq] = box
        self._send({"seq": seq, "type": "request", "command": command,
                    "arguments": arguments or {}})
        return seq, box

    def wait_response(self, seq, box, timeout=60):
        try:
            response = box.get(timeout=timeout)
        except queue.Empty:
            self.pending.pop(seq, None)
            raise DapError("DAP_TIMEOUT", "DAP 请求超时")
        if not response.get("success", False):
            raise DapError("DAP_ERROR",
                           str(response.get("message") or "request")[:300])
        return response

    def request(self, command, arguments=None, timeout=60):
        seq, box = self.send_request(command, arguments)
        return self.wait_response(seq, box, timeout)

    def list_events(self, since=0):
        with self.event_lock:
            items = list(self.events)
        start = max(0, min(int(since or 0), len(items)))
        return {"events": items[start:], "cursor": len(items),
                "alive": not self.closed}

    def close(self):
        try:
            self.request("disconnect", {"terminateDebuggee": True}, timeout=5)
        except Exception:
            pass
        self.closed = True
        try:
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()


def start(user_id, grant_id, program, stop_on_entry=False):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "read")
    root = os.path.realpath(grant["root"])
    try:
        _, full, rel = localfiles.resolve_for_user(
            grant_id, user_id, program, "read", True)
    except localfiles.LocalFileError as exc:
        raise DapError(exc.code, exc.message, getattr(exc, "status", 400))
    session = Session(user_id, grant_id, root, full, stop_on_entry)
    with LOCK:
        SESSIONS[session.id] = session
    return {"session_id": session.id, "program": rel,
            "events": session.list_events()}


def get(session_id, user_id):
    session = SESSIONS.get(session_id)
    if not session or session.user_id != user_id:
        raise DapError("DAP_NOT_FOUND", "调试会话不存在", 404)
    return session


def request(session_id, user_id, command, arguments=None):
    session = get(session_id, user_id)
    response = session.request(command, arguments or {})
    return {"response": response, "events": session.list_events()["events"]}


def events(session_id, user_id, since=0):
    return get(session_id, user_id).list_events(since)


def close(session_id, user_id):
    session = get(session_id, user_id)
    session.close()
    with LOCK:
        SESSIONS.pop(session_id, None)
    return {"ok": True}