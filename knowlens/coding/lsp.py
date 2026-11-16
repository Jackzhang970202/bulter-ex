# -*- coding: utf-8 -*-
"""Minimal LSP client: start a language server inside a granted folder."""
import json
import os
import queue
import subprocess
import threading
import time
import uuid

from ..localfiles import service as localfiles
from . import service as coding

ALLOWED = {"pylsp", "pylsp.exe", "pyright-langserver", "pyright-langserver.exe",
           "typescript-language-server", "clangd", "clangd.exe",
           "rust-analyzer", "rust-analyzer.exe", "gopls", "gopls.exe",
           "lua-language-server", "python", "python.exe", "node", "node.exe"}
SESSIONS = {}
LOCK = threading.Lock()


class LspError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Session:
    def __init__(self, user_id, grant_id, root, command, args):
        exe = os.path.basename(command).lower()
        if exe.endswith(".exe"):
            exe = exe[:-4]
        if exe not in {name.replace(".exe", "") for name in ALLOWED}:
            raise LspError("LSP_COMMAND_DENIED", "不允许的语言服务器: " + exe)
        if exe in ("python", "node") and args:
            target = os.path.realpath(os.path.join(root, args[0]))
            if not target.startswith(os.path.realpath(root) + os.sep):
                raise LspError("LSP_COMMAND_DENIED",
                               "脚本必须位于授权目录内")
            args = [target] + list(args[1:])
        self.id = "lsp_" + uuid.uuid4().hex[:16]
        self.user_id = user_id
        self.grant_id = grant_id
        self.root = root
        self.opened = set()
        self.pending = {}
        self.messages = queue.Queue()
        self._id = 0
        self.proc = subprocess.Popen(
            [command] + list(args), cwd=root, env=coding._env(),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()
        self._initialize()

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
            if not length:
                continue
            body = stream.read(length)
            try:
                message = json.loads(body.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue
            message_id = message.get("id")
            if message_id is not None and message_id in self.pending:
                self.pending.pop(message_id).put(message)
            else:
                self.messages.put(message)

    def _drain(self):
        try:
            for _ in self.proc.stderr:
                pass
        except Exception:
            pass

    def _send(self, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        header = b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n"
        self.proc.stdin.write(header + body)
        self.proc.stdin.flush()

    def request(self, method, params=None, timeout=30):
        self._id += 1
        request_id = self._id
        box = queue.Queue()
        self.pending[request_id] = box
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method,
                    "params": params or {}})
        try:
            message = box.get(timeout=timeout)
        except queue.Empty:
            self.pending.pop(request_id, None)
            raise LspError("LSP_TIMEOUT", f"{method} 超时")
        if "error" in message:
            raise LspError("LSP_ERROR", str(message["error"])[:300])
        return message.get("result") or {}

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def _initialize(self):
        root_uri = "file:///" + self.root.replace("\\", "/").lstrip("/")
        self.request("initialize", {
            "processId": os.getpid(), "rootUri": root_uri, "capabilities": {},
            "workspaceFolders": [{"uri": root_uri, "name": "workspace"}]})
        self.notify("initialized", {})

    def _open(self, path):
        full, uri = self._document(path)
        if uri in self.opened:
            return full, uri
        with open(full, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        language = {".py": "python", ".ts": "typescript",
                    ".tsx": "typescriptreact", ".js": "javascript",
                    ".go": "go", ".rs": "rust"}.get(
            os.path.splitext(full)[1].lower(), "plaintext")
        self.notify("textDocument/didOpen", {
            "textDocument": {"uri": uri, "languageId": language,
                             "version": 1, "text": text}})
        self.opened.add(uri)
        return full, uri

    def _document(self, path):
        _, full, rel = localfiles.resolve_for_user(
            self.grant_id, self.user_id, path, "read", True)
        uri = "file:///" + full.replace("\\", "/").lstrip("/")
        return full, uri

    def query(self, method, path, line, character):
        _, uri = self._open(path)
        return self.request(method, {
            "textDocument": {"uri": uri},
            "position": {"line": max(0, int(line)), "character": max(0, int(character))}})

    def close(self):
        try:
            self.request("shutdown", {}, timeout=5)
            self.notify("exit", {})
        except Exception:
            pass
        try:
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()


def start(user_id, grant_id, language="", command="", args=None):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "read")
    root = coding._cwd(grant, user_id, "")
    command = command or {"python": "pylsp",
                          "typescript": "typescript-language-server",
                          "javascript": "typescript-language-server"}.get(
        str(language or "").lower(), "")
    if not command:
        raise LspError("LSP_UNSUPPORTED", "请指定语言服务器命令")
    session = Session(user_id, grant_id, root, command, args or [])
    with LOCK:
        SESSIONS[session.id] = session
    return {"session_id": session.id, "command": command,
            "root": os.path.relpath(root, grant["root"])}


def get(session_id, user_id):
    session = SESSIONS.get(session_id)
    if not session or session.user_id != user_id:
        raise LspError("LSP_NOT_FOUND", "语言服务器不存在", 404)
    return session


def hover(session_id, user_id, path, line, character=0):
    return {"result": get(session_id, user_id).query(
        "textDocument/hover", path, line, character)}


def definition(session_id, user_id, path, line, character=0):
    return {"result": get(session_id, user_id).query(
        "textDocument/definition", path, line, character)}


def close(session_id, user_id):
    session = get(session_id, user_id)
    session.close()
    with LOCK:
        SESSIONS.pop(session_id, None)
    return {"ok": True}