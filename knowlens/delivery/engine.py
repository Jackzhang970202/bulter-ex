# -*- coding: utf-8 -*-
"""Delivery run engine: sequential SOP with gates, retries and rework."""
import json
import threading
import time

from .. import db
from ..coding import service as coding
from ..platform import runtime, services
from . import artifacts, graph

LOCK = threading.Lock()
THREADS = {}
TERMINAL = ("succeeded", "failed", "cancelled")


class DeliveryError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _now():
    return services.now()


def _run(run_id):
    row = db.one("SELECT * FROM pf_runs WHERE id=? AND kind='delivery'",
                 (run_id,))
    if not row:
        raise DeliveryError("交付运行不存在", 404)
    row["flow_snapshot"] = services.jload(row.get("flow_snapshot"), {})
    row["workspace"] = services.jload(row.get("workspace"), {})
    row["input"] = services.jload(row.get("input"), {})
    return row


def _nodes(run):
    nodes = run["flow_snapshot"].get("nodes") or []
    return nodes


def _step(run_id, node_id, attempt=1):
    row = db.one("SELECT * FROM pf_run_steps WHERE run_id=? AND node_id=? "
                 "AND attempt=? ORDER BY seq DESC LIMIT 1",
                 (run_id, node_id, attempt))
    if row:
        return row
    seq = (db.one("SELECT COALESCE(MAX(seq),0) s FROM pf_run_steps WHERE "
                  "run_id=?", (run_id,)) or {}).get("s", 0) + 1
    step_id = services.uid("st_")
    db.x("INSERT INTO pf_run_steps(id,run_id,seq,type,name,status,attempt,"
         "node_id,started_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
         (step_id, run_id, seq, "", "", "pending", attempt, node_id, "",
          _now()))
    return db.one("SELECT * FROM pf_run_steps WHERE id=?", (step_id,))


def _update_step(step_id, **fields):
    keys = list(fields)
    db.x("UPDATE pf_run_steps SET " + ",".join("%s=?" % key for key in keys)
         + " WHERE id=?", tuple(fields[key] for key in keys) + (step_id,))


def _update_run(run_id, **fields):
    keys = list(fields)
    db.x("UPDATE pf_runs SET " + ",".join("%s=?" % key for key in keys)
         + " WHERE id=?", tuple(fields[key] for key in keys) + (run_id,))


def _set_ticket(run, state):
    if not run.get("ticket_id"):
        return
    db.x("UPDATE orch_tickets SET delivery_state=?,updated_at=? WHERE id=?",
         (state, _now(), run["ticket_id"]))


def start(flow_id, input_text, user_id="", ticket_id="", workspace=None,
          title="", background=True, runner=None):
    workflow = db.one("SELECT * FROM pf_workflows WHERE id=?", (flow_id,))
    if not workflow:
        raise DeliveryError("流程不存在", 404)
    nodes = services.jload(workflow.get("nodes"), [])
    graph.validate(nodes)
    run_id = services.uid("run_")
    snapshot = {"workflow_id": flow_id, "name": workflow.get("name") or "",
                "nodes": nodes}
    db.x("INSERT INTO pf_runs(id,kind,ref_id,title,status,input,user_id,"
         "created_at,ticket_id,workspace,current_node,flow_snapshot) "
         "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
         (run_id, "delivery", flow_id, title or workflow.get("name") or "",
          "queued", services.jdump({"text": str(input_text or "")}),
          user_id, _now(), ticket_id, services.jdump(workspace or {}),
          "start", services.jdump(snapshot)))
    if ticket_id:
        db.x("UPDATE orch_tickets SET flow_id=?,delivery_run_id=?,"
             "delivery_state='running',updated_at=? WHERE id=?",
             (flow_id, run_id, _now(), ticket_id))
    if background:
        thread = threading.Thread(target=advance, args=(run_id, runner),
                                  daemon=True, name="delivery-" + run_id[:8])
        THREADS[run_id] = thread
        thread.start()
    return _run(run_id)


def advance(run_id, runner=None, max_loops=80):
    with LOCK:
        run = _run(run_id)
        if run["status"] in TERMINAL or run["status"] == "waiting_human":
            return run
        nodes = _nodes(run)
        mapping = graph.by_id(nodes)
        _update_run(run_id, status="running")
        current = run.get("current_node") or "start"
        loops = 0
        while loops < max_loops:
            loops += 1
            node = mapping.get(current)
            if not node:
                return _fail(run_id, "节点不存在: " + str(current))
            ntype = node.get("type") or "agent"
            if ntype == "end":
                return _succeed(run_id)
            if ntype == "start":
                current = node.get("next") or "end"
                _update_run(run_id, current_node=current)
                continue
            if ntype == "approval" or (node.get("gate") or {}).get(
                    "kind") == "manual":
                return _wait(run_id, node, "等待人工确认")
            attempt = (db.one("SELECT COUNT(*) c FROM pf_run_steps WHERE "
                              "run_id=? AND node_id=?", (run_id,
                                                         node["id"])) or
                       {}).get("c", 0) + 1
            step = _step(run_id, node["id"], attempt)
            _update_step(step["id"], status="running", started_at=_now(),
                         name=node.get("label") or node["id"])
            try:
                if ntype == "agent":
                    _agent(run_id, run, node, step, runner)
                elif ntype == "script":
                    _script(run_id, run, node, step)
                elif ntype == "deliver":
                    _deliver(run_id, run, node, step)
                else:
                    raise DeliveryError("未知节点类型: " + ntype)
            except Exception as exc:
                message = str(exc)[:500]
                _update_step(step["id"], status="failed", output=message,
                             finished_at=_now(), feedback=message)
                action = _failure_action(run_id, run, node)
                if action == "retry":
                    continue
                if action == "rework":
                    current = node.get("reject_to") or current
                    _update_run(run_id, current_node=current,
                                pause_reason=message)
                    continue
                if action == "human":
                    return _wait(run_id, node, message)
                return _fail(run_id, message)
            _update_step(step["id"], status="succeeded", finished_at=_now())
            current = node.get("next") or "end"
            _update_run(run_id, current_node=current)
        return _fail(run_id, "超过最大推进次数")


def _agent(run_id, run, node, step, runner):
    prompt = "\n\n".join([
        node.get("prompt") or node.get("label") or "完成该阶段任务",
        "任务输入：\n" + (run["input"].get("text") or ""),
        _artifact_context(run_id),
        ("补充反馈：\n" + step.get("feedback")) if step.get("feedback") else "",
    ]).strip()
    agent_id = node.get("agent_id") or ""
    if runner is not None:
        result = runner(agent_id, prompt, run, node)
        if isinstance(result, str):
            result = {"text": result}
    else:
        agent = runtime.get_agent(agent_id)
        if not agent:
            raise DeliveryError("角色不存在: " + agent_id)
        result = runtime.agent_answer(agent, prompt, run.get("user_id") or "")
    text = result.get("text") or ""
    usage = result.get("usage") or {}
    artifact = artifacts.save_text(run_id, node["id"], node["id"] + ".md",
                                   text, step["id"])
    _update_step(step["id"], output=text[:4000],
                 tokens_in=int(usage.get("in") or 0),
                 tokens_out=int(usage.get("out") or 0),
                 artifact_ids=services.jdump([artifact["id"]]),
                 gate_result="pass")


def _artifact_context(run_id):
    items = artifacts.list_artifacts(run_id)
    if not items:
        return ""
    lines = ["上游产物（只读）："]
    for item in items[-8:]:
        lines.append("- %s  sha256=%s  path=%s"
                     % (item["name"], (item.get("sha256") or "")[:12],
                        item.get("path") or ""))
    return "\n".join(lines)


def _script(run_id, run, node, step):
    workspace = run.get("workspace") or {}
    grant_id = workspace.get("grant_id") or ""
    if not grant_id:
        raise DeliveryError("脚本节点需要 grant 工作区")
    result = coding.run_tests(grant_id, run.get("user_id") or "",
                              node.get("command") or "pytest -q",
                              node.get("cwd") or "",
                              int(node.get("timeout") or 300))
    passed = result.get("exit_code") == 0
    summary = result.get("summary") or {}
    _update_step(step["id"], output=json.dumps(summary, ensure_ascii=False),
                 gate_result="pass" if passed else "fail",
                 feedback="" if passed else (result.get("stdout_tail") or "")
                 [-800:], tokens_in=0, tokens_out=0)
    if not passed:
        raise DeliveryError("校验失败：失败 %s 个" % summary.get("failed", 0))


def _deliver(run_id, run, node, step):
    package = artifacts.package(run_id, {
        "run_id": run_id, "title": run.get("title") or "",
        "user_id": run.get("user_id") or "",
        "workflow": run["flow_snapshot"].get("name") or "",
        "created_at": _now(),
    })
    _update_step(step["id"], output=package.get("path") or "",
                 gate_result="pass",
                 artifact_ids=services.jdump([package["id"]]))
    _set_ticket(run, "delivered")


def _failure_action(run_id, run, node):
    attempts = db.one("SELECT COUNT(*) c FROM pf_run_steps WHERE run_id=? AND "
                      "node_id=?", (run_id, node["id"]))["c"]
    max_attempts = max(1, int(node.get("max_attempts") or 2))
    if attempts < max_attempts:
        return "retry"
    strategy = node.get("on_failure") or "human"
    if strategy == "retry":
        return "retry"
    if strategy == "rework":
        reworks = (db.one("SELECT COALESCE(SUM(rework_count),0) c FROM "
                          "pf_run_steps WHERE run_id=?", (run_id,)) or {}).get(
            "c", 0)
        if reworks < int(node.get("max_reworks") or 2):
            db.x("UPDATE pf_run_steps SET rework_count=rework_count+1 "
                 "WHERE run_id=? AND node_id=?",
                 (run_id, node.get("reject_to") or node["id"]))
            return "rework"
        return "human"
    if strategy == "fail":
        return "fail"
    return "human"


def _wait(run_id, node, reason):
    step = _step(run_id, node["id"], int(node.get("_attempt") or 1))
    _update_step(step["id"], status="waiting",
                 name=node.get("label") or node["id"],
                 gate_result=step.get("gate_result") or "waiting")
    _update_run(run_id, status="waiting_human", current_node=node["id"],
                pause_reason=reason[:500])
    run = _run(run_id)
    _set_ticket(run, "waiting")
    return run


def _succeed(run_id):
    _update_run(run_id, status="succeeded", finished_at=_now(),
                pause_reason="")
    run = _run(run_id)
    _set_ticket(run, "succeeded")
    return run


def _fail(run_id, message):
    _update_run(run_id, status="failed", error=message[:2000],
                finished_at=_now())
    run = _run(run_id)
    _set_ticket(run, "failed")
    return run


def decide(run_id, action, node_id="", message="", runner=None):
    run = _run(run_id)
    if run["status"] != "waiting_human":
        raise DeliveryError("当前运行不在等待人工决策", 409)
    current = run.get("current_node") or ""
    if action == "approve":
        step = db.one("SELECT * FROM pf_run_steps WHERE run_id=? AND "
                      "node_id=? AND status='waiting' ORDER BY seq DESC "
                      "LIMIT 1", (run_id, current))
        if step:
            _update_step(step["id"], status="succeeded", gate_result="pass",
                         finished_at=_now())
        node = graph.by_id(_nodes(run)).get(current, {})
        _update_run(run_id, status="running", pause_reason="",
                    current_node=node.get("next") or "end")
    elif action == "revise":
        step = db.one("SELECT * FROM pf_run_steps WHERE run_id=? AND "
                      "node_id=? AND status='waiting' ORDER BY seq DESC "
                      "LIMIT 1", (run_id, current))
        if step:
            _update_step(step["id"], status="pending", feedback=str(message or
                                                                   "")[:1000])
        _update_run(run_id, status="running", pause_reason="")
    elif action == "reject_to":
        target = node_id or ""
        if target not in graph.upstream(_nodes(run), current) and target != current:
            raise DeliveryError("只能退回到上游节点: " + target)
        for name in graph.descendants(_nodes(run), target) | {target}:
            db.x("UPDATE pf_run_steps SET status='reset' WHERE run_id=? AND "
                 "node_id=? AND status IN ('pending','waiting','running')",
                 (run_id, name))
        _update_run(run_id, status="running", pause_reason="",
                    current_node=target)
    else:
        raise DeliveryError("未知决策: " + action)
    if runner is not None:
        return advance(run_id, runner)
    thread = threading.Thread(target=advance, args=(run_id, None), daemon=True,
                              name="delivery-resume-" + run_id[:8])
    thread.start()
    return _run(run_id)


def retry(run_id, runner=None):
    run = _run(run_id)
    current = run.get("current_node") or ""
    db.x("UPDATE pf_run_steps SET status='reset' WHERE run_id=? AND node_id=? "
         "AND status='failed'", (run_id, current))
    _update_run(run_id, status="running", error="", pause_reason="")
    if runner is not None:
        return advance(run_id, runner)
    threading.Thread(target=advance, args=(run_id, None), daemon=True).start()
    return _run(run_id)


def cancel(run_id):
    _update_run(run_id, status="cancelled", finished_at=_now())
    run = _run(run_id)
    _set_ticket(run, "cancelled")
    return run


def recover():
    rows = db.q("SELECT id,current_node FROM pf_runs WHERE kind='delivery' "
                "AND status IN ('running','queued')")
    for row in rows:
        db.x("UPDATE pf_runs SET status='failed',error=?,finished_at=? WHERE "
             "id=?", ("服务重启，节点 %s 可重试" % (row.get("current_node")
                                                   or ""), _now(), row["id"]))