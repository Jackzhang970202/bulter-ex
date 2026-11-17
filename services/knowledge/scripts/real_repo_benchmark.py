# -*- coding: utf-8 -*-
"""Real-repository benchmark: inject one small bug per task into this repo,
ask the agent to fix it, then run the matching existing test.

Each task gets its own workspace copy, so a fix for one task cannot leak into
another. The mutation must make the selected test fail before the agent runs.

Usage:
    python scripts/real_repo_benchmark.py             # all tasks
    python scripts/real_repo_benchmark.py --limit 5   # first five
    python scripts/real_repo_benchmark.py --only dlp-id-regex
    python scripts/real_repo_benchmark.py --baseline   # mutations only, no model
"""
import argparse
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
# The benchmark is unattended; a tenant daily budget inherited from the host
# environment would starve later tasks with BUDGET_EXCEEDED.
os.environ["KNOWLENS_DAILY_TOKENS"] = "0"

TASKS = [
    {"name": "dlp-id-regex", "file": "knowlens/security/dlp.py",
     "find": r"([1-9]\d{5}(?:19|20)", "replace": r"([2-9]\d{5}(?:19|20)",
     "test": "tests/test_security_dlp.py", "selector": "test_01"},
    {"name": "dlp-phone", "file": "knowlens/security/dlp.py",
     "find": r"(1[3-9]\d{9})", "replace": r"(1[4-9]\d{9})",
     "test": "tests/test_security_dlp.py", "selector": "test_01"},
    {"name": "dlp-bank", "file": "knowlens/security/dlp.py",
     "find": r"(\d{16,19})", "replace": r"(\d{16,18})",
     "test": "tests/test_security_dlp.py", "selector": "test_01"},
    {"name": "queue-retry", "file": "knowlens/jobs/queue.py",
     "find": "if retryable and attempts < max_attempts:",
     "replace": "if retryable and attempts <= max_attempts:",
     "test": "tests/test_jobs.py", "selector": "test_02"},
    {"name": "queue-recover", "file": "knowlens/jobs/queue.py",
     "find": "SELECT id,task_id FROM jobs WHERE status IN ('running','queued')",
     "replace": "SELECT id,task_id FROM jobs WHERE status IN ('queued')",
     "test": "tests/test_jobs.py", "selector": "test_03"},
    {"name": "queue-retry-dead", "file": "knowlens/jobs/queue.py",
     "find": "UPDATE jobs SET status='queued',attempts=0,run_at=?",
     "replace": "UPDATE jobs SET status='queued',attempts=3,run_at=?",
     "test": "tests/test_jobs.py", "selector": "test_05"},
    {"name": "backup-checksum", "file": "knowlens/ops/backup.py",
     "find": 'if hashlib.sha256(data).hexdigest() != manifest.get("sha256"):',
     "replace": "if False:",
     "test": "tests/test_backup.py", "selector": "tampered"},
    {"name": "backup-manifest-sha", "file": "knowlens/ops/backup.py",
     "find": '"sha256": _sha256(snapshot), "bytes":',
     "replace": '"sha256": "", "bytes":',
     "test": "tests/test_backup.py", "selector": "test_01"},
    {"name": "gateway-tokens-today", "file": "knowlens/gateway/service.py",
     "find": "SELECT COALESCE(SUM(in_tokens+out_tokens),0) used",
     "replace": "SELECT COALESCE(SUM(in_tokens),0) used",
     "test": "tests/test_gateway.py", "selector": "test_05"},
    {"name": "gateway-budget-exceeded", "file": "knowlens/gateway/service.py",
     "find": '"exceeded": bool(budget and used >= budget)}',
     "replace": '"exceeded": bool(budget and used >= budget * 2)}',
     "test": "tests/test_gateway.py", "selector": "test_05"},
    {"name": "gateway-remaining", "file": "knowlens/gateway/service.py",
     "find": '"remaining": max(0, budget - used) if budget else None,',
     "replace": '"remaining": max(0, budget + used) if budget else None,',
     "test": "tests/test_gateway.py", "selector": "test_05"},
    {"name": "delivery-cycle", "file": "knowlens/delivery/graph.py",
     "find": '            raise GraphError("next 存在环: " + node_id)',
     "replace": "            return",
     "test": "tests/test_delivery.py", "selector": "test_01"},
    {"name": "pdf-range", "file": "knowlens/pdf/service.py",
     "find": "indexes.extend(range(start - 1, end))",
     "replace": "indexes.extend(range(start, end))",
     "test": "tests/test_pdf.py", "selector": "test_02"},
    {"name": "pdf-rotate", "file": "knowlens/pdf/service.py",
     "find": "            page.rotate(degrees)",
     "replace": "            page.rotate(-degrees)",
     "test": "tests/test_pdf.py", "selector": "test_03"},
    {"name": "pdf-delete", "file": "knowlens/pdf/service.py",
     "find": "keep = [index for index in range(total) if index not in drop]",
     "replace": "keep = [index for index in range(total) if index in drop]",
     "test": "tests/test_pdf.py", "selector": "test_05"},
    {"name": "update-signature", "file": "knowlens/desktop/service.py",
     "find": '    try:\n        pub.verify(base64.b64decode(manifest.get("signature") or ""),\n'
             '                   _message(manifest))\n    except Exception:\n'
             '        raise UpdateError("UPDATE_SIGNATURE_INVALID", "更新包签名校验失败")',
     "replace": '    try:\n        pub.verify(base64.b64decode(manifest.get("signature") or ""),\n'
                '                   _message(manifest))\n    except Exception:\n'
                '        return',
     "test": "tests/test_desktop_update.py", "selector": "test_02"},
    {"name": "update-hash", "file": "knowlens/desktop/service.py",
     "find": 'if digest.hexdigest() != str(expected_sha or "").lower():',
     "replace": "if False:",
     "test": "tests/test_desktop_update.py", "selector": "test_06"},
    {"name": "update-version", "file": "knowlens/desktop/service.py",
     "find": '"update_available": _version(manifest.get("version")) > _version(current),',
     "replace": '"update_available": _version(manifest.get("version")) < _version(current),',
     "test": "tests/test_desktop_update.py", "selector": "test_04"},
    {"name": "patch-offset", "file": "knowlens/coding/patch.py",
     "find": '        start = max(0, hunk["old_start"] - 1)',
     "replace": '        start = max(0, hunk["old_start"])',
     "test": "tests/test_coding.py", "selector": "patch_engine"},
    {"name": "patch-removal", "file": "knowlens/coding/patch.py",
     "find": '                if index >= len(lines) or lines[index].rstrip("\\r\\n") != body:\n'
             '                    raise PatchError("PATCH_CONFLICT",\n'
             '                                     f"{path}:{index + 1} 删除行不匹配")',
     "replace": '                if index >= len(lines) or lines[index].rstrip("\\r\\n") == body:\n'
                '                    raise PatchError("PATCH_CONFLICT",\n'
                '                                     f"{path}:{index + 1} 删除行不匹配")',
     "test": "tests/test_coding.py", "selector": "patch_engine"},
    {"name": "otlp-trace-id", "file": "knowlens/observability/otlp.py",
     "find": 'trace_id = _hex("trace:" + session_id, 32)',
     "replace": 'trace_id = _hex("trace:" + session_id, 16)',
     "test": "tests/test_observability.py", "selector": "test_otlp_export"},
    {"name": "otlp-tool-name", "file": "knowlens/observability/otlp.py",
     "find": '"name": "knowlens.tool." + name,',
     "replace": '"name": "knowlens.tools." + name,',
     "test": "tests/test_observability.py", "selector": "test_otlp_export"},
    {"name": "otlp-tool-end", "file": "knowlens/observability/otlp.py",
     "find": '                spans[index]["endTimeUnixNano"] = str(\n'
             '                    int(spans[index]["startTimeUnixNano"]) + ms * 1_000_000)',
     "replace": '                spans[index]["endTimeUnixNano"] = str(\n'
                '                    int(spans[index]["startTimeUnixNano"]) - ms * 1_000_000)',
     "test": "tests/test_observability.py", "selector": "test_otlp_export"},
    {"name": "chunk-overlap-cap", "file": "knowlens/chunker/strategy.py",
     "find": "if cfg.chunk_size > 0 and cfg.chunk_overlap > cfg.chunk_size // 2:",
     "replace": "if cfg.chunk_size > 0 and cfg.chunk_overlap > cfg.chunk_size:",
     "test": "tests/test_chunker.py", "selector": "overlap_not_exceeding"},
    {"name": "chunk-token-cap", "file": "knowlens/chunker/strategy.py",
     "find": "if budget > 0 and budget < cfg.chunk_size:",
     "replace": "if budget > cfg.chunk_size:",
     "test": "tests/test_chunker.py", "selector": "token_limit"},
    {"name": "chunk-heading-primary", "file": "knowlens/chunker/heading.py",
     "find": "    if primary == 0:\n        return split_text(text, cfg)",
     "replace": "    if primary > 0:\n        return split_text(text, cfg)",
     "test": "tests/test_chunker.py", "selector": "sections_and_breadcrumbs"},
    {"name": "header-frame", "file": "knowlens/server.py",
     "find": 'response.headers.setdefault("X-Frame-Options", "DENY")',
     "replace": 'response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")',
     "test": "tests/test_security_headers.py", "selector": "test_01"},
    {"name": "header-csp", "file": "knowlens/server.py",
     "find": '"frame-ancestors \'none\'; base-uri \'self\'")',
     "replace": '"base-uri \'self\'")',
     "test": "tests/test_security_headers.py", "selector": "test_01"},
    {"name": "accounts-lock-check", "file": "knowlens/accounts/service.py",
     "find": 'row.get("locked_until") and row["locked_until"] > _now()',
     "replace": 'row.get("locked_until") and row["locked_until"] < _now()',
     "test": "tests/test_accounts.py", "selector": "test_05"},
    {"name": "accounts-lock-threshold", "file": "knowlens/accounts/service.py",
     "find": "    if count >= 5:",
     "replace": "    if count >= 6:",
     "test": "tests/test_accounts.py", "selector": "test_05"},
]

COPY_DIRS = ("knowlens", "tests", "vendor", "catalog", "web")
COPY_FILES = ("requirements.txt", "pytest.ini", "setup.cfg")


def _copy_tree(source, target):
    for name in COPY_DIRS:
        path = os.path.join(source, name)
        if os.path.isdir(path):
            shutil.copytree(path, os.path.join(target, name),
                            ignore=shutil.ignore_patterns("__pycache__"))
    for name in COPY_FILES:
        path = os.path.join(source, name)
        if os.path.isfile(path):
            shutil.copy2(path, os.path.join(target, name))


def _template():
    workspace = tempfile.mkdtemp(prefix="kl-realrepo-template-")
    _copy_tree(ROOT, workspace)
    return workspace


def _workspace(template, task):
    workspace = tempfile.mkdtemp(prefix="kl-realrepo-%s-" % task["name"])
    _copy_tree(template, workspace)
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
    # Tests must not share the harness database: a failing test can leave
    # state behind (e.g. a token budget) that would starve later agent runs.
    test_home = tempfile.mkdtemp(prefix="kl-realrepo-test-")
    started = time.time()
    try:
        proc = subprocess.run(command, cwd=workspace, capture_output=True,
                              text=True, timeout=600,
                              env=dict(os.environ, KNOWLENS_HOME=test_home))
    finally:
        shutil.rmtree(test_home, ignore_errors=True)
    return {"exit_code": proc.returncode, "ms": int(
        (time.time() - started) * 1000),
        "tail": (proc.stdout or "")[-600:]}


def _baseline(task):
    template = _template()
    try:
        workspace = _workspace(template, task)
        try:
            result = _run_tests(workspace, task)
            result["failed_as_expected"] = result["exit_code"] != 0
            return result
        finally:
            shutil.rmtree(workspace, ignore_errors=True)
    finally:
        shutil.rmtree(template, ignore_errors=True)


def _run_task(task, template):
    from knowlens.harness import loop as harness_loop, session as hsession
    from knowlens.localfiles import service as localfiles

    workspace = _workspace(template, task)
    try:
        baseline = _run_tests(workspace, task)
        if baseline["exit_code"] == 0:
            return {"task": task["name"], "baseline_failed": False,
                    "fixed": False, "attempts": [],
                    "invalid_mutation": True,
                    "final_tail": baseline["tail"]}
        grant = localfiles.create_grant(
            "u_admin", workspace, "real-repo-" + task["name"],
            "read,write,delete,watch")["id"]
        tools = ["local_grants", "local_list", "local_read", "local_write"]
        attempts = []
        fixed = False
        last_tail = baseline["tail"]
        try:
            with open(os.path.join(workspace, task["test"]), "r",
                      encoding="utf-8", errors="replace") as fh:
                test_source = fh.read()[-1800:]
        except OSError:
            test_source = ""
        for attempt in range(1, 3):
            goal = (("授权目录 grant_id=%s。本次任务只修 %s：该文件被注入了一个"
                     "小缺陷，%s 因此失败。请只阅读该文件，只修改 %s，"
                     "不要修改测试或其他文件。测试文件摘录（只读）："
                     + chr(10) + "%s" + chr(10) + "最近一次失败输出："
                     + chr(10) + "%s")
                    % (grant, task["file"], task["test"], task["file"],
                       test_source, last_tail[-800:]))
            session = hsession.create(kind="realrepo", user_id="u_admin",
                                      title="%s-%d" % (task["name"], attempt),
                                      profile="worker")
            started = time.time()
            state = "error"
            try:
                for event in harness_loop.run(
                        session["id"], goal, approval_mode="auto",
                        max_steps=6, tool_names=tools, temperature=0.0,
                        system=(
                            "你是修复缺陷的工程师。只允许修改用户指定的文件，"
                            "不要修改测试。先读文件，再用 local_write 写回完整文件。"
                            "不要输出长篇推理，不要浏览无关文件；修好后立即结束。")):
                    if event.get("type") == "done":
                        state = "done"
                    elif event.get("type") == "error":
                        state = "error"
            except Exception as exc:
                state = "error:%s" % type(exc).__name__
            after = _run_tests(workspace, task)
            last_tail = after["tail"]
            attempts.append({"attempt": attempt, "state": state,
                             "exit_code": after["exit_code"],
                             "ms": int((time.time() - started) * 1000)})
            if after["exit_code"] == 0:
                fixed = True
                break
        return {"task": task["name"], "baseline_failed": True,
                "fixed": fixed, "attempts": attempts,
                "final_tail": last_tail}
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--only", default="")
    parser.add_argument("--baseline", action="store_true",
                        help="only verify that each mutation fails")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    tasks = TASKS
    if args.only:
        tasks = [t for t in tasks if t["name"] == args.only]
    if args.limit:
        tasks = tasks[:args.limit]
    if not tasks:
        raise SystemExit("no tasks selected")

    if args.baseline:
        results = []
        for task in tasks:
            item = _baseline(task)
            item["task"] = task["name"]
            results.append(item)
            print(json.dumps(item, ensure_ascii=False))
        passed = sum(1 for r in results if r.get("failed_as_expected"))
        print(json.dumps({"total": len(results), "failed_as_expected": passed},
                         ensure_ascii=False))
        return

    from knowlens import db
    from knowlens.harness import session as hsession  # noqa: F401
    from knowlens.localfiles import schema as lf_schema
    from knowlens.orchestrator import schema as orch_schema
    from knowlens.platform import schema as pf_schema
    from knowlens.server import prepare

    db.init()
    pf_schema.init()
    lf_schema.init()
    orch_schema.init()
    prepare()
    template = _template()
    results = []
    try:
        for task in tasks:
            started = time.time()
            item = _run_task(task, template)
            item["seconds"] = round(time.time() - started, 1)
            results.append(item)
            print(json.dumps(item, ensure_ascii=False), flush=True)
    finally:
        shutil.rmtree(template, ignore_errors=True)
    passed = sum(1 for item in results if item["fixed"])
    report = {"total": len(results), "passed": passed,
              "pass_rate": round(passed / len(results), 4),
              "results": results,
              "model": __import__("knowlens").llm.status()}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()