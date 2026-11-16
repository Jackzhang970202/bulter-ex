# -*- coding: utf-8 -*-
"""Real-repository benchmark: inject small bugs into this repo's modules and
ask the agent to fix them, then run the matching existing tests.

Usage:
    python scripts/real_repo_benchmark.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="kl-realrepo-"))

TASKS = [
    {
        "name": "dlp-id-regex",
        "file": "knowlens/security/dlp.py",
        "find": "([1-9]\\d{5}(?:19|20)",
        "replace": "([2-9]\\d{5}(?:19|20)",
        "test": "tests/test_security_dlp.py",
        "selector": "test_01",
    },
    {
        "name": "patch-context",
        "file": "knowlens/coding/patch.py",
        "find": 'if index >= len(lines) or lines[index].rstrip("\\r\\n") != body:\n                    raise PatchError("PATCH_CONFLICT",\n                                     f"{path}:{index + 1} 删除行不匹配")',
        "replace": 'if False:\n                    raise PatchError("PATCH_CONFLICT",\n                                     f"{path}:{index + 1} 删除行不匹配")',
        "test": "tests/test_coding.py",
        "selector": "patch_engine",
    },
    {
        "name": "backup-checksum",
        "file": "knowlens/ops/backup.py",
        "find": 'if hashlib.sha256(data).hexdigest() != manifest.get("sha256"):',
        "replace": "if False:",
        "test": "tests/test_backup.py",
        "selector": "tampered",
    },
]

COPY_DIRS = ("knowlens", "tests", "vendor", "catalog", "web")


def _prepare():
    workspace = tempfile.mkdtemp(prefix="kl-realrepo-ws-")
    for name in COPY_DIRS:
        source = os.path.join(ROOT, name)
        if os.path.isdir(source):
            shutil.copytree(source, os.path.join(workspace, name),
                            ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("requirements.txt", "pytest.ini", "setup.cfg"):
        source = os.path.join(ROOT, name)
        if os.path.isfile(source):
            shutil.copy2(source, workspace)
    for task in TASKS:
        path = os.path.join(workspace, task["file"])
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
        if task["find"] not in text:
            raise SystemExit("mutation target not found: " + task["name"])
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace(task["find"], task["replace"], 1))
    return workspace


def _run_tests(workspace, task):
    command = [sys.executable, "-m", "pytest", task["test"], "-q",
               "-k", task["selector"]]
    started = time.time()
    proc = subprocess.run(command, cwd=workspace, capture_output=True,
                          text=True, timeout=600)
    return {"exit_code": proc.returncode, "ms": int(
        (time.time() - started) * 1000),
        "tail": (proc.stdout or "")[-600:]}


def main():
    from knowlens import db
    from knowlens.harness import loop as harness_loop, session as hsession
    from knowlens.localfiles import schema as lf_schema
    from knowlens.localfiles import service as localfiles
    from knowlens.orchestrator import schema as orch_schema
    from knowlens.platform import schema as pf_schema
    from knowlens.server import prepare

    db.init()
    pf_schema.init()
    lf_schema.init()
    orch_schema.init()
    prepare()
    workspace = _prepare()
    grant = localfiles.create_grant(
        "u_admin", workspace, "real-repo", "read,write,delete,watch")["id"]
    tools = ["local_grants", "local_list", "local_read", "local_write"]
    results = []
    for task in TASKS:
        baseline = _run_tests(workspace, task)
        attempts = []
        fixed = False
        last_tail = baseline["tail"]
        for attempt in range(1, 4):
            goal = (("授权目录 grant_id=%s。仓库中 %s 的既有测试失败。"
                     "请阅读该模块和测试，只修复该模块中的缺陷，使以下测试通过；"
                     "不要修改测试。最近一次失败输出：" + chr(10) + "%s")
                    % (grant, task["file"], last_tail[-1200:]))
            session = hsession.create(kind="realrepo", user_id="u_admin",
                                      title="%s-%d" % (task["name"], attempt),
                                      profile="worker")
            started = time.time()
            state = "error"
            try:
                for event in harness_loop.run(
                        session["id"], goal, approval_mode="auto",
                        max_steps=10, tool_names=tools):
                    if event.get("type") == "done":
                        state = "done"
                    elif event.get("type") == "error":
                        state = "error"
            except Exception as exc:
                state = f"error:{type(exc).__name__}"
            after = _run_tests(workspace, task)
            last_tail = after["tail"]
            attempts.append({"attempt": attempt, "state": state,
                             "exit_code": after["exit_code"],
                             "ms": int((time.time() - started) * 1000)})
            if after["exit_code"] == 0:
                fixed = True
                break
        results.append({
            "task": task["name"],
            "baseline_failed": baseline["exit_code"] != 0,
            "fixed": fixed, "attempts": attempts,
            "final_tail": last_tail})
    passed = sum(1 for item in results if item["fixed"])
    print(json.dumps({"total": len(results), "passed": passed,
                      "pass_rate": round(passed / len(results), 4),
                      "results": results,
                      "model": __import__("knowlens").llm.status()},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
