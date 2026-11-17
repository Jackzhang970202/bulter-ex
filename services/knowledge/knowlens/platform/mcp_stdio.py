# -*- coding: utf-8 -*-
"""Minimal MCP stdio client: initialize, tools/list and tools/call.

Servers are launched without a shell from an allow-listed interpreter, and
every call is approval-gated by the caller (``skill_run`` / ``mcp_stdio``).
"""
import json
import os
import queue
import subprocess
import threading
import time

ALLOWED = {"python", "python3", "node", "npx", "uvx", "uv", "deno", "bun"}
PROTOCOL = "2024-11-05"


class MCPError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _check(command):
    command = str(command or "").strip()
    exe = os.path.basename(command).lower()
    if exe.endswith(".exe"):
        exe = exe[:-4]
    if exe not in ALLOWED:
        raise MCPError("MCP_COMMAND_DENIED", "不允许的 MCP 启动命令: " + exe)
    return command


class Session:
    def __init__(self, command, args=None, env=None, timeout=20):
        self.timeout = timeout
        self.lines = queue.Queue()
        self.proc = subprocess.Popen(
            [_check(command)] + [str(a) for a in (args or [])],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
            errors="replace", bufsize=1,
            env={**os.environ, **(env or {})})
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()
        self._id = 0

    def _read(self):
        for line in self.proc.stdout:
            line = line.strip()
            if line:
                self.lines.put(line)

    def _drain(self):
        try:
            for _ in self.proc.stderr:
                pass
        except Exception:
            pass

    def _send(self, payload):
        self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _wait(self, request_id, timeout=None):
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            try:
                line = self.lines.get(timeout=max(0.1, deadline - time.time()))
            except queue.Empty:
                break
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == request_id:
                if "error" in msg:
                    raise MCPError("MCP_ERROR",
                                   str(msg["error"].get("message"))[:300])
                return msg.get("result") or {}
        raise MCPError("MCP_TIMEOUT", "MCP 服务响应超时")

    def request(self, method, params=None, timeout=None):
        self._id += 1
        self._send({"jsonrpc": "2.0", "id": self._id, "method": method,
                    "params": params or {}})
        return self._wait(self._id, timeout)

    def initialize(self):
        result = self.request("initialize", {
            "protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "KnowLens", "version": "0.3.0"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return result

    def tools(self):
        result = self.request("tools/list", {})
        return result.get("tools") or []

    def call(self, name, arguments=None, timeout=None):
        return self.request("tools/call", {
            "name": name, "arguments": arguments or {}}, timeout)

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()

    def __enter__(self):
        self.initialize()
        return self

    def __exit__(self, *exc):
        self.close()


def list_tools(command, args=None, env=None, timeout=20):
    with Session(command, args, env, timeout) as session:
        return session.tools()


def call_tool(command, args=None, env=None, tool="", arguments=None,
              timeout=60):
    with Session(command, args, env, timeout) as session:
        result = session.call(tool, arguments or {}, timeout)
    texts = []
    for item in result.get("content") or []:
        if item.get("type") == "text":
            texts.append(str(item.get("text") or ""))
    output = "\n".join(texts)
    return {"ok": not result.get("isError"), "output": output[:20000],
            "is_error": bool(result.get("isError")),
            "structured": result.get("structuredContent") or {}}