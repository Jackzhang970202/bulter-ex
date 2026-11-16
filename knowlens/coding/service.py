# -*- coding: utf-8 -*-
"""Workspace-confined command and Git execution (no OS sandbox)."""
import os
import re
import shlex
import subprocess
import sys
import time

from ..localfiles import service as localfiles
from ..platform import sandbox

ALLOWED = {"python", "python3", "pytest", "py.test", "node", "npm", "npx",
           "go", "cargo", "git", "ls", "dir", "cat", "type", "rg", "grep",
           "echo", "pwd", "where", "which"}
DENY_ARGS = (";", "|", "&", ">", "<", "`", "$(", "&&", "||")
MAX_OUTPUT = 100_000
MAX_TIMEOUT = 1800


class CodingError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _env():
    keep = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP",
            "HOME", "USERPROFILE", "PATHEXT", "COMSPEC", "NUMBER_OF_PROCESSORS",
            "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["CI"] = "1"
    return env


def _cwd(grant, user_id, cwd):
    rel = str(cwd or "").strip().replace("\\", "/")
    if rel in ("", "."):
        full = os.path.realpath(grant["root"])
    else:
        _, full, _ = localfiles.resolve_for_user(grant["id"], user_id,
                                                 rel, "write", True)
    if not os.path.isdir(full):
        raise CodingError("CODE_COMMAND_DENIED", "cwd 不是目录")
    return full


def _split(command):
    """Split a command line without letting the shell interpret it."""
    args = shlex.split(command, posix=(os.name != "nt"))
    if os.name == "nt":
        cleaned = []
        for arg in args:
            if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in "\"'":
                arg = arg[1:-1].replace('\\"', '"')
            elif len(arg) >= 2 and arg[0] == '"':
                arg = arg[1:].replace('\\"', '"')
            cleaned.append(arg)
        args = cleaned
    return args


def run(grant_id, user_id, command, cwd="", timeout=120):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "write")
    command = str(command or "").strip()
    if not command:
        raise CodingError("CODE_COMMAND_DENIED", "命令不能为空")
    if any(token in command for token in DENY_ARGS):
        raise CodingError("CODE_COMMAND_DENIED", "命令包含不允许的 shell 元字符")
    try:
        args = _split(command)
    except ValueError as exc:
        raise CodingError("CODE_COMMAND_DENIED", f"命令解析失败: {exc}")
    if not args:
        raise CodingError("CODE_COMMAND_DENIED", "命令不能为空")
    exe = os.path.basename(args[0]).lower()
    if exe.endswith(".exe"):
        exe = exe[:-4]
    if exe not in ALLOWED:
        raise CodingError("CODE_COMMAND_DENIED", f"不允许的命令: {exe}")
    if exe in ("npm", "npx") and len(args) > 1 and args[1] in (
            "install", "i", "add", "publish"):
        raise CodingError("CODE_COMMAND_DENIED", "依赖安装需要单独审批/沙箱")
    if exe in ("pip", "python", "python3") and "install" in args[1:3]:
        raise CodingError("CODE_COMMAND_DENIED", "依赖安装需要单独审批/沙箱")
    if any(str(a).startswith("..") for a in args[1:]):
        raise CodingError("CODE_COMMAND_DENIED", "参数不能越出授权目录")
    workdir = _cwd(grant, user_id, cwd)
    timeout = max(1, min(int(timeout or 120), MAX_TIMEOUT))
    started = time.time()
    job = sandbox.create() if sandbox.available() else None
    proc = subprocess.Popen(args, cwd=workdir, env=_env(),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    sandbox_error = ""
    sandbox_used = bool(job)
    if job:
        try:
            sandbox.assign(job, proc)
        except Exception as exc:
            sandbox_error = f"{type(exc).__name__}: {exc}"[:200]
            sandbox.close(job)
            job = None
            sandbox_used = False
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            if not sandbox.terminate(job):
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID",
                                    str(proc.pid)],
                                   capture_output=True, timeout=10)
                else:
                    proc.kill()
        except Exception:
            pass
        stdout, stderr = proc.communicate(timeout=10)
    finally:
        sandbox.close(job)
    stdout = (stdout or "")[:MAX_OUTPUT]
    stderr = (stderr or "")[:MAX_OUTPUT]
    return {
        "command": command, "cwd": os.path.relpath(workdir, grant["root"]),
        "exit_code": None if timed_out else proc.returncode,
        "timed_out": timed_out, "ms": int((time.time() - started) * 1000),
        "stdout": stdout, "stderr": stderr,
        "sandbox": "job" if sandbox_used else "none",
        "sandbox_error": sandbox_error,
        "truncated": len(stdout) >= MAX_OUTPUT or len(stderr) >= MAX_OUTPUT,
    }


def git(grant_id, user_id, args, cwd="", timeout=60):
    parts = args if isinstance(args, list) else [str(args or "status")]
    safe = [str(p) for p in parts if not any(t in str(p) for t in DENY_ARGS)]
    if not safe:
        safe = ["status"]
    if safe[0] in ("push", "reset", "clean", "rebase", "merge"):
        raise CodingError("CODE_COMMAND_DENIED",
                          "该 Git 操作需要单独确认/审批")
    return run(grant_id, user_id, "git " + " ".join(safe), cwd, timeout)


TEST_COUNT = re.compile(r"(\d+)\s+(passed|failed|error|errors|skipped|xfailed|xpassed)")
TEST_TIME = re.compile(r"in\s+([0-9.]+)s")


def parse_test_output(text):
    """Parse pytest/unittest-ish output into a structured summary."""
    text = str(text or "")
    summary = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0,
               "duration_s": None}
    for value, kind in TEST_COUNT.findall(text):
        key = {"error": "errors"}.get(kind, kind)
        if key in summary:
            summary[key] += int(value)
    match = TEST_TIME.search(text)
    if match:
        try:
            summary["duration_s"] = float(match.group(1))
        except ValueError:
            pass
    failures = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("FAILED ", "ERROR ")):
            failures.append(stripped[:300])
    return {"summary": summary, "failures": failures[:50]}


def run_tests(grant_id, user_id, command="", cwd="", timeout=600):
    result = run(grant_id, user_id, command or "pytest -q", cwd, timeout)
    parsed = parse_test_output((result.get("stdout") or "") + "\n" +
                               (result.get("stderr") or ""))
    return {"command": result["command"], "exit_code": result["exit_code"],
            "timed_out": result["timed_out"], "ms": result["ms"],
            "summary": parsed["summary"], "failures": parsed["failures"],
            "stdout_tail": (result.get("stdout") or "")[-4000:],
            "stderr_tail": (result.get("stderr") or "")[-2000:],
            "sandbox": result.get("sandbox", "none")}
