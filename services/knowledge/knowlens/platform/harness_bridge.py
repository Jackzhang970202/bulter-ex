# -*- coding: utf-8 -*-
"""Run platform agents on the harness loop.

The public contract stays the same (run rows, pf_sessions, SSE event names),
but every model/tool turn is executed by `knowlens.harness.loop`. Teams and
workflows call `agent_answer`, so their agent turns are harness-driven too.
"""
import json
import time

from .. import db
from ..harness import events as hevents
from ..harness import loop as hloop
from ..harness import session as hsession
from ..harness import tools as htools
from . import services


def _harness_session(agent, prompt, user_id, pf_session_id, depth=0):
    if pf_session_id:
        existing = db.one(
            "SELECT id,status FROM harness_sessions WHERE kind='agent' "
            "AND ref_id=? AND user_id=? "
            "AND json_extract(meta,'$.pf_session_id')=? "
            "ORDER BY created_at DESC LIMIT 1",
            (agent.get("id") or "", user_id or "", pf_session_id))
        if existing and existing["status"] not in (
                "cancelled", "failed", "interrupted"):
            hsession.set_status(existing["id"], "idle")
            return hsession.get(existing["id"])
    return hsession.create(
        kind="agent", ref_id=agent.get("id") or "", user_id=user_id or "",
        title=(prompt or "")[:60], profile="kb",
        model=agent.get("model") or "",
        meta={"space_id": agent.get("space_id") or "",
              "library_ids": services.as_list(agent.get("library_ids")),
              "kb_ids": services.as_list(agent.get("kb_ids")),
              "pf_session_id": pf_session_id or "",
              "delegation_depth": int(depth or 0)})


def _tool_names(agent, user_id):
    from . import runtime
    return [name for name in services.as_list(agent.get("tool_ids"))
            if name in htools.names() and runtime.tool_allowed(name, user_id)]


def _max_steps(agent, cap=12):
    return max(1, min(int(agent.get("max_steps") or 6), cap))


def stream_agent(agent, prompt, user_id="", session_id="", by_expert="",
                 input_meta=None, file_ids=None, extra_skills=None,
                 extra_tools=None, kb_ids=None):
    """Yield the legacy platform SSE events, backed by a harness session."""
    from . import runtime
    agent = runtime._with_extras(agent, extra_skills, extra_tools, kb_ids)
    started = time.time()
    run_id = runtime._record_run("agent", agent["id"], prompt[:120], user_id,
                                 agent.get("space_id") or "",
                                 input_meta or {"prompt": prompt})
    session_id = runtime._ensure_session(session_id, "agent", agent["id"],
                                         user_id, prompt[:60])
    runtime._save_message(session_id, "user", prompt)
    total = {"in": 0, "out": 0}
    yield {"type": "run_start", "run_id": run_id, "session_id": session_id,
           "agent": {"id": agent["id"], "name": agent["name"]},
           "by_expert": by_expert, "executor": "harness"}
    hs = _harness_session(agent, prompt, user_id, session_id)
    try:
        system, snippets, used_skills, mems, attach_names = (
            runtime.build_system(agent, user_id, prompt, file_ids=file_ids))
        db.x("UPDATE pf_runs SET prompt=? WHERE id=?",
             (system[:60000], run_id))
        history = runtime._history(session_id)[:-1]
        names = _tool_names(agent, user_id)
        max_steps = _max_steps(agent)
        seq = 0
        if attach_names:
            seq = 1
            runtime._step(run_id, 1, "attachment", "附件",
                          {"count": len(attach_names)}, ", ".join(attach_names))
            yield {"type": "attachment", "run_id": run_id, "seq": 1,
                   "names": attach_names}
        step_seq, step_text = 0, ""
        pending_tools = []
        output = ""
        for event in hloop.run(
                hs["id"], prompt, approval_mode="auto", max_steps=max_steps,
                temperature=runtime._temperature(agent.get("temperature")),
                system=system, tool_names=names, history=history,
                context={"delegation_depth": 0}):
            if runtime._cancelled(run_id):
                hsession.cancel(hs["id"])
            typ = event.get("type")
            payload = event.get("payload") or {}
            if typ == hevents.STEP_START:
                seq += 1
                step_seq, step_text = seq, ""
                yield {"type": "step", "run_id": run_id, "seq": seq,
                       "name": f"模型推理 {step_seq}/{max_steps}",
                       "status": "running"}
            elif typ == hevents.DELTA:
                chunk = payload.get("text") or ""
                step_text += chunk
                yield {"type": "delta", "run_id": run_id, "text": chunk}
            elif typ == hevents.TOOL_CALL:
                seq += 1
                pending_tools.append(seq)
                yield {"type": "tool_call", "run_id": run_id, "seq": seq,
                       "name": payload.get("name"),
                       "arguments": payload.get("arguments") or {}}
            elif typ == hevents.TOOL_RESULT:
                tool_seq = pending_tools.pop(0) if pending_tools else seq
                out_text = runtime._safe_outputs(payload.get("result"))
                runtime._step(run_id, tool_seq, "tool", payload.get("name"),
                              None, out_text, ms=payload.get("ms") or 0)
                yield {"type": "tool_result", "run_id": run_id,
                       "seq": tool_seq, "name": payload.get("name"),
                       "output": out_text[:4000]}
            elif typ == hevents.STEP_END:
                runtime._step(run_id, step_seq, "llm",
                              f"模型推理 {step_seq}",
                              {"messages": len(history) + 1}, step_text)
            elif typ == hevents.RESULT:
                output = payload.get("output") or ""
                total = payload.get("usage") or total
                runtime._save_message(session_id, "assistant", output,
                                      {"run_id": run_id,
                                       "agent_id": agent["id"],
                                       "harness_session": hs["id"]})
                runtime._finish_run(run_id, "done", output, "", total, started)
                if agent.get("space_id") and output:
                    runtime._artifact(run_id, agent["name"] + "-answer",
                                      output)
                yield {"type": "result", "run_id": run_id,
                       "session_id": session_id, "output": output,
                       "usage": total,
                       "context": {"snippets": snippets, "skills": used_skills,
                                   "memories": mems},
                       "harness_session_id": hs["id"]}
            elif typ == hevents.DONE:
                yield {"type": "done", "run_id": run_id}
                return
            elif typ == hevents.CANCELLED:
                runtime._finish_run(run_id, "cancelled", output, "用户取消",
                                    total, started)
                yield {"type": "error", "run_id": run_id,
                       "code": "cancelled", "message": "运行已取消"}
                return
            elif typ == hevents.ERROR:
                message = payload.get("message") or "运行失败"
                runtime._finish_run(run_id, "failed", output, message,
                                    total, started)
                yield {"type": "error", "run_id": run_id,
                       "code": "internal", "message": message}
                return
        runtime._finish_run(run_id, "done", output, "", total, started)
        yield {"type": "done", "run_id": run_id}
    except GeneratorExit:
        hsession.cancel(hs["id"])
        raise
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        runtime._finish_run(run_id, "failed", "", message, total, started)
        try:
            services.notify(user_id, "run_failed", "智能体运行失败",
                            f"{agent['name']}：{message}", "#agents")
        except Exception:
            pass
        yield {"type": "error", "run_id": run_id, "code": "internal",
               "message": message}


def answer(agent, prompt, user_id="", depth=0, file_ids=None,
           extra_skills=None, extra_tools=None, kb_ids=None):
    """Non-streaming agent turn used by teams, workflows and evaluations."""
    from . import runtime
    agent = runtime._with_extras(agent, extra_skills, extra_tools, kb_ids)
    system, _, _, _, _ = runtime.build_system(agent, user_id, prompt,
                                              file_ids=file_ids)
    names = _tool_names(agent, user_id)
    hs = _harness_session(agent, prompt, user_id, "", depth=depth)
    text, usage = "", {"in": 0, "out": 0}
    for event in hloop.run(
            hs["id"], prompt, approval_mode="auto", max_steps=_max_steps(agent, 8),
            temperature=runtime._temperature(agent.get("temperature")),
            system=system, tool_names=names, history=[],
            context={"delegation_depth": int(depth or 0)}):
        typ = event.get("type")
        payload = event.get("payload") or {}
        if typ == hevents.RESULT:
            text = payload.get("output") or ""
            usage = payload.get("usage") or usage
        elif typ == hevents.ERROR:
            raise RuntimeError(payload.get("message") or "智能体运行失败")
        elif typ == hevents.CANCELLED:
            raise RuntimeError("智能体运行已取消")
    return {"text": text or "（无输出）", "usage": usage}