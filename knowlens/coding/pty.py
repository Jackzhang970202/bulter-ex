# -*- coding: utf-8 -*-
"""Interactive PTY sessions confined to a granted folder (Windows ConPTY)."""
import os
import threading
import time
import uuid

from ..localfiles import service as localfiles
from ..platform import sandbox
from . import service as coding

MAX_BUFFER = 200_000
SESSIONS = {}
LOCK = threading.Lock()


class PtyError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Session:
    def __init__(self, user_id, grant_id, root, shell):
        from winpty import PtyProcess
        self.id = "pty_" + uuid.uuid4().hex[:16]
        self.user_id = user_id
        self.grant_id = grant_id
        self.root = root
        self.buffer = ""
        self.lock = threading.Lock()
        self.closed = False
        self.started = time.time()
        self.proc = PtyProcess.spawn([shell], cwd=root,
                                     env=coding._env(),
                                     dimensions=(30, 100))
        self.job = sandbox.create() if sandbox.available() else None
        if self.job:
            try:
                sandbox.assign(self.job, self.proc)
            except Exception:
                sandbox.close(self.job)
                self.job = None
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while not self.closed:
            try:
                data = self.proc.read(4096)
            except EOFError:
                break
            except Exception:
                break
            if not data:
                continue
            with self.lock:
                self.buffer = (self.buffer + data)[-MAX_BUFFER:]
        self.closed = True

    def read(self, since=0):
        with self.lock:
            total = len(self.buffer)
            start = max(0, min(int(since or 0), total))
            return {"data": self.buffer[start:], "cursor": total,
                    "alive": not self.closed}

    def write(self, data):
        if self.closed:
            raise PtyError("PTY_CLOSED", "终端已关闭", 410)
        self.proc.write(str(data or ""))

    def resize(self, cols, rows):
        try:
            self.proc.setwinsize(int(rows or 30), int(cols or 100))
        except Exception as exc:
            raise PtyError("PTY_RESIZE_FAILED", str(exc))

    def close(self):
        self.closed = True
        if not sandbox.terminate(self.job):
            try:
                self.proc.terminate()
            except Exception:
                pass
        sandbox.close(self.job)


def _shell(name=""):
    wanted = str(name or "").lower()
    if wanted in ("powershell", "pwsh"):
        return "powershell.exe"
    return os.environ.get("COMSPEC") or "cmd.exe"


def start(user_id, grant_id, cwd="", shell=""):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "write")
    root = coding._cwd(grant, user_id, cwd)
    session = Session(user_id, grant_id, root, _shell(shell))
    with LOCK:
        SESSIONS[session.id] = session
    return {"session_id": session.id, "cwd": os.path.relpath(root,
                                                             grant["root"]),
            "shell": _shell(shell)}


def get(session_id, user_id):
    session = SESSIONS.get(session_id)
    if not session or session.user_id != user_id:
        raise PtyError("PTY_NOT_FOUND", "终端不存在", 404)
    return session


def read(session_id, user_id, since=0):
    return get(session_id, user_id).read(since)


def write(session_id, user_id, data):
    get(session_id, user_id).write(data)
    return {"ok": True}


def resize(session_id, user_id, cols, rows):
    get(session_id, user_id).resize(cols, rows)
    return {"ok": True}


def close(session_id, user_id):
    session = get(session_id, user_id)
    session.close()
    with LOCK:
        SESSIONS.pop(session_id, None)
    return {"ok": True}