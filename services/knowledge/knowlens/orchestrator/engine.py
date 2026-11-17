# -*- coding: utf-8 -*-
"""Worker engine: execute a ticket on a harness session and report the result."""
import json
import os
import threading
import time

from .. import db
from ..harness import events as hevents
from ..harness import loop as hloop
from ..harness import profiles as hprofiles
from ..harness import session as hsession
from ..harness import tools as htools
from ..platform import runtime, services
from . import connectors, tickets

MAX_STEPS = 24
_lock = threading.Lock()
_running = set()

WORKER_RULES = """## 交付规则
1. 你不是聊天助手，而是执行者：先拆解任务，再连续调用工具完成，最后交付结果。
2. 需要资料先检索；需要计算用工具；长内容保存为产物；文件操作限制在工作区。
3. 不要停在"建议"层面。能执行的步骤直接执行，遇到必须由人决定的事项才提问。
4. 完成后给出：做了什么、结果是什么、产物在哪里、还有哪些风险或后续建议。
5. 不要编造事实或数字；无法核实的部分明确标注。"""

MODE_RULES = {
    "ask": ("## 工作模式：Ask（只读）\n"
            "只检索、阅读和回答，不写文件、不修改外部系统。"),
    "craft": ("## 工作模式：Craft（执行）\n"
              "可以直接使用全部工具完成任务并交付产物。"),
    "plan": ("## 工作模式：Plan（先计划）\n"
             "先调用 plan_write 给出目标、范围、风险、分步计划和验收标准；"
             "再用 ask_user 请用户确认，options 固定为 [\"开始执行\", \"调整计划\"]。"
             "只有用户确认后才开始执行；用户要求调整时先修改计划再确认。"),
}


def _worker_agent(ticket):
    agent = {}
    if ticket.get("agent_id"):
        agent = db.one("SELECT * FROM pf_agents WHERE id=?",
                       (ticket["agent_id"],)) or {}
    skill_ids = list(ticket.get("skill_ids") or [])
    for value in services.as_list(agent.get("skill_ids")):
        if value not in skill_ids:
            skill_ids.append(value)
    if not skill_ids:
        # WorkBuddy-style auto match: pick the installed skills most relevant
        # to the task goal instead of asking the user to choose every time.
        try:
            rows = db.q("SELECT id,name,title,description FROM pf_skills "
                        "WHERE enabled=1 AND tenant_id=?",
                        (ticket.get("tenant_id") or "t_default",))
            scored = []
            for row in rows:
                score = services.score_text(
                    ticket.get("goal") or "", row.get("name"),
                    row.get("title"), row.get("description"))
                if score > 0:
                    scored.append((score, row["id"]))
            skill_ids = [sid for _, sid in
                         sorted(scored, key=lambda x: -x[0])[:3]]
        except Exception:
            skill_ids = []
    return {
        "id": agent.get("id") or "",
        "name": agent.get("name") or "数字员工",
        "system_prompt": (WORKER_RULES + "\n\n" +
                          MODE_RULES.get(ticket.get("mode") or "craft",
                                         MODE_RULES["craft"]) +
                          "\n\n" + (agent.get("system_prompt") or "")),
        "space_id": ticket.get("space_id") or agent.get("space_id") or "",
        "library_ids": agent.get("library_ids") or "[]",
        "kb_ids": services.jdump(ticket.get("kb_ids") or
                                 services.as_list(agent.get("kb_ids"))),
        "skill_ids": services.jdump(skill_ids),
        "memory_enabled": agent.get("memory_enabled") or 0,
        "model": ticket.get("model") or agent.get("model") or "",
        "temperature": agent.get("temperature") or 0.2,
    }


def _local_grant(ticket):
    """Return the granted local folder bound to this ticket, if any."""
    workspace = str(ticket.get("workspace") or "")
    if not workspace.startswith("local:"):
        return None
    grant_id = workspace.split(":", 1)[1]
    try:
        from ..localfiles import service as local_service
        grants = local_service.list_grants(ticket.get("user_id") or "")
    except Exception:
        return None
    for grant in grants:
        if grant.get("id") == grant_id:
            return grant
    return None


def _workspace_prompt(ticket):
    grant = _local_grant(ticket)
    if not grant:
        return ""
    return ("## 工作区：本机授权文件夹\n"
            "用户已把本机文件夹授权给本次任务，grant_id=%s，根目录=%s。\n"
            "1. 读取和修改文件必须调用 local_list / local_read / local_write / "
            "office_open / office_edit / office_commit，并带上这个 grant_id；"
            "path 一律使用授权目录内的相对路径，不要猜绝对路径。\n"
            "2. 必须基于真实文件内容回答或修改，先读后写；不要编造文件内容。\n"
            "3. 只能操作这个授权目录内的文件，不要访问目录之外的路径。"
            % (grant.get("id"), grant.get("root") or ""))


def _system(ticket):
    agent = _worker_agent(ticket)
    system, _, _, _, _ = runtime.build_system(
        agent, ticket.get("user_id") or "", ticket.get("goal") or "",
        file_ids=ticket.get("file_ids") or [])
    note = _workspace_prompt(ticket)
    if note:
        system += "\n\n" + note
    return system, agent


def _session(ticket):
    if ticket.get("session_id"):
        session = hsession.get(ticket["session_id"])
        if session:
            if session["status"] in ("cancelled", "cancelling", "failed",
                                     "interrupted"):
                hsession.set_status(session["id"], "idle")
            return session
    agent = _worker_agent(ticket)
    workspace = str(ticket.get("workspace") or "")
    if workspace.startswith("local:"):
        # Local grants live outside the server workspace root.
        workspace = ""
    return hsession.create(
        kind="worker", ref_id=ticket.get("agent_id") or "",
        user_id=ticket.get("user_id") or "",
        title=(ticket.get("title") or ticket.get("goal") or "")[:80],
        profile="worker", model=agent.get("model") or "",
        meta={"ticket_id": ticket["id"],
              "space_id": agent.get("space_id") or "",
              "library_ids": services.as_list(agent.get("library_ids")),
              "kb_ids": services.as_list(agent.get("kb_ids")),
              "skill_ids": services.as_list(agent.get("skill_ids")),
              "workspace": workspace})


def _run_guarded(ticket_id, message=None):
    from .. import tenantctx
    ticket = tickets.get(ticket_id) or {}
    token = tenantctx.set_current(ticket.get("tenant_id") or "t_default")
    try:
        run_ticket(ticket_id, message=message)
    finally:
        tenantctx.reset(token)
        with _lock:
            _running.discard(ticket_id)
    ticket = tickets.get(ticket_id)
    if ticket and ticket.get("pending_reply"):
        pending = ticket["pending_reply"]
        tickets.update(ticket_id, pending_reply="")
        start_async(ticket_id, message=pending)


_workers_started = False
_workers_lock = threading.Lock()


def start_workers(count=2):
    """Start the durable queue worker pool once per process."""
    global _workers_started
    with _workers_lock:
        if _workers_started:
            return
        _workers_started = True
    from ..jobs import queue
    queue.init()
    for index in range(max(1, min(int(count or 2), 8))):
        threading.Thread(target=_worker_loop, args=(index,), daemon=True,
                         name=f"knowlens-worker-{index}").start()


def _worker_loop(index):
    from ..jobs import queue
    worker_id = f"w{index}-{os.getpid()}"
    while True:
        job = queue.claim(worker_id)
        if not job:
            time.sleep(0.4)
            continue
        stop = threading.Event()

        def heartbeat():
            while not stop.wait(30):
                try:
                    queue.heartbeat(job["id"], worker_id)
                except Exception:
                    return

        hb = threading.Thread(target=heartbeat, daemon=True)
        hb.start()
        error = ""
        try:
            _run_guarded(job["task_id"],
                         (job.get("payload") or {}).get("message") or None)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            try:
                _fail(job["task_id"], error)
            except Exception:
                pass
        finally:
            stop.set()
            try:
                if error:
                    queue.fail(job["id"], error, retryable=False)
                else:
                    queue.complete(job["id"], "done")
            except Exception:
                pass


def start_async(ticket_id, message=None):
    with _lock:
        if ticket_id in _running:
            return False
        _running.add(ticket_id)
    try:
        from ..jobs import queue
        queue.enqueue(ticket_id, message=message or "")
        start_workers()
        return True
    except Exception:
        # Never lose a task because the local queue is unavailable.
        threading.Thread(target=_run_guarded, args=(ticket_id, message),
                         daemon=True).start()
        return True


def run_ticket(ticket_id, message=None):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return None
    if ticket["status"] == "working":
        return ticket
    first = not ticket.get("started_at")
    tickets.update(ticket_id, status="working", progress="准备工作区",
                   started_at=ticket.get("started_at") or services.now(),
                   attempts=int(ticket.get("attempts") or 0) + 1,
                   error="")
    tickets.event(ticket_id, "ticket/working", {"message": message or ""})
    session = _session(ticket)
    tickets.update(ticket_id, session_id=session["id"])
    system, agent = _system(ticket)
    tool_names = None
    if (ticket.get("mode") or "craft") == "ask":
        tool_names = [name for name in hprofiles.tools_for("worker")
                      if htools.risk_of(name) in ("read", "external")]
    started = time.time()
    try:
        for event in hloop.run(
                session["id"], message or ticket.get("goal") or "",
                approval_mode=ticket.get("approval_mode") or "auto",
                max_steps=MAX_STEPS,
                temperature=float(agent.get("temperature") or 0.2),
                system=system, tool_names=tool_names,
                context={"ticket_id": ticket_id}):
            typ = event.get("type")
            payload = event.get("payload") or {}
            if typ == hevents.STEP_START:
                tickets.update(ticket_id, progress="模型推理 第 %s 步" %
                               (payload.get("step") or "?"))
            elif typ == hevents.TOOL_CALL:
                tickets.update(ticket_id, progress="调用工具 %s" %
                               (payload.get("name") or ""))
            elif typ == hevents.APPROVAL_REQUIRED:
                tickets.set_status(ticket_id, "waiting",
                                   progress="等待审批：%s" % payload.get("tool"))
                tickets.event(ticket_id, "ticket/approval",
                              {"approval_id": payload.get("approval_id"),
                               "tool": payload.get("tool"),
                               "args": payload.get("args")})
            elif typ == hevents.APPROVAL_DECIDED:
                tickets.update(ticket_id, status="working",
                               progress="审批已处理")
            elif typ == hevents.QUESTION_REQUIRED:
                tickets.set_status(ticket_id, "waiting",
                                   progress="等待回答")
                tickets.event(ticket_id, "ticket/question",
                              {"question_id": payload.get("question_id"),
                               "question": payload.get("question"),
                               "options": payload.get("options") or []})
            elif typ == hevents.QUESTION_ANSWERED:
                tickets.update(ticket_id, status="working",
                               progress="已收到回答")
            elif typ == hevents.ARTIFACT:
                tickets.event(ticket_id, "ticket/artifact", payload)
            elif typ == hevents.RESULT:
                usage = payload.get("usage") or {}
                tickets.set_status(
                    ticket_id, "review", output=payload.get("output") or "",
                    progress="等待验收",
                    tokens_in=usage.get("in") or 0,
                    tokens_out=usage.get("out") or 0,
                    ms=payload.get("ms") or services.elapsed_ms(started),
                    finished_at=services.now())
                tickets.event(ticket_id, "ticket/result",
                              {"output": (payload.get("output") or "")[:4000],
                               "usage": usage,
                               "ms": payload.get("ms") or 0,
                               "session_id": session["id"]})
                _deliver(ticket_id)
                return tickets.get(ticket_id)
            elif typ == hevents.CANCELLED:
                tickets.set_status(ticket_id, "cancelled",
                                   progress="已停止",
                                   finished_at=services.now())
                return tickets.get(ticket_id)
            elif typ == hevents.ERROR:
                _fail(ticket_id, payload.get("message") or "运行失败")
                return tickets.get(ticket_id)
        _fail(ticket_id, "运行结束但没有返回结果")
    except Exception as exc:
        _fail(ticket_id, f"{type(exc).__name__}: {exc}")
    return tickets.get(ticket_id)


def _fail(ticket_id, message):
    tickets.set_status(ticket_id, "failed", error=message[:4000],
                       progress="失败", finished_at=services.now())
    tickets.event(ticket_id, "ticket/failed", {"error": message[:2000]})
    _deliver(ticket_id)


def _deliver(ticket_id):
    ticket = tickets.get(ticket_id)
    if ticket and ticket.get("connector_id"):
        connectors.enqueue(ticket, ticket["connector_id"])


def accept(ticket_id):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return None
    tickets.set_status(ticket_id, "done", progress="已验收",
                       finished_at=services.now())
    return tickets.get(ticket_id)


def retry(ticket_id):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return None
    if ticket["status"] == "working":
        return ticket
    tickets.update(ticket_id, status="queued", error="",
                   progress="等待重试")
    tickets.event(ticket_id, "ticket/retry",
                  {"error": ticket.get("error") or ""})
    message = "上一次执行未完成或失败：%s\n请重试并修正。" % (
        ticket.get("error") or "达到步数上限")
    start_async(ticket_id, message=message)
    return tickets.get(ticket_id)


def reply(ticket_id, message):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return ticket
    if ticket["status"] in ("working", "queued", "waiting"):
        tickets.update(ticket_id, pending_reply=message)
        tickets.event(ticket_id, "ticket/reply_queued", {"message": message})
        return tickets.get(ticket_id)
    tickets.update(ticket_id, status="queued", progress="等待继续",
                   pending_reply="")
    tickets.event(ticket_id, "ticket/reply", {"message": message})
    start_async(ticket_id, message=message)
    return tickets.get(ticket_id)


def stop(ticket_id):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return None
    if ticket.get("session_id"):
        hsession.cancel(ticket["session_id"])
    tickets.set_status(ticket_id, "cancelled", progress="已停止",
                       finished_at=services.now())
    return tickets.get(ticket_id)


_SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv",
              "venv", "env", "dist", "build", ".next", ".nuxt", ".idea",
              ".vscode", "target", ".pytest_cache", ".mypy_cache"}


_local_list_cache = {}
_local_list_lock = threading.Lock()
_LOCAL_LIST_TTL = 5.0


def _local_workspace_files(grant, limit=300):
    """Root files plus one level of subfolders, skipping dependency dirs."""
    from ..localfiles import service as local_service

    key = grant.get("id") or ""
    now = time.time()
    with _local_list_lock:
        cached = _local_list_cache.get(key)
        if cached and cached[0] > now:
            return cached[1][:limit]

    def scan(path):
        try:
            return local_service.list_dir(grant["id"], grant["user_id"],
                                          path, depth=1).get("items") or []
        except Exception:
            return []

    root_items = scan("")
    files = [item for item in root_items if not item.get("is_dir")]
    dirs = [item for item in root_items if item.get("is_dir")]
    for folder in sorted(dirs, key=lambda x: x.get("name", "").lower()):
        if len(files) >= limit:
            break
        if str(folder.get("name") or "").lower() in _SKIP_DIRS:
            continue
        for item in scan(folder.get("path") or ""):
            if item.get("is_dir"):
                continue
            files.append(item)
            if len(files) >= limit:
                break
    items = [{"path": item.get("path") or item.get("name") or "",
              "bytes": item.get("bytes") or 0} for item in files]
    with _local_list_lock:
        _local_list_cache[key] = (now + _LOCAL_LIST_TTL, items)
    return items[:limit]


def _read_text(path, limit=262144):
    try:
        if not path or not os.path.isfile(path) or os.path.getsize(path) > limit:
            return None
        with open(path, "rb") as fh:
            text = fh.read().decode("utf-8")
        return None if "\x00" in text else text
    except (OSError, UnicodeDecodeError):
        return None


def _local_changes(ticket, grant, limit=20):
    """Line diffs for local files written during this ticket."""
    import difflib

    if not ticket.get("started_at"):
        return []
    try:
        rows = db.q(
            "SELECT * FROM local_file_versions WHERE grant_id=? AND user_id=? "
            "AND created_at>=? ORDER BY created_at LIMIT ?",
            (grant.get("id"), ticket.get("user_id") or "",
             ticket.get("started_at"), limit))
    except Exception:
        return []
    root = os.path.realpath(grant.get("root") or "")
    out = []
    for row in rows:
        rel = row.get("path") or ""
        full = os.path.realpath(os.path.join(root, rel))
        if not full.startswith(root + os.sep):
            continue
        before = _read_text(row.get("backup_path") or "")
        after = _read_text(full)
        if before is None and after is None:
            continue
        lines = list(difflib.unified_diff(
            (before or "").splitlines(), (after or "").splitlines(),
            fromfile=rel, tofile=rel, lineterm="", n=2))
        diff = []
        for line in lines[:2000]:
            if line.startswith(("+++", "---", "@@")):
                kind = "meta"
            elif line.startswith("+"):
                kind = "add"
            elif line.startswith("-"):
                kind = "del"
            else:
                kind = "ctx"
            diff.append({"type": kind, "text": line})
        out.append({"id": row.get("id"), "path": rel,
                    "action": row.get("action") or "write",
                    "created_at": row.get("created_at") or "",
                    "diff": diff})
    return out


def detail(ticket_id):
    ticket = tickets.get(ticket_id)
    if not ticket:
        return None
    harness_events, artifacts, workspace, changes = [], [], [], []
    if ticket.get("session_id"):
        if hsession.get(ticket["session_id"]):
            harness_events = hevents.list_events(ticket["session_id"],
                                                 limit=1000)
            artifacts = hevents.list_artifacts(ticket["session_id"])
            changes = hevents.change_list(ticket["session_id"])
            root = htools.workspace(ticket["session_id"])
            for path in htools._list_files(root, "**/*", limit=300):
                full = os.path.join(root, path)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    size = 0
                workspace.append({"path": path, "bytes": size})
    workspace_info = {"kind": "server"}
    grant = _local_grant(ticket)
    if grant:
        workspace = _local_workspace_files(grant)
        workspace_info = {"kind": "local", "grant_id": grant["id"],
                          "label": grant.get("label") or "",
                          "root": grant.get("root") or ""}
        changes = _local_changes(ticket, grant) + changes
    return {"ticket": ticket,
            "events": tickets.events(ticket_id),
            "harness_events": harness_events,
            "artifacts": artifacts,
            "workspace": workspace,
            "workspace_info": workspace_info,
            "changes": changes}


def recover():
    """Converge tickets left running by a restart."""
    rows = db.q("SELECT id FROM orch_tickets WHERE status IN "
                "('working','waiting','queued')")
    for row in rows:
        tickets.set_status(row["id"], "failed",
                           error="服务重启，任务已中断，可点击重试",
                           progress="已中断")
    return len(rows)