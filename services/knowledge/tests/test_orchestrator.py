# -*- coding: utf-8 -*-
"""Task orchestration: tickets, worker runs, approvals, triggers, outbox."""
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME",
                      tempfile.mkdtemp(prefix="knowlens-orch-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.harness import events as hevents  # noqa: E402
from knowlens.orchestrator import (connectors, documents, engine,  # noqa: E402
                                   projects, remote, schema, tickets,
                                   triggers)
from knowlens.platform import schema as pf_schema  # noqa: E402


def fake_stream(text="完成"):
    def _stream(messages, **kwargs):
        yield {"type": "delta", "text": text}
        yield {"type": "usage", "in": 3, "out": 2}
    return _stream


def fake_tool_then_text(call, text="完成"):
    calls = [call, None]

    def _stream(messages, **kwargs):
        item = calls.pop(0)
        if item:
            yield {"type": "tool_calls", "calls": [item]}
            yield {"type": "usage", "in": 3, "out": 2}
        else:
            yield {"type": "delta", "text": text}
            yield {"type": "usage", "in": 2, "out": 2}
    return _stream


def wait_for(fn, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(0.05)
    return None


class OrchestratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        hevents.init()
        schema.init()

    def test_project_members_and_activity(self):
        project = projects.create("协作项目", "", "u_admin")
        projects.add_member(project["id"], "u_editor", "editor")
        projects.add_member(project["id"], "u_viewer", "viewer")
        self.assertTrue(projects.can(project["id"], "u_editor", "editor"))
        self.assertFalse(projects.can(project["id"], "u_viewer", "editor"))
        self.assertTrue(projects.can(project["id"], "u_viewer", "viewer"))
        listed = projects.list_projects("u_editor")
        self.assertTrue(any(p["id"] == project["id"] for p in listed))
        ticket = tickets.create("项目任务", "输出完成", user_id="u_editor",
                                project_id=project["id"])
        acts = projects.activity(project["id"])
        self.assertTrue(any(a["type"].startswith("ticket/") for a in acts))
        with self.assertRaises(ValueError):
            projects.remove_member(project["id"], "u_admin")
        self.assertEqual(len(projects.members(project["id"])), 3)

    def test_ticket_lifecycle_and_worker(self):
        ticket = tickets.create("测试任务", "请输出完成", user_id="u_test")
        self.assertEqual(ticket["status"], "queued")
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("任务完成")):
            engine.start_async(ticket["id"])
            row = wait_for(lambda: (tickets.get(ticket["id"])
                                    if tickets.get(ticket["id"])["status"]
                                    == "review" else None))
        self.assertTrue(row, "worker did not finish")
        self.assertIn("任务完成", row["output"])
        self.assertTrue(row["session_id"].startswith("hs_"))
        done = engine.accept(ticket["id"])
        self.assertEqual(done["status"], "done")
        detail = engine.detail(ticket["id"])
        self.assertEqual(detail["ticket"]["id"], ticket["id"])
        self.assertTrue(detail["harness_events"])

    def test_local_folder_ticket(self):
        from knowlens.localfiles import schema as lf_schema
        from knowlens.localfiles import service as lf_service
        lf_schema.init()
        folder = tempfile.mkdtemp(prefix="knowlens-local-ticket-")
        with open(os.path.join(folder, "note.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write("hello-local\n")
        grant = lf_service.create_grant("u_local", folder, "本机目录")
        ticket = tickets.create("本机任务", "读 note.txt", user_id="u_local",
                                workspace="local:" + grant["id"])
        seen = {}

        def _stream(messages, **kwargs):
            seen["system"] = messages[0]["content"]
            yield {"type": "delta", "text": "完成"}
            yield {"type": "usage", "in": 3, "out": 2}

        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=_stream):
            engine.start_async(ticket["id"])
            row = wait_for(lambda: (tickets.get(ticket["id"])
                                    if tickets.get(ticket["id"])["status"]
                                    == "review" else None))
        self.assertTrue(row, "local ticket did not finish")
        self.assertIn("grant_id=" + grant["id"], seen["system"])
        lf_service.write_file(grant["id"], "u_local", "new.txt", "hello",
                              reason="test")
        detail = engine.detail(ticket["id"])
        self.assertEqual(detail["workspace_info"]["kind"], "local")
        self.assertTrue(any(item["path"] == "note.txt"
                            for item in detail["workspace"]))
        changes = [c for c in detail["changes"] if c["path"] == "new.txt"]
        self.assertTrue(changes, detail["changes"])
        self.assertTrue(any(line["type"] == "add" and "hello" in line["text"]
                            for line in changes[-1]["diff"]))

    def test_ask_mode_blocks_write_tools(self):
        ticket = tickets.create("只读模式", "读一下", user_id="u_test",
                                mode="ask")
        call = {"id": "c1", "name": "file_write",
                "arguments": {"path": "a.txt", "content": "x"}}
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_tool_then_text(call)):
            engine.start_async(ticket["id"])
            row = wait_for(lambda: (tickets.get(ticket["id"])
                                    if tickets.get(ticket["id"])["status"]
                                    == "review" else None))
        self.assertTrue(row)
        results = [e for e in hevents.list_events(row["session_id"])
                   if e["type"] == hevents.TOOL_RESULT]
        self.assertTrue(results)
        self.assertIn("工具不可用", str(results[-1]["payload"].get("preview")))

    def test_worker_waits_for_approval(self):
        ticket = tickets.create("需要审批", "写一个文件", user_id="u_test",
                                approval_mode="ask")
        call = {"id": "c1", "name": "file_write",
                "arguments": {"path": "a.txt", "content": "x"}}
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_tool_then_text(call)):
            engine.start_async(ticket["id"])
            waiting = wait_for(lambda: (tickets.get(ticket["id"])
                                        if tickets.get(ticket["id"])["status"]
                                        == "waiting" else None))
            self.assertTrue(waiting, "ticket did not wait for approval")
            session_id = waiting["session_id"]
            approval = wait_for(lambda: next(
                (e for e in hevents.list_events(session_id)
                 if e["type"] == hevents.APPROVAL_REQUIRED), None))
            self.assertTrue(approval)
            hevents.decide_approval(approval["payload"]["approval_id"], True,
                                    "u_test")
            finished = wait_for(lambda: (tickets.get(ticket["id"])
                                         if tickets.get(ticket["id"])["status"]
                                         == "review" else None))
        self.assertTrue(finished, "worker did not finish after approval")

    def test_schedule_trigger_and_webhook(self):
        trigger = triggers.create(
            "每日汇总", "*/5 * * * *", title="每日汇总",
            goal="输出完成", connector_id="")
        self.assertTrue(trigger["next_run"])
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("定时完成")):
            ticket = triggers.run_now(trigger["id"])
            self.assertTrue(ticket["id"])
            self.assertTrue(wait_for(lambda: (tickets.get(ticket["id"])
                                              if tickets.get(ticket["id"])
                                              ["status"] == "review" else None)))
            hook = triggers.webhook_fire(trigger["token"],
                                         {"id": "ext-1", "goal": "来自 webhook"})
            self.assertTrue(hook["id"])
            again = triggers.webhook_fire(trigger["token"],
                                          {"id": "ext-1", "goal": "重复"})
            self.assertEqual(hook["id"], again["id"])
        with self.assertRaises(ValueError):
            triggers.create("错误 cron", "bad", goal="x")

    def test_document_source_oauth(self):
        connector = connectors.create(
            "ima OAuth", "ima",
            {"list_url": "http://127.0.0.1/docs",
             "token_url": "http://127.0.0.1/token",
             "client_id": "cid", "client_secret": "cs",
             "target_workspace": "oauth_test"})
        token_resp = Mock()
        token_resp.status_code = 200
        token_resp.json.return_value = {"access_token": "tok-1",
                                        "expires_in": 3600}
        list_resp = Mock()
        list_resp.status_code = 200
        list_resp.json.return_value = {"items": [
            {"name": "a.md", "content": "A"}]}
        with patch.dict(os.environ, {"KNOWLENS_ALLOW_PRIVATE_HTTP": "1"}), \
                patch("knowlens.orchestrator.documents.requests.post",
                      return_value=token_resp), \
                patch("knowlens.orchestrator.documents.requests.get",
                      return_value=list_resp) as get:
            out = documents.sync(connector)
        self.assertEqual(out["total"], 1)
        _, kwargs = get.call_args
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer tok-1")

    def test_document_source_connector(self):
        connector = connectors.create(
            "腾讯文档", "tencent_docs",
            {"list_url": "http://127.0.0.1/docs",
             "token": "t", "target_workspace": "docs_test"})
        fake = Mock()
        fake.status_code = 200
        fake.json.return_value = {"items": [
            {"name": "策略.md", "content": "# 策略\n内容"},
            {"title": "周报", "content": "本周进展"},
        ]}
        with patch.dict(os.environ, {"KNOWLENS_ALLOW_PRIVATE_HTTP": "1"}), \
                patch("knowlens.orchestrator.documents.requests.get",
                      return_value=fake):
            out = documents.sync(connector)
        self.assertEqual(out["workspace"], "docs_test")
        self.assertEqual(out["total"], 2)
        self.assertTrue(out["imported"])
        self.assertEqual(out["errors"], [])

    def test_remote_assistant(self):
        channel = remote.create_channel("测试助理", "generic", "", "",
                                        "u_admin")
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("远程完成")):
            result = remote.handle(channel["token"],
                                   {"text": "计算 2+2", "id": "m1",
                                    "user": "wx_user"})
            self.assertIn("已创建任务", result["reply"])
            again = remote.handle(channel["token"],
                                  {"text": "计算 2+2", "id": "m1"})
            self.assertTrue(again.get("duplicate"))
        rows = remote.messages(channel["id"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["external_user"], "wx_user")

    def test_remote_channel_reply_format(self):
        channel = remote.create_channel(
            "企微助理", "wecom", "http://127.0.0.1/hook", "", "u_admin")
        with patch.dict(os.environ, {"KNOWLENS_ALLOW_PRIVATE_HTTP": "1"}), \
                patch("knowlens.orchestrator.remote.requests.post") as post:
            post.return_value.status_code = 200
            self.assertTrue(remote._send(channel, "任务完成"))
        _, kwargs = post.call_args
        self.assertEqual(kwargs["json"]["msgtype"], "text")
        self.assertEqual(kwargs["json"]["text"]["content"], "任务完成")

    def test_stop_and_retry(self):
        ticket = tickets.create("可停止", "输出完成", user_id="u_test")
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("完成")):
            engine.start_async(ticket["id"])
            wait_for(lambda: tickets.get(ticket["id"])["status"] == "review")
        stopped = engine.stop(ticket["id"])
        self.assertEqual(stopped["status"], "cancelled")
        failed = tickets.update(ticket["id"], status="failed", error="x")
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("重试完成")):
            engine.retry(ticket["id"])
            row = wait_for(lambda: (tickets.get(ticket["id"])
                                    if tickets.get(ticket["id"])["status"]
                                    == "review" else None))
        self.assertTrue(row)
        self.assertIn("重试完成", row["output"])

    def test_once_trigger(self):
        trigger = triggers.create("单次", "", goal="输出完成",
                                  kind="once", run_at="2000-01-01 00:00:00")
        self.assertEqual(trigger["kind"], "once")
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("单次完成")):
            self.assertGreaterEqual(triggers.tick(), 1)
        again = triggers.get(trigger["id"])
        self.assertEqual(again["enabled"], 0)
        self.assertEqual(again["next_run"], "")

    def test_tick_creates_ticket(self):
        trigger = triggers.create("每分钟", "* * * * *", goal="输出完成")
        db.x("UPDATE orch_triggers SET next_run='2000-01-01 00:00:00' "
             "WHERE id=?", (trigger["id"],))
        before = len(tickets.list_tickets(limit=200))
        with patch("knowlens.harness.loop.llm_client.stream",
                   side_effect=fake_stream("定时完成")):
            self.assertGreaterEqual(triggers.tick(), 1)
            wait_for(lambda: len(tickets.list_tickets(limit=200)) > before)
        self.assertGreater(len(tickets.list_tickets(limit=200)), before)

    def test_connector_webhook_signature(self):
        connector = connectors.create(
            "钩子", "webhook", {"url": "http://127.0.0.1/hook",
                                "secret": "s"})
        ticket = {"id": "tk_hook", "title": "通知", "status": "review",
                  "goal": "x", "output": "完成", "error": "",
                  "user_id": "u_admin", "updated_at": ""}
        with patch.dict(os.environ, {"KNOWLENS_ALLOW_PRIVATE_HTTP": "1"}), \
                patch("knowlens.orchestrator.connectors.requests.post") as post:
            post.return_value.status_code = 200
            connectors.enqueue(ticket, connector["id"])
            row = wait_for(lambda: (connectors.list_outbox(ticket_id="tk_hook")[0]
                                    if connectors.list_outbox(ticket_id="tk_hook")
                                    and connectors.list_outbox(
                                        ticket_id="tk_hook")[0]["status"] == "sent"
                                    else None))
        self.assertTrue(row)
        _, kwargs = post.call_args
        self.assertIn("X-KnowLens-Signature", kwargs["headers"])

    def test_connector_wecom(self):
        connector = connectors.create(
            "企微", "wecom", {"url": "http://127.0.0.1/hook"})
        ticket = {"id": "tk_wecom", "title": "经营简报", "status": "review",
                  "goal": "x", "output": "收入 100 万", "error": "",
                  "user_id": "u_admin", "updated_at": ""}
        with patch.dict(os.environ, {"KNOWLENS_ALLOW_PRIVATE_HTTP": "1"}), \
                patch("knowlens.orchestrator.connectors.requests.post") as post:
            post.return_value.status_code = 200
            connectors.enqueue(ticket, connector["id"])
            row = wait_for(lambda: (connectors.list_outbox(ticket_id="tk_wecom")[0]
                                    if connectors.list_outbox(ticket_id="tk_wecom")
                                    and connectors.list_outbox(
                                        ticket_id="tk_wecom")[0]["status"] == "sent"
                                    else None))
        self.assertTrue(row)
        _, kwargs = post.call_args
        self.assertEqual(kwargs["json"]["msgtype"], "text")
        self.assertIn("经营简报", kwargs["json"]["text"]["content"])

    def test_connector_inapp(self):
        connector = connectors.create("应用内", "inapp", {})
        ticket = {"id": "tk_demo", "title": "完成通知", "status": "review",
                  "goal": "x", "output": "已完成", "error": "",
                  "user_id": "u_admin", "updated_at": ""}
        outbox_id = connectors.enqueue(ticket, connector["id"])
        row = wait_for(lambda: (connectors.list_outbox(ticket_id="tk_demo")[0]
                                if connectors.list_outbox(ticket_id="tk_demo")
                                and connectors.list_outbox(
                                    ticket_id="tk_demo")[0]["status"] == "sent"
                                else None))
        self.assertTrue(row, f"outbox not sent: {outbox_id}")


    def test_event_trigger_idempotency(self):
        trigger = triggers.create("事件触发", "", goal="输出完成",
                                  kind="event", event_name="deal.closed",
                                  tenant_id="t_default")
        try:
            first = triggers.fire_event("deal.closed", "t_default",
                                        "evt-key-1")
            self.assertEqual(first["fired"], 1, first)
            self.assertFalse(first["duplicate"])
            second = triggers.fire_event("deal.closed", "t_default",
                                         "evt-key-1")
            self.assertTrue(second["duplicate"])
            self.assertEqual(second["fired"], 0)
            rows = triggers.list_triggers("t_default")
            self.assertTrue(any(row["id"] == trigger["id"] for row in rows))
        finally:
            for ticket_id in first.get("tickets", []):
                try:
                    engine.stop(ticket_id)
                except Exception:
                    pass
                for _ in range(50):
                    row = tickets.get(ticket_id)
                    if not row or row["status"] in ("cancelled", "failed",
                                                    "review", "done"):
                        break
                    time.sleep(0.1)
                db.x("DELETE FROM orch_events WHERE ticket_id=?", (ticket_id,))
                db.x("DELETE FROM orch_tickets WHERE id=?", (ticket_id,))
            db.x("DELETE FROM orch_triggers WHERE id=?", (trigger["id"],))
            db.x("DELETE FROM orch_event_keys WHERE key='evt-key-1'")

if __name__ == "__main__":
    unittest.main()