# -*- coding: utf-8 -*-
"""Platform API tests (stub model, temporary data dir, no network calls)."""
import io
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-test-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.platform import schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
VIEWER = {"X-User-Id": "u_viewer"}


def sse_events(text):
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


class PlatformTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        schema.init()
        from knowlens import kb2
        kb2.init()
        cls.client = TestClient(app)

    def setUp(self):
        self.c = TestClient(app)

    def test_health_and_users(self):
        r = self.c.get("/api/platform/health", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        users = self.c.get("/api/platform/users", headers=ADMIN).json()
        self.assertEqual(users["total"], 3)

    def test_agent_lifecycle_and_run(self):
        payload = {
            "name": "测试智能体", "title": "测试", "category": "test",
            "system_prompt": "你是测试助手", "max_steps": 2,
            "tool_ids": ["calculator"], "tags": ["test"],
        }
        r = self.c.post("/api/platform/agents", headers=ADMIN, json=payload)
        self.assertEqual(r.status_code, 200, r.text)
        agent = r.json()
        aid = agent["id"]
        self.assertEqual(agent["status"], "draft")

        r = self.c.post(f"/api/platform/agents/{aid}/transition",
                        headers=ADMIN, json={"action": "submit"})
        self.assertEqual(r.json()["status"], "review")
        r = self.c.post(f"/api/platform/agents/{aid}/transition",
                        headers=ADMIN, json={"action": "approve"})
        self.assertEqual(r.json()["status"], "published")
        self.assertEqual(r.json()["version"], 1)

        r = self.c.post(f"/api/platform/agents/{aid}/run", headers=ADMIN,
                        json={"message": "你好"})
        self.assertEqual(r.status_code, 200, r.text)
        events = sse_events(r.text)
        types = [e["type"] for e in events]
        self.assertIn("run_start", types)
        self.assertIn("result", types)
        self.assertIn("done", types)
        run_id = next(e["run_id"] for e in events if e["type"] == "run_start")

        detail = self.c.get(f"/api/platform/runs/{run_id}", headers=ADMIN).json()
        self.assertEqual(detail["run"]["status"], "done")
        self.assertGreaterEqual(len(detail["steps"]), 1)

        stats = self.c.get(f"/api/platform/agents/{aid}/stats",
                           headers=ADMIN).json()
        self.assertGreaterEqual(stats["runs"], 1)
        versions = self.c.get(f"/api/platform/agents/{aid}/versions",
                              headers=ADMIN).json()
        self.assertEqual(versions["total"], 1)

    def test_viewer_cannot_create(self):
        r = self.c.post("/api/platform/agents", headers=VIEWER,
                        json={"name": "x"})
        self.assertEqual(r.status_code, 403)

    def test_skill_custom_and_run(self):
        r = self.c.post("/api/platform/skills", headers=ADMIN, json={
            "name": "hello-skill", "description": "打招呼",
            "kind": "prompt", "content": "请用一句话回应用户：{{input}}",
        })
        self.assertEqual(r.status_code, 200, r.text)
        sid = r.json()["id"]
        r = self.c.post(f"/api/platform/skills/{sid}/run", headers=ADMIN,
                        json={"input": "早上好"})
        events = sse_events(r.text)
        result = next(e for e in events if e["type"] == "result")
        self.assertIn("早上好", result["output"])

    def test_catalog_has_800_skills(self):
        r = self.c.get("/api/platform/skills/catalog?limit=5", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertGreaterEqual(body["total"], 800)
        self.assertEqual(len(body["items"]), 5)
        facets = self.c.get("/api/platform/skills/catalog/facets",
                            headers=ADMIN).json()
        self.assertGreaterEqual(facets["total"], 800)

    def test_workflow_validate_and_run(self):
        nodes = [
            {"id": "start", "type": "start", "next": "a"},
            {"id": "a", "type": "llm", "label": "处理",
             "config": {"prompt": "处理：{input}"}, "next": "end"},
            {"id": "end", "type": "end"},
        ]
        bad = self.c.post("/api/platform/workflows/validate", headers=ADMIN,
                          json={"nodes": [{"id": "x", "type": "nope"}]})
        self.assertFalse(bad.json()["ok"])
        r = self.c.post("/api/platform/workflows", headers=ADMIN,
                        json={"name": "测试流程", "nodes": nodes})
        self.assertEqual(r.status_code, 200, r.text)
        wid = r.json()["id"]
        r = self.c.post(f"/api/platform/workflows/{wid}/run", headers=ADMIN,
                        json={"input": "一段输入"})
        events = sse_events(r.text)
        types = [e["type"] for e in events]
        self.assertIn("result", types)
        self.assertIn("done", types)

    def test_workflow_approval_resume(self):
        nodes = [
            {"id": "start", "type": "start", "next": "approve"},
            {"id": "approve", "type": "approval", "label": "确认",
             "config": {"message": "继续？"}, "next": "end"},
            {"id": "end", "type": "end"},
        ]
        wid = self.c.post("/api/platform/workflows", headers=ADMIN,
                          json={"name": "审批流程", "nodes": nodes}).json()["id"]
        events = sse_events(self.c.post(
            f"/api/platform/workflows/{wid}/run", headers=ADMIN,
            json={"input": "x"}).text)
        approval = next(e for e in events if e["type"] == "approval")
        run_id = approval["run_id"]
        r = self.c.post(f"/api/platform/runs/{run_id}/approve", headers=ADMIN,
                        json={"approved": True})
        self.assertEqual(r.status_code, 200, r.text)
        resumed = sse_events(r.text)
        self.assertIn("result", [e["type"] for e in resumed])

    def test_team_roundtable(self):
        agent_ids = []
        for name in ("成员甲", "成员乙"):
            aid = self.c.post("/api/platform/agents", headers=ADMIN,
                              json={"name": name}).json()["id"]
            agent_ids.append(aid)
        team = self.c.post("/api/platform/teams", headers=ADMIN, json={
            "name": "测试团队", "strategy": "roundtable",
            "members": [{"agent_id": a, "role": n}
                        for a, n in zip(agent_ids, ("甲", "乙"))],
            "max_turns": 2,
        }).json()
        events = sse_events(self.c.post(
            f"/api/platform/teams/{team['id']}/run", headers=ADMIN,
            json={"message": "给出结论"}).text)
        types = [e["type"] for e in events]
        self.assertIn("handoff", types)
        self.assertIn("result", types)

    def test_memory_and_review(self):
        mem = self.c.post("/api/platform/memories", headers=ADMIN, json={
            "scope": "agent", "ref_id": "ag_x", "kind": "preference",
            "content": "用户偏好简洁回答",
        })
        self.assertEqual(mem.status_code, 200, mem.text)
        mid = mem.json()["id"]
        r = self.c.post(f"/api/platform/memories/{mid}/approve", headers=ADMIN)
        self.assertEqual(r.json()["status"], "active")
        active = self.c.get("/api/platform/memories?status=active",
                            headers=ADMIN).json()
        self.assertTrue(any(x["id"] == mid for x in active["items"]))

    def test_schedule_cron_and_run(self):
        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "调度智能体"}).json()
        r = self.c.post("/api/platform/schedules", headers=ADMIN, json={
            "name": "每天九点", "kind": "agent", "ref_id": agent["id"],
            "cron": "0 9 * * *",
        })
        self.assertEqual(r.status_code, 200, r.text)
        sid = r.json()["id"]
        self.assertTrue(r.json()["next_run"])
        bad = self.c.post("/api/platform/schedules", headers=ADMIN, json={
            "name": "坏表达式", "kind": "agent", "ref_id": agent["id"],
            "cron": "not a cron",
        })
        self.assertEqual(bad.status_code, 400)
        run = self.c.post(f"/api/platform/schedules/{sid}/run", headers=ADMIN)
        self.assertEqual(run.status_code, 200, run.text)
        self.assertTrue(run.json()["ok"], run.text)
        runs = self.c.get(f"/api/platform/schedules/{sid}/runs",
                          headers=ADMIN).json()
        self.assertGreaterEqual(runs["total"], 1)

    def test_search_and_overview(self):
        r = self.c.get("/api/platform/search?q=测试", headers=ADMIN)
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(r.json()["total"], 0)
        r = self.c.get("/api/platform/overview", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("counts", r.json())
        self.assertEqual(len(r.json()["trend"]), 14)

    def test_audit_written(self):
        r = self.c.get("/api/platform/audit", headers=ADMIN)
        self.assertEqual(r.status_code, 200)
        actions = [x["action"] for x in r.json()["items"]]
        self.assertTrue(any(a.startswith("agent.") for a in actions))

    def test_agent_templates_and_export(self):
        r = self.c.get("/api/platform/agents/templates", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(r.json()["total"], 3)
        r = self.c.get("/api/platform/export", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("pf_agents", r.json()["tables"])
        self.assertEqual(
            self.c.get("/api/platform/export", headers=VIEWER).status_code, 403)

    def test_team_templates_and_session_isolation(self):
        r = self.c.get("/api/platform/teams/templates", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(r.json()["total"], 3)
        a = self.c.post("/api/platform/agents", headers=ADMIN,
                        json={"name": "会话甲"}).json()
        b = self.c.post("/api/platform/agents", headers=ADMIN,
                        json={"name": "会话乙"}).json()
        first = sse_events(self.c.post(
            f"/api/platform/agents/{a['id']}/run", headers=ADMIN,
            json={"message": "你好"}).text)
        sid = next(e["session_id"] for e in first if e["type"] == "run_start")
        second = sse_events(self.c.post(
            f"/api/platform/agents/{b['id']}/run", headers=ADMIN,
            json={"message": "你好", "session_id": sid}).text)
        other = next(e["session_id"] for e in second if e["type"] == "run_start")
        self.assertNotEqual(sid, other)

    def test_maintenance_export_and_catalog_refresh(self):
        from knowlens.platform import services
        run_id = services.uid("run_old")
        db.x("INSERT INTO pf_runs(id,kind,ref_id,title,status,input,user_id,"
             "space_id,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
             (run_id, "agent", "x", "old", "done", "{}", "u_admin", "",
              "2000-01-01 00:00:00"))
        db.x("INSERT INTO pf_run_steps(id,run_id,seq,type,name,input,output,"
             "status,ms,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
             (services.uid("st_"), run_id, 1, "llm", "x", "{}", "y", "ok",
              0, "2000-01-01 00:00:00"))
        r = self.c.post("/api/platform/maintenance/retention", headers=ADMIN,
                        json={"days": 30})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(r.json()["runs"], 1)
        self.assertIsNone(db.one("SELECT id FROM pf_runs WHERE id=?", (run_id,)))

        db.x("INSERT INTO qa_events(id,session_id,space_id,question,answer,"
             "verdict,citations,provenance,feedback,correction,created_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
             (services.uid("qe_"), "", "sp_test", "导出问题", "导出答案",
              "陈述", "[]", "[]", "", "", services.now()))
        r = self.c.get("/api/platform/export/qa?space_id=sp_test", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("text/csv", r.headers["content-type"])
        self.assertIn("导出问题", r.text)

        r = self.c.post("/api/platform/skills/catalog/refresh", headers=ADMIN)
        self.assertGreaterEqual(r.json()["total"], 800)

    def test_expert_stats(self):
        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "专家统计智能体"}).json()
        ex = self.c.post("/api/platform/experts", headers=ADMIN, json={
            "name": "统计专家", "agent_id": agent["id"]}).json()
        r = self.c.get(f"/api/platform/experts/{ex['id']}/stats", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        for key in ("uses", "rating", "agent_runs", "success_rate"):
            self.assertIn(key, r.json())

    def test_skill_packs_notifications_and_bulk_tags(self):
        from knowlens.platform import services
        skill = self.c.post("/api/platform/skills", headers=ADMIN, json={
            "name": "pack-skill", "content": "技能包测试", "kind": "prompt",
        }).json()
        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "技能包智能体"}).json()
        pack = self.c.post("/api/platform/skill-packs", headers=ADMIN, json={
            "name": "测试包", "description": "d",
            "skill_ids": [skill["id"]],
        })
        self.assertEqual(pack.status_code, 200, pack.text)
        pid = pack.json()["id"]
        r = self.c.post(f"/api/platform/skill-packs/{pid}/apply", headers=ADMIN,
                        json={"agent_id": agent["id"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(skill["id"], r.json()["skill_ids"])

        services.notify("u_admin", "test", "测试通知", "正文", "#ops")
        notif = self.c.get("/api/platform/notifications", headers=ADMIN).json()
        self.assertGreaterEqual(notif["unread"], 1)
        self.assertTrue(any(n["title"] == "测试通知" for n in notif["items"]))
        self.c.post("/api/platform/notifications/read-all", headers=ADMIN)
        self.assertEqual(
            self.c.get("/api/platform/notifications?unread=1",
                       headers=ADMIN).json()["unread"], 0)

        sid = services.uid("sp_")
        lid = services.uid("lb_")
        did = services.uid("doc_")
        db.x("INSERT INTO spaces(id,name,description,created_at) VALUES(?,?,?,?)",
             (sid, "标签空间", "", services.now()))
        db.x("INSERT INTO libraries(id,space_id,name,description,summary,"
             "created_at) VALUES(?,?,?,?,?,?)",
             (lid, sid, "标签库", "", "", services.now()))
        db.x("INSERT INTO documents(id,space_id,library_id,name,kind,status,"
             "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
             (did, sid, lid, "a.md", "md", "ready", services.now(),
              services.now()))
        r = self.c.post("/api/platform/documents/bulk_tags", headers=ADMIN,
                        json={"document_ids": [did], "add": ["批量标签"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["added"], 1)
        tagged = db.one("SELECT t.name FROM tags t JOIN doc_tags dt ON "
                        "dt.tag_id=t.id WHERE dt.document_id=?", (did,))
        self.assertEqual(tagged["name"], "批量标签")
        r = self.c.post("/api/platform/documents/bulk_tags", headers=ADMIN,
                        json={"document_ids": [did], "remove": ["批量标签"]})
        self.assertEqual(r.json()["removed"], 1)
        self.assertEqual(self.c.post(
            "/api/platform/documents/bulk_tags", headers=VIEWER,
            json={"document_ids": [did], "add": ["x"]}).status_code, 403)

    def test_mcp_install_and_tools_registry(self):
        r = self.c.post("/api/platform/mcp/install", headers=ADMIN, json={
            "name": "mcp-test", "url": "https://example.com/mcp",
            "tool": "ping", "arguments": {},
        })
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["kind"], "mcp")
        sid = r.json()["id"]
        self.assertTrue(any(t["id"] == "call_agent" for t in
                            self.c.get("/api/platform/tools",
                                       headers=ADMIN).json()["items"]))
        self.c.delete(f"/api/platform/skills/{sid}", headers=ADMIN)

    def test_url_ingest_with_stubbed_fetch(self):
        from unittest.mock import patch
        from knowlens.platform import services
        sid = services.uid("sp_")
        lid = services.uid("lb_")
        db.x("INSERT INTO spaces(id,name,description,created_at) VALUES(?,?,?,?)",
             (sid, "网页空间", "", services.now()))
        db.x("INSERT INTO libraries(id,space_id,name,description,summary,"
             "created_at) VALUES(?,?,?,?,?,?)",
             (lid, sid, "网页库", "", "", services.now()))
        fake = {"url": "https://example.com/a", "title": "示例文章",
                "markdown": "# 正文\n\n这是一段用于测试的网页正文。"}
        with patch("knowlens.platform.webingest.fetch_page", return_value=fake), \
                patch("knowlens.platform.webingest.ingest.start_job"):
            r = self.c.post("/api/platform/ingest/preview", headers=ADMIN,
                            json={"url": "https://example.com/a"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("网页正文", r.json()["markdown"])
            r = self.c.post("/api/platform/ingest/url", headers=ADMIN, json={
                "space_id": sid, "library_id": lid,
                "url": "https://example.com/a", "tags": ["外部资料"],
            })
            self.assertEqual(r.status_code, 200, r.text)
            did = r.json()["document_id"]
            row = db.one("SELECT * FROM documents WHERE id=?", (did,))
            self.assertEqual(row["kind"], "md")
            self.assertEqual(row["status"], "pending")
            tag = db.one("SELECT t.name FROM tags t JOIN doc_tags dt ON "
                         "dt.tag_id=t.id WHERE dt.document_id=?", (did,))
            self.assertEqual(tag["name"], "外部资料")

    def test_security_regressions(self):
        # invalid team members are rejected, not persisted as a 500
        bad = self.c.post("/api/platform/teams", headers=ADMIN,
                          json={"name": "坏团队", "members": ["a"]})
        self.assertEqual(bad.status_code, 400, bad.text)
        self.assertEqual(self.c.get("/api/platform/teams",
                                    headers=ADMIN).status_code, 200)
        # cyclic workflow rejected at creation
        nodes = [
            {"id": "s", "type": "start", "next": "a"},
            {"id": "a", "type": "llm", "next": "b"},
            {"id": "b", "type": "llm", "next": "a"},
            {"id": "end", "type": "end"},
        ]
        r = self.c.post("/api/platform/workflows", headers=ADMIN,
                        json={"name": "环", "nodes": nodes})
        self.assertEqual(r.status_code, 400)
        # rejected memory can be proposed again as a new pending candidate
        mem = self.c.post("/api/platform/memories", headers=ADMIN, json={
            "scope": "agent", "ref_id": "ag_r", "content": "同一条经验",
        }).json()
        self.c.post(f"/api/platform/memories/{mem['id']}/reject",
                    headers=ADMIN)
        again = self.c.post("/api/platform/memories", headers=ADMIN, json={
            "scope": "agent", "ref_id": "ag_r", "content": "同一条经验",
        }).json()
        self.assertNotEqual(again["id"], mem["id"])
        self.assertEqual(again["status"], "pending")
        # SSRF guard on skill import
        r = self.c.post("/api/platform/skills/import", headers=ADMIN,
                        json={"url": "http://127.0.0.1:8633/api/status"})
        self.assertEqual(r.status_code, 400)

    def test_non_streaming_path_keeps_tool_gate(self):
        from unittest.mock import patch
        from knowlens.platform import runtime
        agent = {"id": "ag_gate", "name": "g", "system_prompt": "",
                 "space_id": "", "library_ids": "[]", "skill_ids": "[]",
                 "tool_ids": '["file_read"]', "model": "",
                 "temperature": 0.2, "max_steps": 2, "memory_enabled": 0,
                 "status": "published", "created_at": ""}
        replies = [
            {"text": "", "usage": {"in": 0, "out": 0}, "tool_calls": [
                {"id": "c1", "name": "file_read", "arguments": {"path": "x"}}]},
            {"text": "done", "usage": {"in": 0, "out": 0}, "tool_calls": []},
        ]

        def fake_stream(messages, **kwargs):
            reply = replies.pop(0)
            if reply["tool_calls"]:
                yield {"type": "tool_calls", "calls": reply["tool_calls"]}
            else:
                yield {"type": "delta", "text": reply["text"]}
            yield {"type": "usage", "in": 0, "out": 0}

        executed = []
        with patch("knowlens.platform.llm_client.stream",
                   side_effect=fake_stream),                 patch("knowlens.platform.tools.execute",
                      side_effect=lambda n, a, c: executed.append(n) or {"ok": 1}):
            result = runtime.agent_answer(agent, "hi", user_id="u_viewer")
        self.assertEqual(executed, [])
        self.assertEqual(result["text"], "done")

    def test_delete_agent_detaches_team(self):
        ag = self.c.post("/api/platform/agents", headers=ADMIN,
                         json={"name": "待删智能体"}).json()
        team = self.c.post("/api/platform/teams", headers=ADMIN, json={
            "name": "含待删成员", "members": [{"agent_id": ag["id"],
                                            "role": "成员"}],
        }).json()
        self.assertEqual(
            self.c.delete(f"/api/platform/agents/{ag['id']}",
                          headers=ADMIN).status_code, 200)
        rows = self.c.get("/api/platform/teams", headers=ADMIN).json()["items"]
        target = next(t for t in rows if t["id"] == team["id"])
        self.assertEqual(target["members"], [])

    def test_chat_attachments_and_workflow_inputs(self):
        r = self.c.post("/api/platform/files", headers=ADMIN,
                        files={"files": ("note.txt", "代号 bluebird".encode(),
                                         "text/plain")})
        self.assertEqual(r.status_code, 200, r.text)
        item = r.json()["items"][0]
        self.assertEqual(item["kind"], "txt")
        self.assertIn("bluebird", item["preview"])
        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "附件智能体"}).json()
        events = sse_events(self.c.post(
            f"/api/platform/agents/{agent['id']}/run", headers=ADMIN,
            json={"message": "附件说了什么", "file_ids": [item["id"]]}).text)
        run_id = next(e["run_id"] for e in events if e["type"] == "run_start")
        steps = self.c.get(f"/api/platform/runs/{run_id}",
                           headers=ADMIN).json()["steps"]
        self.assertTrue(any(st["type"] == "attachment" for st in steps))
        self.assertEqual(self.c.delete(
            f"/api/platform/files/{item['id']}", headers=ADMIN).status_code, 200)

        nodes = [
            {"id": "s", "type": "start", "next": "a"},
            {"id": "a", "type": "llm", "config": {"prompt": "回答：{input}"},
             "next": "end"},
            {"id": "end", "type": "end"},
        ]
        schema = [{"key": "input", "label": "问题", "type": "textarea",
                   "required": True}]
        wf = self.c.post("/api/platform/workflows", headers=ADMIN, json={
            "name": "表单流程", "nodes": nodes, "input_schema": schema,
        }).json()
        self.assertEqual(wf["input_schema"], schema)
        events = sse_events(self.c.post(
            f"/api/platform/workflows/{wf['id']}/run", headers=ADMIN,
            json={"inputs": {"input": "什么是知识库"}}).text)
        result = next(e for e in events if e["type"] == "result")
        self.assertTrue(result["output"])

    def test_excel_api(self):
        import io as _io
        import pandas as pd
        from unittest.mock import patch
        buf = _io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            pd.DataFrame({"月份": ["1月", "2月"],
                          "销售额": [100, 150]}).to_excel(
                writer, sheet_name="销售", index=False)
        buf.seek(0)
        r = self.c.post("/api/platform/excel/upload", headers=ADMIN,
                        files={"files": ("sales.xlsx", buf.getvalue())})
        self.assertEqual(r.status_code, 200, r.text)
        item = r.json()["items"][0]
        self.assertEqual(item["kind"], "xlsx")
        fid = item["id"]
        prof = self.c.get("/api/platform/excel/profile",
                          headers=ADMIN, params={"file_id": fid})
        self.assertEqual(prof.status_code, 200, prof.text)
        self.assertEqual(prof.json()["sheets"][0]["columns"],
                         ["月份", "销售额"])
        sug = self.c.post("/api/platform/excel/suggest", headers=ADMIN,
                          json={"file_id": fid})
        self.assertTrue(sug.json()["items"])
        fake = {"ok": True, "summary": "## 1. 问题结果\n2 月最高",
                "code": "RESULT = 1", "result": 150, "chart": None,
                "rounds": 1, "sheets": [], "trace": {}}
        with patch("knowlens.platform.api_ops.pf_excel.ask",
                   return_value=fake):
            r = self.c.post("/api/platform/excel/ask", headers=ADMIN,
                            json={"file_id": fid, "question": "哪个月最高？"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("2 月最高", r.text)
        self.c.delete(f"/api/platform/files/{fid}", headers=ADMIN)

    def test_run_level_skills_are_injected(self):
        skill = self.c.post("/api/platform/skills", headers=ADMIN, json={
            "name": "临时叠加技能", "kind": "prompt",
            "content": "SPECIAL-OVERRIDE-INSTRUCTION",
        }).json()
        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "叠加技能智能体"}).json()
        events = sse_events(self.c.post(
            f"/api/platform/agents/{agent['id']}/run", headers=ADMIN,
            json={"message": "hi", "skill_ids": [skill["id"]]}).text)
        run_id = next(e["run_id"] for e in events if e["type"] == "run_start")
        detail = self.c.get(f"/api/platform/runs/{run_id}",
                            headers=ADMIN).json()
        self.assertIn("SPECIAL-OVERRIDE-INSTRUCTION",
                      detail["run"]["prompt"])
        self.c.delete(f"/api/platform/skills/{skill['id']}", headers=ADMIN)

    def test_knowledge_qa_skill_injection(self):
        from unittest.mock import patch
        from knowlens.platform import services
        sid = services.uid("sp_")
        db.x("INSERT INTO spaces(id,name,description,created_at) VALUES(?,?,?,?)",
             (sid, "QA技能空间", "", services.now()))
        skill = self.c.post("/api/platform/skills", headers=ADMIN, json={
            "name": "qa-skill", "kind": "prompt",
            "content": "QA-SPECIAL-INSTRUCTION",
        }).json()
        captured = {}

        def fake_answer(*args, **kwargs):
            captured.update(kwargs)
            return {"verdict": "陈述", "answer": "ok", "citations": []}

        with patch("knowlens.server.qa.answer", side_effect=fake_answer):
            r = self.c.post("/api/qa/stream", headers=ADMIN, json={
                "space_id": sid, "mode": "kb", "question": "hi",
                "library_ids": [], "tag_ids": [],
                "skill_ids": [skill["id"]],
            })
            self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("QA-SPECIAL-INSTRUCTION",
                      captured.get("extra_instructions", ""))
        self.c.delete(f"/api/platform/skills/{skill['id']}", headers=ADMIN)

    def test_external_runtime_status(self):
        r = self.c.get("/api/platform/runtimes", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIn("configured", body)
        self.assertIn("items", body)

    def test_shares_artifacts_and_versions(self):
        r = self.c.post("/api/platform/shares", headers=ADMIN, json={
            "kind": "snapshot", "title": "公开分享",
            "payload": {"messages": [{"role": "user", "content": "你好"}]},
            "password": "s3cret", "days": 3,
        })
        self.assertEqual(r.status_code, 200, r.text)
        token = r.json()["token"]
        self.assertTrue(r.json()["protected"])
        blocked = self.c.get(f"/api/platform/share/{token}")
        self.assertEqual(blocked.status_code, 401)
        public = self.c.get(f"/api/platform/share/{token}",
                            headers={"X-Share-Password": "s3cret"})
        self.assertEqual(public.status_code, 200, public.text)
        self.assertEqual(public.json()["title"], "公开分享")
        self.assertEqual(public.json()["payload"]["messages"][0]["content"], "你好")
        self.assertGreaterEqual(public.json()["views"], 1)
        self.assertEqual(self.c.get("/api/platform/shares",
                                    headers=ADMIN).status_code, 200)
        self.c.delete(f"/api/platform/shares/{r.json()['id']}", headers=ADMIN)
        self.assertEqual(self.c.get(f"/api/platform/share/{token}").status_code,
                         404)

        from knowlens.platform import services
        aid = services.uid("ar_")
        db.x("INSERT INTO pf_artifacts(id,run_id,name,kind,path,bytes,"
             "created_at) VALUES(?,?,?,?,?,?,?)",
             (aid, "", "示例产物", "markdown", "", 12, services.now()))
        meta = self.c.get(f"/api/platform/artifacts/{aid}", headers=ADMIN)
        self.assertEqual(meta.status_code, 200, meta.text)
        self.assertEqual(meta.json()["name"], "示例产物")

        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "版本智能体",
                                  "system_prompt": "v1"}).json()
        self.c.post(f"/api/platform/agents/{agent['id']}/transition",
                    headers=ADMIN, json={"action": "submit"})
        self.c.post(f"/api/platform/agents/{agent['id']}/transition",
                    headers=ADMIN, json={"action": "approve"})
        ver = self.c.get(f"/api/platform/agents/{agent['id']}/versions/1",
                         headers=ADMIN)
        self.assertEqual(ver.status_code, 200, ver.text)
        self.assertEqual(ver.json()["snapshot"]["system_prompt"], "v1")

    def test_design_draft_api(self):
        from unittest.mock import patch
        fake = {"ok": True, "kind": "workflow", "summary": "ok",
                "questions": [], "draft": {"name": "AI", "nodes": []}}
        with patch("knowlens.platform.api_catalog.designer.draft",
                   return_value=fake):
            r = self.c.post("/api/platform/design/draft", headers=ADMIN,
                            json={"kind": "workflow", "prompt": "做一个流程"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])

    def test_design_chat_api(self):
        from unittest.mock import patch
        fake = {"ok": True, "reply": "ok", "changes": ["x"],
                "ready": True, "draft": {"name": "AI", "nodes": []}}
        with patch("knowlens.platform.api_catalog.designer.chat",
                   return_value=fake):
            r = self.c.post("/api/platform/design/chat", headers=ADMIN,
                            json={"kind": "workflow",
                                  "messages": [{"role": "user", "content": "建流程"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["reply"], "ok")

    def test_skill_file_viewer(self):
        import os
        from knowlens import config
        from knowlens.platform import services
        sid = services.uid("sk_")
        folder = os.path.join(config.DATA, "skills", sid)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "notes.txt"), "w", encoding="utf-8") as fh:
            fh.write("hello skill file")
        db.x("INSERT INTO pf_skills(id,name,kind,package_dir,created_at,updated_at)"
             " VALUES(?,?,?,?,?,?)",
             (sid, "file-skill", "prompt", folder, services.now(), services.now()))
        r = self.c.get(f"/api/platform/skills/{sid}/file",
                       headers=ADMIN, params={"path": "notes.txt"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["content"], "hello skill file")
        bad = self.c.get(f"/api/platform/skills/{sid}/file", headers=ADMIN,
                         params={"path": "../x"})
        self.assertEqual(bad.status_code, 404)

    def test_kb2_api_lifecycle(self):
        import time
        r = self.c.post("/api/kb2/bases", headers=ADMIN,
                        json={"name": "接口分块库", "chunk_size": 128,
                              "chunk_overlap": 16})
        self.assertEqual(r.status_code, 200, r.text)
        bid = r.json()["id"]
        self.assertTrue(self.c.get("/api/kb2/bases", headers=ADMIN)
                        .json()["items"])
        up = self.c.post(
            f"/api/kb2/bases/{bid}/upload", headers=ADMIN,
            files={"files": ("制度.txt",
                             "差旅报销制度\n\n员工住宿标准为每晚五百元。\n\n"
                             "超标部分需部门总监审批。".encode("utf-8"),
                             "text/plain")})
        self.assertEqual(up.status_code, 200, up.text)
        kid = up.json()["items"][0]["id"]
        for _ in range(100):
            docs = self.c.get(f"/api/kb2/bases/{bid}/documents",
                              headers=ADMIN).json()["items"]
            if docs[0]["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        self.assertEqual(docs[0]["status"], "ready", docs)
        hits = self.c.post(f"/api/kb2/bases/{bid}/search", headers=ADMIN,
                           json={"query": "住宿标准", "top_k": 5}).json()["items"]
        self.assertTrue(hits)
        self.assertIn("五百元", hits[0]["content"])
        chunks = self.c.get(f"/api/kb2/documents/{kid}/chunks",
                            headers=ADMIN).json()["items"]
        self.assertTrue(chunks)
        del_doc = self.c.delete(f"/api/kb2/documents/{kid}", headers=ADMIN)
        self.assertEqual(del_doc.status_code, 200)
        del_base = self.c.delete(f"/api/kb2/bases/{bid}", headers=ADMIN)
        self.assertEqual(del_base.status_code, 200)
        self.assertEqual(self.c.get(f"/api/kb2/bases/{bid}",
                                    headers=ADMIN).status_code, 404)

    def test_kb2_governance(self):
        bid = self.c.post("/api/kb2/bases", headers=ADMIN,
                          json={"name": "治理库"}).json()["id"]
        payload = ("差旅制度\n\n住宿标准为每晚五百元。".encode("utf-8"))
        up = self.c.post(f"/api/kb2/bases/{bid}/upload", headers=ADMIN,
                         files={"files": ("g.txt", payload, "text/plain")})
        kid = up.json()["items"][0]["id"]
        for _ in range(100):
            docs = self.c.get(f"/api/kb2/bases/{bid}/documents",
                              headers=ADMIN).json()["items"]
            if docs[0]["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        self.assertTrue(docs[0]["enabled"])
        # duplicate content is rejected with a readable reason
        dup = self.c.post(f"/api/kb2/bases/{bid}/upload", headers=ADMIN,
                          files={"files": ("g.txt", payload, "text/plain")})
        self.assertIn("已存在", dup.json()["items"][0]["error"])
        # disable → no hits; re-enable with tags
        off = self.c.patch(f"/api/kb2/documents/{kid}", headers=ADMIN,
                           json={"enabled": False, "tags": ["制度"]})
        self.assertFalse(off.json()["enabled"])
        self.assertEqual(off.json()["tags"], ["制度"])
        hits = self.c.post(f"/api/kb2/bases/{bid}/search", headers=ADMIN,
                           json={"query": "住宿标准"}).json()["items"]
        self.assertEqual(hits, [])
        self.c.patch(f"/api/kb2/documents/{kid}", headers=ADMIN,
                     json={"enabled": True})
        hits = self.c.post(f"/api/kb2/bases/{bid}/search", headers=ADMIN,
                           json={"query": "住宿标准"}).json()["items"]
        self.assertTrue(hits)
        # chunk toggle
        cid = hits[0]["chunk_id"]
        self.c.post(f"/api/kb2/chunks/{cid}/toggle", headers=ADMIN,
                    json={"enabled": False})
        self.assertEqual(self.c.post(f"/api/kb2/bases/{bid}/search",
                                     headers=ADMIN,
                                     json={"query": "住宿标准"}).json()["items"],
                         [])
        # base settings + reindex
        renamed = self.c.patch(f"/api/kb2/bases/{bid}", headers=ADMIN,
                               json={"name": "治理库2", "chunk_size": 64})
        self.assertEqual(renamed.json()["name"], "治理库2")
        self.assertEqual(renamed.json()["chunk_size"], 64)
        re_ = self.c.post(f"/api/kb2/documents/{kid}/reindex", headers=ADMIN)
        self.assertEqual(re_.status_code, 200, re_.text)
        for _ in range(100):
            docs = self.c.get(f"/api/kb2/bases/{bid}/documents",
                              headers=ADMIN).json()["items"]
            if docs[0]["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        self.assertEqual(docs[0]["status"], "ready", docs)
        self.c.delete(f"/api/kb2/bases/{bid}", headers=ADMIN)

    def test_kb2_versions_and_validity(self):
        bid = self.c.post("/api/kb2/bases", headers=ADMIN,
                          json={"name": "版本库"}).json()["id"]
        up = self.c.post(f"/api/kb2/bases/{bid}/upload", headers=ADMIN,
                         files={"files": ("v.txt", "旧版本口径。".encode(),
                                          "text/plain")})
        kid = up.json()["items"][0]["id"]
        for _ in range(100):
            docs = self.c.get(f"/api/kb2/bases/{bid}/documents",
                              headers=ADMIN).json()["items"]
            if docs[0]["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        newer = self.c.post(f"/api/kb2/documents/{kid}/version", headers=ADMIN,
                            files={"file": ("v.txt", "新版本口径。".encode(),
                                            "text/plain")})
        self.assertEqual(newer.status_code, 200, newer.text)
        self.assertEqual(newer.json()["version"], 2)
        for _ in range(100):
            docs = self.c.get(f"/api/kb2/bases/{bid}/documents",
                              headers=ADMIN).json()["items"]
            if docs[0]["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        versions = self.c.get(f"/api/kb2/documents/{kid}/versions",
                              headers=ADMIN).json()["items"]
        self.assertEqual(len(versions), 1)
        rolled = self.c.post(f"/api/kb2/documents/{kid}/rollback/1",
                             headers=ADMIN)
        self.assertEqual(rolled.status_code, 200, rolled.text)
        self.assertEqual(rolled.json()["version"], 3)
        # validity window blocks retrieval outside the range
        patched = self.c.patch(f"/api/kb2/documents/{kid}", headers=ADMIN,
                               json={"valid_from": "2000-01-01",
                                     "valid_to": "2000-12-31"})
        self.assertEqual(patched.json()["valid_to"], "2000-12-31")
        hits = self.c.post(f"/api/kb2/bases/{bid}/search", headers=ADMIN,
                           json={"query": "版本口径"}).json()["items"]
        self.assertEqual(hits, [])
        self.c.delete(f"/api/kb2/bases/{bid}", headers=ADMIN)

    def test_kb2_requires_editor_and_valid_name(self):
        r = self.c.post("/api/kb2/bases", headers=VIEWER, json={"name": "x"})
        self.assertEqual(r.status_code, 403)
        r = self.c.post("/api/kb2/bases", headers=ADMIN, json={"name": " "})
        self.assertEqual(r.status_code, 400)

    def _make_kb(self, name, text):
        bid = self.c.post("/api/kb2/bases", headers=ADMIN,
                          json={"name": name}).json()["id"]
        up = self.c.post(f"/api/kb2/bases/{bid}/upload", headers=ADMIN,
                         files={"files": ("制度.md", text.encode("utf-8"),
                                          "text/markdown")})
        kid = up.json()["items"][0]["id"]
        for _ in range(100):
            docs = self.c.get(f"/api/kb2/bases/{bid}/documents",
                              headers=ADMIN).json()["items"]
            if docs[0]["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        self.assertEqual(docs[0]["status"], "ready", docs)
        return bid, kid

    def test_kb_attaches_to_agent_team_workflow(self):
        import io
        bid, _ = self._make_kb("挂载库", "住宿标准为每晚五百元。")
        agent = self.c.post("/api/platform/agents", headers=ADMIN,
                            json={"name": "挂载智能体",
                                  "kb_ids": [bid]}).json()
        self.assertEqual(agent["kb_ids"], [bid])
        patched = self.c.patch(f"/api/platform/agents/{agent['id']}",
                               headers=ADMIN, json={"kb_ids": []}).json()
        self.assertEqual(patched["kb_ids"], [])
        self.c.patch(f"/api/platform/agents/{agent['id']}", headers=ADMIN,
                     json={"kb_ids": [bid]})

        run = self.c.post(f"/api/platform/agents/{agent['id']}/run",
                          headers=ADMIN, json={"message": "住宿标准是多少"})
        self.assertEqual(run.status_code, 200, run.text)
        self.assertIn("住宿标准", run.text)

        team = self.c.post("/api/platform/teams", headers=ADMIN,
                           json={"name": "挂载团队", "kb_ids": [bid],
                                 "members": [{"agent_id": agent["id"],
                                              "role": "成员"}]}).json()
        self.assertEqual(team["kb_ids"], [bid])
        wf = self.c.post("/api/platform/workflows", headers=ADMIN, json={
            "name": "挂载流程", "kb_ids": [bid],
            "nodes": [
                {"id": "start", "type": "start", "next": "k"},
                {"id": "k", "type": "knowledge", "label": "检索",
                 "config": {"top_k": 3}, "next": "end"},
                {"id": "end", "type": "end"},
            ]}).json()
        self.assertEqual(wf["kb_ids"], [bid])
        run_wf = self.c.post(f"/api/platform/workflows/{wf['id']}/run",
                             headers=ADMIN, json={"input": "住宿标准"})
        self.assertEqual(run_wf.status_code, 200, run_wf.text)
        self.assertIn("五百元", run_wf.text)

    def test_excel_with_attached_kb_mixes_sources(self):
        import pandas as pd
        bid, _ = self._make_kb("问数口径库", "住宿标准为每晚五百元，超标需审批。")
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            pd.DataFrame({"月份": ["1月"], "销售额": [100]}).to_excel(
                writer, sheet_name="销售", index=False)
        buf.seek(0)
        up = self.c.post("/api/platform/excel/upload", headers=ADMIN,
                         files={"files": ("sales.xlsx", buf.read(),
                                          "application/vnd.openxmlformats-"
                                          "officedocument.spreadsheetml.sheet")})
        file_id = up.json()["items"][0]["id"]
        r = self.c.post("/api/platform/excel/ask", headers=ADMIN, json={
            "file_id": file_id, "question": "住宿标准是多少",
            "kb_ids": [bid]})
        self.assertEqual(r.status_code, 200, r.text)
        events = sse_events(r.text)
        result = next((e for e in events if e.get("type") == "result"), None)
        self.assertIsNotNone(result, events)
        # 表格无法回答时，自适应回落到知识库并带出引用
        self.assertEqual(result.get("mode"), "kb")
        self.assertTrue(result.get("citations"))
        self.assertIn("五百元", result.get("citations")[0]["excerpt"])

    def test_unknown_user_rejected(self):
        r = self.c.get("/api/platform/agents", headers={"X-User-Id": "nobody"})
        self.assertEqual(r.status_code, 401)


if __name__ == "__main__":
    unittest.main()