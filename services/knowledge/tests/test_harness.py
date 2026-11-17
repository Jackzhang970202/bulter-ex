# -*- coding: utf-8 -*-
"""Self-built harness: event log, loop, tools, approvals, compaction."""
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-harness-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.harness import events, loop, session as hsession  # noqa: E402
from knowlens.harness import tools as htools  # noqa: E402
from knowlens.harness.runtime import Harness  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402

HARNESS = Harness()


def fake_stream(calls):
    """calls: list of tool_calls or None (final)."""
    def _stream(messages, **kwargs):
        call = calls.pop(0)
        if call:
            yield {"type": "tool_calls", "calls": [call]}
            yield {"type": "usage", "in": 10, "out": 5}
        else:
            yield {"type": "delta", "text": "计算结果是 5"}
            yield {"type": "usage", "in": 8, "out": 6}
    return _stream


class HarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        events.init()

    def test_tool_loop_and_events(self):
        session = HARNESS.create(kind="agent", title="多步任务", profile="kb",
                                 user_id="u_test")
        plan = [{"id": "c1", "name": "calculator",
                 "arguments": {"expression": "2+3"}}, None]
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream(plan)):
            out = list(HARNESS.run(session["id"], "2+3 等于几", max_steps=4))
        types = [e["type"] for e in out]
        for expected in (events.RUN_START, events.STEP_START,
                         events.TOOL_CALL, events.TOOL_RESULT,
                         events.RESULT, events.DONE):
            self.assertIn(expected, types)
        result = next(e for e in out if e["type"] == events.RESULT)
        self.assertIn("5", result["payload"]["output"])

        saved = HARNESS.events(session["id"])
        self.assertTrue(any(e["type"] == events.TOOL_CALL for e in saved))
        history = hsession.history(session["id"])
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[-1]["role"], "assistant")

    def test_cancel(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        hsession.cancel(session["id"])
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream([None])):
            out = list(HARNESS.run(session["id"], "随便问问"))
        self.assertIn(events.CANCELLED, [e["type"] for e in out])
        self.assertEqual(HARNESS.get(session["id"])["status"], "cancelled")

    def test_approval_flow(self):
        from knowlens.platform import tools as pf_tools
        os.makedirs(pf_tools.WORK_DIR, exist_ok=True)
        name = "approval-%s.txt" % os.urandom(3).hex()
        with open(os.path.join(pf_tools.WORK_DIR, name), "w",
                  encoding="utf-8") as fh:
            fh.write("need approval")
        session = HARNESS.create(kind="agent", user_id="u_test",
                                 profile="worker")
        plan = [{"id": "c1", "name": "file_write",
                 "arguments": {"path": name, "content": "need approval"}}, None]
        collected = []

        def run():
            with patch("knowlens.harness.loop.llm_client.stream",
                       side_effect=fake_stream(plan)):
                for event in HARNESS.run(session["id"], "写入文件",
                                         approval_mode="ask", max_steps=3):
                    collected.append(event)

        thread = threading.Thread(target=run)
        thread.start()
        approval_id = None
        for _ in range(80):
            events_now = HARNESS.events(session["id"])
            row = next((e for e in events_now
                        if e["type"] == events.APPROVAL_REQUIRED), None)
            if row:
                approval_id = row["payload"]["approval_id"]
                break
            time.sleep(0.05)
        self.assertTrue(approval_id, "approval was not requested")
        HARNESS.approve(approval_id, True, "u_admin")
        thread.join(timeout=10)
        result = next(e for e in collected if e["type"] == events.TOOL_RESULT)
        self.assertIn(name, str(result["payload"].get("result")))
        self.assertEqual(HARNESS.get(session["id"])["status"], "idle")

    def test_compaction(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        for i in range(30):
            events.append(session["id"], events.USER_MESSAGE,
                          {"text": "问" * 200 + str(i)})
            events.append(session["id"], events.RESULT,
                          {"output": "答" * 200 + str(i)})
        messages, dropped = hsession.compact_history(session["id"], budget=1200)
        self.assertGreater(dropped, 0)
        self.assertLessEqual(hsession.text_size(messages), 1200)
        saved = HARNESS.events(session["id"])
        self.assertTrue(any(e["type"] == events.COMPACTED for e in saved))
        # every original event is still there
        self.assertEqual(len([e for e in saved
                              if e["type"] == events.USER_MESSAGE]), 30)

    def test_export(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        events.append(session["id"], events.USER_MESSAGE, {"text": "hi"})
        payload = HARNESS.export(session["id"])
        self.assertIn('"type": "user/message"', payload)

    def test_workspace_tools_and_artifact(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        sid = session["id"]
        out, artifact = htools.execute(
            sid, "file_write", {"path": "notes/a.md", "content": "alpha\nbeta\n"})
        self.assertEqual(out["chars"], 11)
        self.assertIsNone(artifact)
        out, _ = htools.execute(sid, "grep", {"pattern": "beta", "glob": "*.md"})
        self.assertEqual(out["matches"][0]["file"], "notes/a.md")
        out, _ = htools.execute(sid, "file_read", {"path": "notes/a.md"})
        self.assertIn("alpha", out["content"])
        out, _ = htools.execute(sid, "file_edit",
                                {"path": "notes/a.md", "old": "beta",
                                 "new": "gamma"})
        self.assertTrue(out["changed"])
        out, _ = htools.execute(sid, "glob", {"pattern": "**/*.md"})
        self.assertIn("notes/a.md", out["files"])
        out, artifact = htools.execute(
            sid, "artifact_write",
            {"name": "report.md", "content": "# ok", "kind": "markdown"})
        self.assertTrue(out["artifact_id"])
        self.assertEqual(artifact["kind"], "markdown")
        self.assertTrue(os.path.exists(artifact["path"]))
        saved = events.get_artifact(out["artifact_id"])
        self.assertEqual(saved["name"], "report.md")
        out, _ = htools.execute(sid, "file_write",
                                {"path": "../escape.txt", "content": "x"})
        self.assertIn("越界", out["error"])

    def test_selected_workspace(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        root = os.path.join(htools.WORKSPACE_DIR, "shared_test")
        db.x("UPDATE harness_sessions SET meta=? WHERE id=?",
             ('{"workspace": "shared_test"}', session["id"]))
        out, _ = htools.execute(session["id"], "file_write",
                                {"path": "inside.txt", "content": "x"})
        self.assertNotIn("error", out)
        self.assertTrue(os.path.isfile(os.path.join(root, "inside.txt")))

    def test_file_revisions_and_diff(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        sid = session["id"]
        htools.execute(sid, "file_write",
                       {"path": "x.md", "content": "第一行\n第二行"})
        htools.execute(sid, "file_edit",
                       {"path": "x.md", "old": "第二行", "new": "第三行"})
        changes = events.change_list(sid)
        self.assertGreaterEqual(len(changes), 2)
        lines = [line for change in changes for line in change["diff"]]
        self.assertTrue(any(line["type"] == "del" for line in lines))
        self.assertTrue(any(line["type"] == "add" for line in lines))

    def test_office_write(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        sid = session["id"]
        cases = {
            "report.docx": "# 标题\n\n这是正文。\n\n- 第一条\n- 第二条",
            "data.xlsx": "名称,数量\nA,1\nB,2",
            "slides.pptx": "# 第一页\n- 要点一\n---\n# 第二页\n- 要点二",
        }
        kinds = {"report.docx": "docx", "data.xlsx": "xlsx",
                 "slides.pptx": "pptx"}
        for name, content in cases.items():
            out, artifact = htools.execute(
                sid, "office_write", {"name": name, "content": content})
            self.assertNotIn("error", out, out)
            self.assertEqual(artifact["kind"], kinds[name])
            self.assertTrue(os.path.exists(artifact["path"]))
            self.assertGreater(artifact["bytes"], 0)

    def test_discovery_tools(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        for name in ("agents_list", "schedules_list", "model_probe"):
            out, _ = htools.execute(session["id"], name, {})
            self.assertNotIn("error", out)
        self.assertGreaterEqual(len(htools.names()), 25)
        self.assertIn("workflow_run", htools.names())
        out, _ = htools.execute(
            session["id"], "schedule_create",
            {"name": "x", "kind": "agent", "ref_id": "a", "cron": "bad"})
        self.assertIn("error", out)

    def test_ask_user_flow(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        plan = [{"id": "c1", "name": "ask_user",
                 "arguments": {"question": "选哪个方案？",
                               "options": ["A", "B"]}}, None]
        collected = []

        def run():
            with patch("knowlens.harness.loop.llm_client.stream",
                       side_effect=fake_stream(plan)):
                for event in HARNESS.run(session["id"], "请先问我",
                                         approval_mode="auto", max_steps=3):
                    collected.append(event)

        thread = threading.Thread(target=run)
        thread.start()
        question_id = None
        for _ in range(80):
            row = next((e for e in HARNESS.events(session["id"])
                        if e["type"] == events.QUESTION_REQUIRED), None)
            if row:
                question_id = row["payload"]["question_id"]
                break
            time.sleep(0.05)
        self.assertTrue(question_id, "question was not requested")
        events.answer_question(question_id, "B")
        thread.join(timeout=10)
        result = next(e for e in collected if e["type"] == events.TOOL_RESULT)
        self.assertEqual(result["payload"]["result"]["answer"], "B")
        self.assertEqual(HARNESS.get(session["id"])["status"], "idle")

    def test_single_user_message_per_turn(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        seen = {}

        def capture(messages, **kwargs):
            seen["messages"] = messages
            yield {"type": "delta", "text": "ok"}
            yield {"type": "usage", "in": 1, "out": 1}

        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=capture):
            list(HARNESS.run(session["id"], "只问一次"))
        users = [m for m in seen["messages"] if m.get("role") == "user"]
        self.assertEqual(len(users), 1)

    def test_replay_and_resume(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        sid = session["id"]
        events.append(sid, events.USER_MESSAGE, {"text": "查一下"})
        events.append(sid, events.STEP_START, {}, step=1)
        events.append(sid, events.TOOL_CALL,
                      {"name": "knowledge_search",
                       "arguments": {"query": "x"}, "risk": "read"}, step=1)
        events.append(sid, events.TOOL_RESULT,
                      {"name": "knowledge_search", "ok": True, "ms": 3,
                       "preview": "结果"}, step=1)
        hsession.set_status(sid, "interrupted")
        replay = hsession.replay_history(sid)
        self.assertEqual(replay[0], {"role": "user", "content": "查一下"})
        self.assertEqual(replay[1]["tool_calls"][0]["name"], "knowledge_search")
        self.assertEqual(replay[2]["content"], "结果")

        captured = {}

        def final(messages, **kwargs):
            captured["messages"] = messages
            yield {"type": "delta", "text": "完成"}
            yield {"type": "usage", "in": 2, "out": 1}

        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=final):
            out = list(HARNESS.resume(sid))
        self.assertIn(events.RESULT, [e["type"] for e in out])
        roles = [m.get("role") for m in captured["messages"]]
        self.assertIn("tool", roles)
        self.assertEqual(roles.count("user"), 1)
        self.assertEqual(HARNESS.get(sid)["status"], "idle")

    def test_fork(self):
        session = HARNESS.create(kind="agent", title="主线", user_id="u_test")
        events.append(session["id"], events.USER_MESSAGE, {"text": "你好"})
        events.append(session["id"], events.RESULT, {"output": "你好呀"})
        branch = HARNESS.fork(session["id"], "分支")
        self.assertNotEqual(branch["id"], session["id"])
        self.assertEqual(branch["meta"]["forked_from"], session["id"])
        history = hsession.history(branch["id"])
        self.assertEqual([m["content"] for m in history], ["你好", "你好呀"])
        saved = HARNESS.events(branch["id"])
        self.assertTrue(any(e["type"] == events.FORKED for e in saved))

    def test_recover_running(self):
        session = HARNESS.create(kind="agent", user_id="u_test")
        hsession.set_status(session["id"], "running")
        self.assertGreaterEqual(events.recover_running(), 1)
        self.assertEqual(HARNESS.get(session["id"])["status"], "interrupted")
        saved = HARNESS.events(session["id"])
        self.assertTrue(any(e["type"] == events.ERROR
                            and (e["payload"] or {}).get("recovered")
                            for e in saved))

    def test_lazy_harness_init_keeps_running_session(self):
        """Creating the API facade must not recover sessions mid-run."""
        from knowlens.harness.runtime import Harness
        session = HARNESS.create(kind="agent", user_id="u_test")
        hsession.set_status(session["id"], "running")
        Harness()
        self.assertEqual(HARNESS.get(session["id"])["status"], "running")
        hsession.set_status(session["id"], "idle")


if __name__ == "__main__":
    unittest.main()