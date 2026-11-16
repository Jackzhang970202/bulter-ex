# -*- coding: utf-8 -*-
"""Run N coding tasks through the real agent loop and report the pass rate.

Usage:
    python scripts/real_model_benchmark.py [count]

Each task asks the agent (through the event-sourced harness, real model) to
make a small function return an expected value inside a granted folder. The
agent gets local file tools only; approvals are automatic and interactive
questions are disabled so the run is unattended.
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="kl-realbench-"))

BENCH_TOOLS = ["local_grants", "local_list", "local_read", "local_write",
               "todo_write", "artifact_write"]


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    from knowlens import db
    from knowlens.coding import benchmark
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

    workspace = tempfile.mkdtemp(prefix="kl-realws-")
    base = os.path.join(workspace, "benchmarks")
    for index in range(1, count + 1):
        task = "task_%02d" % index
        folder = os.path.join(base, task)
        os.makedirs(folder)
        module = "value_%s" % task
        with open(os.path.join(folder, "task.md"), "w", encoding="utf-8") as fh:
            fh.write("# 任务 %d\n\n让 get_value() 返回 %d。\n" % (index, index))
        with open(os.path.join(folder, module + ".py"), "w",
                  encoding="utf-8") as fh:
            fh.write("def get_value():\n    return 0\n")
        with open(os.path.join(folder, "test_%s.py" % task), "w",
                  encoding="utf-8") as fh:
            fh.write("import os, sys\n"
                     "sys.path.insert(0, os.path.dirname(__file__))\n"
                     "from %s import get_value\n\n"
                     "def test_value():\n    assert get_value() == %d\n"
                     % (module, index))
    grant = localfiles.create_grant(
        "u_admin", workspace, "real-bench", "read,write,delete,watch")["id"]
    histories = {}
    for index in range(1, count + 1):
        task = "task_%02d" % index
        goal = ("授权目录的 grant_id 是 %s。请读取 benchmarks/%s/ 下的文件，"
                "修改 value 模块使对应测试断言通过；只改该目录内的文件，"
                "不要修改测试。完成后直接汇报。"
                % (grant, task))
        session = hsession.create(kind="bench", user_id="u_admin",
                                  title="realbench-" + task, profile="worker")
        started = time.time()
        state = "error"
        output = ""
        try:
            for event in harness_loop.run(
                    session["id"], goal, approval_mode="auto", max_steps=8,
                    tool_names=BENCH_TOOLS):
                if event.get("type") == "assistant/message":
                    output = ((event.get("payload") or {}).get("output") or "")
                elif event.get("type") == "done":
                    state = "done"
                elif event.get("type") == "error":
                    state = "error"
        except Exception as exc:
            state = "error"
            output = f"{type(exc).__name__}: {exc}"
        histories[task] = {"state": state, "ms": int(
            (time.time() - started) * 1000), "output": output[:300]}
    result = benchmark.run_suite(grant, "u_admin", "benchmarks", timeout=300)
    failed = [item for item in result["items"] if not item["passed"]]
    print(json.dumps({
        "count": count,
        "passed": result["passed"],
        "pass_rate": result["pass_rate"],
        "failed_tasks": [item["task"] for item in failed],
        "tasks": histories,
        "model": __import__("knowlens").llm.status(),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()