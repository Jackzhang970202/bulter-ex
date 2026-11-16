# -*- coding: utf-8 -*-
"""Run a directory of coding tasks and report the pass rate.

Each task is a sub-directory with a ``task.md`` and one or more tests. With
``solve=True`` a ``solution.patch`` is applied through the patch engine first.
All tasks run in one pytest process (importlib import mode, JUnit XML) so a
30-task suite finishes in seconds rather than minutes.
"""
import os
import xml.etree.ElementTree as ET

from ..localfiles import service as localfiles
from . import service as coding

MAX_TASKS = 50
JUNIT = ".benchmark.xml"


def _apply_solutions(grant_id, user_id, root, names):
    from . import patch as patch_engine
    state = {}
    for name in names:
        task_dir = os.path.join(root, name)
        state[name] = {"solved": False, "solve_error": "",
                       "has_prompt": os.path.isfile(
                           os.path.join(task_dir, "task.md"))}
        patch_path = os.path.join(task_dir, "solution.patch")
        if os.path.isfile(patch_path):
            try:
                with open(patch_path, "r", encoding="utf-8") as fh:
                    patch_engine.apply_diff(grant_id, user_id, fh.read())
                state[name]["solved"] = True
            except Exception as exc:
                state[name]["solve_error"] = str(exc)[:300]
    return state


def _parse_junit(path, root, names):
    stats = {name: {"passed": 0, "failed": 0, "errors": 0, "skipped": 0,
                    "failures": []} for name in names}
    if not os.path.isfile(path):
        return stats
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return stats
    for case in tree.iter("testcase"):
        haystack = ((case.get("file") or "") + " " +
                    (case.get("classname") or "")).replace("\\", "/")
        parts = [part.strip() for part in
                 haystack.replace(".", "/").split("/") if part.strip()]
        task = next((part for part in parts if part in stats), "")
        if not task:
            continue
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        if failure is not None or error is not None:
            stats[task]["failed"] += 1
            node = failure if failure is not None else error
            stats[task]["failures"].append(
                (case.get("name") or "")[:120] + ": " +
                (node.get("message") or "")[:180])
        elif skipped is not None:
            stats[task]["skipped"] += 1
        else:
            stats[task]["passed"] += 1
    return stats


def run_suite(grant_id, user_id, path="benchmarks", timeout=300, solve=False):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "read")
    root = coding._cwd(grant, user_id, path)
    names = sorted(
        entry for entry in os.listdir(root)
        if os.path.isdir(os.path.join(root, entry))
        and not entry.startswith((".", "__"))
        and os.path.isfile(os.path.join(root, entry, "task.md")))
    if not names:
        raise coding.CodingError("BENCH_EMPTY", "基准目录中没有任务")
    names = names[:MAX_TASKS]
    state = _apply_solutions(grant_id, user_id, root, names) if solve else {
        name: {"solved": False, "solve_error": "",
               "has_prompt": os.path.isfile(
                   os.path.join(root, name, "task.md"))} for name in names}
    junit = os.path.abspath(os.path.join(root, JUNIT))
    try:
        if os.path.exists(junit):
            os.remove(junit)
    except OSError:
        pass
    command = ("pytest -q --rootdir=. --import-mode=importlib --junitxml=" +
               JUNIT + " " + " ".join(names))
    result = coding.run(grant_id, user_id, command,
                        os.path.relpath(root, grant["root"]), timeout)
    stats = _parse_junit(junit, root, names)
    try:
        os.remove(junit)
    except OSError:
        pass
    items = []
    for name in names:
        item = stats[name]
        has_tests = (item["passed"] + item["failed"] + item["errors"] +
                     item["skipped"]) > 0
        passed = has_tests and item["failed"] == 0 and item["errors"] == 0
        items.append({
            "task": name, "passed": passed,
            "has_prompt": state[name]["has_prompt"],
            "solved": state[name]["solved"],
            "solve_error": state[name]["solve_error"],
            "exit_code": result.get("exit_code"),
            "summary": {"passed": item["passed"], "failed": item["failed"],
                        "errors": item["errors"],
                        "skipped": item["skipped"]},
            "failures": item["failures"][:5]})
    total = len(items)
    passed = sum(1 for item in items if item["passed"])
    return {"root": os.path.relpath(root, grant["root"]),
            "total": total, "passed": passed,
            "failed": total - passed,
            "pass_rate": round(passed / total, 4) if total else 0,
            "ms": result.get("ms"),
            "stdout_tail": (result.get("stdout") or "")[-1500:],
            "stderr_tail": (result.get("stderr") or "")[-800:],
            "items": items}