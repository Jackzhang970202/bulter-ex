# -*- coding: utf-8 -*-
"""Run several agents concurrently with per-task failure isolation."""
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import runtime, services

MAX_TASKS = 8
MAX_WORKERS = 4


def _run_one(task, user_id, timeout):
    agent_id = str(task.get("agent_id") or "")
    message = str(task.get("message") or "")
    agent = runtime.get_agent(agent_id)
    if not agent:
        raise ValueError("智能体不存在")
    if agent.get("status") != "published":
        raise ValueError("只能调用已发布的智能体")
    started = time.time()
    result = runtime.agent_answer(agent, message, user_id)
    return {"agent": agent.get("name") or agent_id, "agent_id": agent_id,
            "text": (result.get("text") or "")[:8000],
            "usage": result.get("usage") or {},
            "ms": services.elapsed_ms(started)}


def run_tasks(tasks, user_id, max_workers=MAX_WORKERS,
              budget_tokens=200000):
    items = list(tasks or [])
    if not items:
        raise ValueError("任务列表不能为空")
    if len(items) > MAX_TASKS:
        raise ValueError(f"单次最多 {MAX_TASKS} 个子任务")
    workers = max(1, min(int(max_workers or MAX_WORKERS), MAX_WORKERS))
    budget = max(1000, int(budget_tokens or 200000))
    started = time.time()
    used = 0
    results = []
    with ThreadPoolExecutor(max_workers=workers,
                            thread_name_prefix="agent-parallel") as pool:
        futures = {}
        for task in items:
            if used >= budget:
                results.append({"ok": False, "agent_id": task.get("agent_id"),
                                "error": "预算已用尽"})
                continue
            futures[pool.submit(_run_one, task, user_id, 300)] = task
        for future in as_completed(futures):
            task = futures[future]
            try:
                data = future.result()
                tokens = int((data.get("usage") or {}).get("in") or 0) + int(
                    (data.get("usage") or {}).get("out") or 0)
                used += tokens
                data.update({"ok": True, "tokens": tokens})
                results.append(data)
            except Exception as exc:
                results.append({"ok": False,
                                "agent_id": task.get("agent_id"),
                                "error": f"{type(exc).__name__}: {exc}"[:300]})
    succeeded = sum(1 for item in results if item.get("ok"))
    return {"items": results, "ok": succeeded == len(items),
            "succeeded": succeeded, "failed": len(items) - succeeded,
            "tokens": used, "budget_tokens": budget,
            "ms": services.elapsed_ms(started), "workers": workers}