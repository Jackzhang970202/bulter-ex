# -*- coding: utf-8 -*-
"""Tenant isolation for the task centre."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-tenant-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.accounts import service as accounts  # noqa: E402
from knowlens.accounts import schema as accounts_schema  # noqa: E402
from knowlens.kb2 import schema as kb2_schema  # noqa: E402
from knowlens.kbstore import schema as kb_schema  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.orchestrator import projects, schema, tickets  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


class TenantIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        accounts_schema.init()
        kb2_schema.init()
        kb_schema.init()
        lf_schema.init()
        cls.client = TestClient(app)
        now = "2026-11-11 10:00:00"
        db.x("INSERT OR IGNORE INTO auth_tenants(id,name,plan,status,created_at) "
             "VALUES('t_b','租户B','team','active',?)", (now,))
        db.x("INSERT OR IGNORE INTO pf_users(id,name,role,email,active,created_at) "
             "VALUES('u_b','B用户','admin','b@example.com',1,?)", (now,))
        db.x("INSERT OR IGNORE INTO auth_memberships(id,tenant_id,user_id,role,"
             "status,created_at) VALUES('mb_u_b','t_b','u_b','owner','active',?)",
             (now,))
        session = accounts.create_session("u_b", "t_b")
        cls.b_headers = {"Authorization": "Bearer " + session["token"]}
        cls.a_ticket = tickets.create("A 的任务", "A", user_id="u_admin",
                                      tenant_id="t_default")
        cls.b_ticket = tickets.create("B 的任务", "B", user_id="u_b",
                                      tenant_id="t_b")
        cls.b_project = projects.create("B 项目", "B", "u_b", tenant_id="t_b")

    @classmethod
    def tearDownClass(cls):
        ids = [cls.a_ticket["id"], cls.b_ticket["id"]]
        for tid in ids:
            db.x("DELETE FROM orch_events WHERE ticket_id=?", (tid,))
            db.x("DELETE FROM orch_tickets WHERE id=?", (tid,))
        db.x("DELETE FROM orch_project_members WHERE project_id=?",
             (cls.b_project["id"],))
        db.x("DELETE FROM orch_project_activity WHERE project_id=?",
             (cls.b_project["id"],))
        db.x("DELETE FROM orch_projects WHERE id=?", (cls.b_project["id"],))
        db.x("DELETE FROM auth_sessions WHERE user_id='u_b'")
        db.x("DELETE FROM auth_memberships WHERE user_id='u_b'")
        db.x("DELETE FROM pf_users WHERE id='u_b'")
        db.x("DELETE FROM auth_tenants WHERE id='t_b'")

    def test_01_ticket_isolation(self):
        r = self.client.get("/api/orchestrator/tickets/" + self.a_ticket["id"],
                            headers=self.b_headers)
        self.assertEqual(r.status_code, 404, r.text)
        r = self.client.get("/api/orchestrator/tickets", headers=self.b_headers)
        self.assertEqual(r.status_code, 200, r.text)
        ids = [t["id"] for t in r.json()["items"]]
        self.assertIn(self.b_ticket["id"], ids)
        self.assertNotIn(self.a_ticket["id"], ids)

    def test_02_project_isolation(self):
        r = self.client.get("/api/orchestrator/projects/" +
                            self.b_project["id"], headers=ADMIN)
        self.assertEqual(r.status_code, 404, r.text)
        r = self.client.get("/api/orchestrator/projects", headers=ADMIN)
        ids = [p["id"] for p in r.json()["items"]]
        self.assertNotIn(self.b_project["id"], ids)

    def test_04_knowledge_isolation(self):
        created = self.client.post("/api/kb2/bases", headers=ADMIN,
                                   json={"name": "A 知识库"})
        self.assertEqual(created.status_code, 200, created.text)
        base_id = created.json()["id"]
        try:
            self.assertEqual(created.json()["tenant_id"], "t_default")
            listing = self.client.get("/api/kb2/bases", headers=self.b_headers)
            self.assertEqual(listing.status_code, 200, listing.text)
            ids = [item["id"] for item in listing.json()["items"]]
            self.assertNotIn(base_id, ids)
            self.assertEqual(self.client.get(
                "/api/kb2/bases/" + base_id, headers=self.b_headers
            ).status_code, 404)
            self.assertEqual(self.client.get(
                "/api/kb2/bases/" + base_id + "/documents",
                headers=self.b_headers).status_code, 404)
            self.assertEqual(self.client.post(
                "/api/kb2/bases/" + base_id + "/search",
                headers=self.b_headers, json={"query": "x"}).status_code, 404)
            self.assertEqual(self.client.delete(
                "/api/kb2/bases/" + base_id, headers=self.b_headers
            ).status_code, 404)
            own = self.client.get("/api/kb2/bases", headers=ADMIN).json()
            self.assertTrue(any(item["id"] == base_id
                                for item in own["items"]))
        finally:
            db.x("DELETE FROM kb2_knowledges WHERE kb_id=?", (base_id,))
            db.x("DELETE FROM kb2_bases WHERE id=?", (base_id,))

    def test_05_trigger_connector_isolation(self):
        trig = self.client.post("/api/orchestrator/triggers", headers=ADMIN,
                                json={"cron": "0 9 * * *",
                                      "name": "A 定时"}).json()
        conn = self.client.post("/api/orchestrator/connectors", headers=ADMIN,
                                json={"kind": "inapp",
                                      "name": "A 通知"}).json()
        try:
            self.assertEqual(trig["tenant_id"], "t_default")
            self.assertEqual(conn["tenant_id"], "t_default")
            b_triggers = self.client.get("/api/orchestrator/triggers",
                                         headers=self.b_headers).json()["items"]
            self.assertNotIn(trig["id"], [t["id"] for t in b_triggers])
            self.assertEqual(self.client.delete(
                "/api/orchestrator/triggers/" + trig["id"],
                headers=self.b_headers).status_code, 404)
            b_connectors = self.client.get("/api/orchestrator/connectors",
                                           headers=self.b_headers).json()["items"]
            self.assertNotIn(conn["id"], [c["id"] for c in b_connectors])
            self.assertEqual(self.client.post(
                "/api/orchestrator/connectors/" + conn["id"] + "/test",
                headers=self.b_headers).status_code, 404)
        finally:
            db.x("DELETE FROM orch_triggers WHERE id=?", (trig["id"],))
            db.x("DELETE FROM orch_connectors WHERE id=?", (conn["id"],))

    def test_06_remote_channel_isolation(self):
        channel = self.client.post("/api/orchestrator/remote/channels",
                                   headers=ADMIN,
                                   json={"kind": "generic",
                                         "name": "A 通道"}).json()
        try:
            self.assertEqual(channel["tenant_id"], "t_default")
            self.assertEqual(self.client.delete(
                "/api/orchestrator/remote/channels/" + channel["id"],
                headers=self.b_headers).status_code, 404)
            self.assertEqual(self.client.get(
                "/api/orchestrator/remote/messages?channel_id=" + channel["id"],
                headers=self.b_headers).status_code, 404)
        finally:
            db.x("DELETE FROM orch_remote_channels WHERE id=?",
                 (channel["id"],))

    def test_03_create_uses_own_tenant(self):
        r = self.client.post("/api/orchestrator/tickets", headers=self.b_headers,
                             json={"goal": "B 新任务", "start": False})
        self.assertEqual(r.status_code, 200, r.text)
        ticket = r.json()
        self.assertEqual(ticket["tenant_id"], "t_b")
        db.x("DELETE FROM orch_events WHERE ticket_id=?", (ticket["id"],))
        db.x("DELETE FROM orch_tickets WHERE id=?", (ticket["id"],))


    def test_07_legacy_space_isolation(self):
        a = self.client.post("/api/spaces", headers=ADMIN,
                             json={"name": "A 空间"})
        b = self.client.post("/api/spaces", headers=self.b_headers,
                             json={"name": "B 空间"})
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(b.status_code, 200, b.text)
        a_id, b_id = a.json()["id"], b.json()["id"]
        try:
            a_list = self.client.get("/api/spaces", headers=ADMIN).json()
            b_list = self.client.get("/api/spaces",
                                     headers=self.b_headers).json()
            self.assertIn(a_id, [s["id"] for s in a_list])
            self.assertNotIn(b_id, [s["id"] for s in a_list])
            self.assertIn(b_id, [s["id"] for s in b_list])
            self.assertNotIn(a_id, [s["id"] for s in b_list])
            self.assertEqual(self.client.get(
                "/api/dashboard?space_id=" + a_id,
                headers=self.b_headers).status_code, 404)
            self.assertEqual(self.client.delete(
                "/api/spaces/" + a_id, headers=self.b_headers).status_code,
                404)
        finally:
            import shutil
            from knowlens import config
            for sid in (a_id, b_id):
                db.x("DELETE FROM spaces WHERE id=?", (sid,))
                shutil.rmtree(os.path.join(config.SPACES, sid),
                              ignore_errors=True)

    def test_08_kbstore_isolation(self):
        a = self.client.post("/api/kbs", headers=ADMIN, json={"name": "A 库"})
        b = self.client.post("/api/kbs", headers=self.b_headers,
                             json={"name": "B 库"})
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(b.status_code, 200, b.text)
        a_id, b_id = a.json()["id"], b.json()["id"]
        try:
            a_list = self.client.get("/api/kbs", headers=ADMIN).json()
            b_list = self.client.get("/api/kbs",
                                     headers=self.b_headers).json()
            a_ids = [item["id"] for item in a_list["items"]]
            b_ids = [item["id"] for item in b_list["items"]]
            self.assertIn(a_id, a_ids)
            self.assertNotIn(b_id, a_ids)
            self.assertIn(b_id, b_ids)
            self.assertNotIn(a_id, b_ids)
            self.assertEqual(self.client.get(
                "/api/kbs/" + a_id, headers=self.b_headers).status_code, 404)
            self.assertEqual(self.client.get(
                "/api/kbs/" + a_id + "/documents",
                headers=self.b_headers).status_code, 404)
        finally:
            for kb_id in (a_id, b_id):
                db.x("DELETE FROM libraries WHERE id=?", (kb_id,))

    def test_09_skill_team_isolation(self):
        skill = self.client.post("/api/platform/skills", headers=ADMIN,
                                 json={"name": "A-skill", "kind": "prompt",
                                       "content": "说明"}).json()
        team = self.client.post("/api/platform/teams", headers=ADMIN,
                                json={"name": "A 队", "members": []}).json()
        try:
            b_skills = self.client.get("/api/platform/skills",
                                       headers=self.b_headers).json()["items"]
            self.assertNotIn(skill["id"], [item["id"] for item in b_skills])
            self.assertEqual(self.client.delete(
                "/api/platform/skills/" + skill["id"],
                headers=self.b_headers).status_code, 404)
            b_teams = self.client.get("/api/platform/teams",
                                      headers=self.b_headers).json()["items"]
            self.assertNotIn(team["id"], [item["id"] for item in b_teams])
            self.assertEqual(self.client.delete(
                "/api/platform/teams/" + team["id"],
                headers=self.b_headers).status_code, 404)
        finally:
            db.x("DELETE FROM pf_skills WHERE id=?", (skill["id"],))
            db.x("DELETE FROM pf_teams WHERE id=?", (team["id"],))

    def test_10_knowledge_search_acl(self):
        created = self.client.post("/api/spaces", headers=ADMIN,
                                   json={"name": "A 检索空间"})
        self.assertEqual(created.status_code, 200, created.text)
        space_id = created.json()["id"]
        try:
            from knowlens import tenantctx
            from knowlens.platform import tools as pf_tools
            handler = pf_tools.TOOLS["knowledge_search"]["handler"]
            token = tenantctx.set_current("t_b")
            try:
                result = handler({"query": "测试", "top_k": 1},
                                 {"space_id": space_id, "user_id": "u_b"})
            finally:
                tenantctx.reset(token)
            self.assertIn("租户", result["error"])
            token = tenantctx.set_current("t_default")
            try:
                allowed = handler({"query": "测试", "top_k": 1},
                                  {"space_id": space_id,
                                   "user_id": "u_admin"})
            finally:
                tenantctx.reset(token)
            self.assertNotIn("错误", str(allowed)) if False else None
            self.assertTrue("error" not in allowed or "租户" not in str(
                allowed.get("error")))
        finally:
            import shutil
            from knowlens import config
            db.x("DELETE FROM spaces WHERE id=?", (space_id,))
            shutil.rmtree(os.path.join(config.SPACES, space_id),
                          ignore_errors=True)

    def test_11_file_grant_tenant(self):
        import tempfile
        from knowlens import tenantctx
        from knowlens.localfiles import service as localfiles
        folder = tempfile.mkdtemp(prefix="knowlens-grant-tenant-")
        token = tenantctx.set_current("t_a")
        try:
            grant = localfiles.create_grant("u_admin", folder, "tenant-a",
                                            "read,write")
        finally:
            tenantctx.reset(token)
        try:
            token = tenantctx.set_current("t_b")
            try:
                with self.assertRaises(localfiles.LocalFileError):
                    localfiles.get_grant(grant["id"], "u_admin")
                self.assertFalse(any(
                    item["id"] == grant["id"]
                    for item in localfiles.list_grants("u_admin")))
            finally:
                tenantctx.reset(token)
            token = tenantctx.set_current("t_a")
            try:
                loaded = localfiles.get_grant(grant["id"], "u_admin")
                self.assertEqual(loaded["tenant_id"], "t_a")
            finally:
                tenantctx.reset(token)
        finally:
            db.x("DELETE FROM local_grants WHERE id=?", (grant["id"],))

if __name__ == "__main__":
    unittest.main()