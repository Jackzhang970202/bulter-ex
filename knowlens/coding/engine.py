# -*- coding: utf-8 -*-
"""Controlled access to external coding engines (Claude Code/Codex/Aider...)."""
import os
import shutil
import subprocess
import time

from ..localfiles import service as localfiles
from ..platform import sandbox
from . import service as coding

ALLOWED = {"claude", "codex", "aider", "cursor-agent", "omp"}
PASSTHROUGH = ("ANTHROPIC_", "OPENAI_", "CLAUDE_", "CODEX_", "GEMINI_",
               "AZURE_OPENAI_", "OLLAMA_")
MAX_OUTPUT = 200_000


class EngineError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _env():
    env = coding._env()
    for key, value in os.environ.items():
        if any(key.startswith(prefix) for prefix in PASSTHROUGH):
            env[key] = value
    return env


def _find(engine, path=""):
    name = os.path.basename(str(engine or "")).lower()
    for suffix in (".exe", ".cmd", ".bat", ".ps1"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
    if name not in ALLOWED:
        raise EngineError("ENGINE_DENIED", "不允许的外部引擎: " + name)
    if path:
        full = path if os.path.isabs(path) else shutil.which(path) or ""
    else:
        full = shutil.which(name) or ""
    if not full or not os.path.isfile(full):
        raise EngineError("ENGINE_NOT_INSTALLED",
                          f"未找到外部引擎 {name}，请先安装并加入 PATH", 404)
    return name, full


def run(grant_id, user_id, engine, prompt, cwd="", timeout=300, path="",
        extra_args=None, runner=None):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "write")
    name, exe = _find(engine, path)
    workdir = coding._cwd(grant, user_id, cwd)
    args = [exe] + list(extra_args or [])
    timeout = max(5, min(int(timeout or 300), 1800))
    started = time.time()
    if runner is not None:
        result = runner(exe, args, workdir, str(prompt or ""), _env())
        return {"engine": name, "exit_code": result.get("exit_code", 0),
                "stdout": str(result.get("stdout") or "")[:MAX_OUTPUT],
                "stderr": str(result.get("stderr") or "")[:MAX_OUTPUT],
                "ms": int((time.time() - started) * 1000), "sandbox": "injected"}
    job = sandbox.create() if sandbox.available() else None
    proc = subprocess.Popen(args, cwd=workdir, env=_env(),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    if job:
        try:
            sandbox.assign(job, proc)
        except Exception:
            sandbox.close(job)
            job = None
    timed_out = False
    try:
        stdout, stderr = proc.communicate(input=str(prompt or ""),
                                          timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        if not sandbox.terminate(job):
            try:
                proc.kill()
            except Exception:
                pass
        stdout, stderr = proc.communicate(timeout=10)
    finally:
        sandbox.close(job)
    return {"engine": name, "exit_code": None if timed_out else proc.returncode,
            "timed_out": timed_out, "stdout": (stdout or "")[:MAX_OUTPUT],
            "stderr": (stderr or "")[:MAX_OUTPUT],
            "ms": int((time.time() - started) * 1000),
            "sandbox": "job" if job else "none"}