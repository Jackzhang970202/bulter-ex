# -*- coding: utf-8 -*-
"""Task comments: create, list, permission and delete."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-cmt-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.orchestrator import schema as orch_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


class CommentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        orch_schema.init()
        cls.client = TestClient(app)
        db.x("DELETE FROM orch_comments WHERE ticket_id='tk_cmt'")
        db.x("DELETE FROM orch_tickets WHERE id='tk_cmt'")
        db.x("INSERT INTO orch_tickets(id,title,goal,tenant_id,user_id,status,"
             "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
             ("tk_cmt", "评论测试", "目标", "t_default", "u_admin", "todo",
              "2026-01-01 00:00:00", "2026-01-01 00:00:00"))
        db.x("INSERT OR REPLACE INTO pf_users(id,name,role,email,active,"
             "created_at) VALUES(?,?,?,?,?,?)",
             ("u_li", "李四", "editor", "li@example.com", 1,
              "2026-01-01 00:00:00"))
        db.x("DELETE FROM orch_notifications WHERE user_id='u_li'")

    @classmethod
    def tearDownClass(cls):
        db.x("DELETE FROM orch_notifications WHERE user_id='u_li'")
        db.x("DELETE FROM pf_users WHERE id='u_li'")

    def test_01_create_and_list(self):
        r = self.client.post("/api/orchestrator/tickets/tk_cmt/comments",
                             headers=ADMIN, json={"body": "第一条评论"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["author"])
        r = self.client.get("/api/orchestrator/tickets/tk_cmt/comments",
                            headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(r.json()["items"]), 1)

    def test_02_validation(self):
        r = self.client.post("/api/orchestrator/tickets/tk_cmt/comments",
                             headers=ADMIN, json={"body": "  "})
        self.assertEqual(r.status_code, 400, r.text)
        r = self.client.post("/api/orchestrator/tickets/tk_cmt/comments",
                             headers=ADMIN, json={"body": "x" * 5001})
        self.assertEqual(r.status_code, 400, r.text)

    def test_03_delete(self):
        own = self.client.post("/api/orchestrator/tickets/tk_cmt/comments",
                               headers=ADMIN, json={"body": "我的"}).json()
        db.x("INSERT INTO orch_comments(id,ticket_id,tenant_id,user_id,author,"
             "body,created_at) VALUES(?,?,?,?,?,?,?)",
             ("cm_foreign", "tk_cmt", "t_default", "u_other", "别人",
              "别人的评论", "2026-01-01 00:00:01"))
        # Administrators may moderate any comment on the task.
        admin_delete = self.client.delete(
            "/api/orchestrator/tickets/tk_cmt/comments/cm_foreign",
            headers=ADMIN)
        self.assertEqual(admin_delete.status_code, 200, admin_delete.text)
        ok = self.client.delete(
            f"/api/orchestrator/tickets/tk_cmt/comments/{own['id']}",
            headers=ADMIN)
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_04_missing_ticket(self):
        r = self.client.get("/api/orchestrator/tickets/tk_missing/comments",
                            headers=ADMIN)
        self.assertEqual(r.status_code, 404, r.text)

    def test_05_share_lifecycle(self):
        created = self.client.post(
            "/api/orchestrator/tickets/tk_cmt/shares", headers=ADMIN,
            json={"days": 3})
        self.assertEqual(created.status_code, 200, created.text)
        data = created.json()
        self.assertTrue(data["token"])
        public = self.client.get(
            "/api/orchestrator/share/" + data["token"])
        self.assertEqual(public.status_code, 200, public.text)
        self.assertEqual(public.json()["ticket"]["id"], "tk_cmt")
        revoked = self.client.delete(
            f"/api/orchestrator/tickets/tk_cmt/shares/{data['id']}",
            headers=ADMIN)
        self.assertEqual(revoked.status_code, 200, revoked.text)
        gone = self.client.get("/api/orchestrator/share/" + data["token"])
        self.assertEqual(gone.status_code, 404, gone.text)

    def test_06_share_expiry(self):
        created = self.client.post(
            "/api/orchestrator/tickets/tk_cmt/shares", headers=ADMIN,
            json={"days": 1}).json()
        db.x("UPDATE orch_shares SET expires_at='2000-01-01 00:00:00' "
             "WHERE id=?", (created["id"],))
        r = self.client.get("/api/orchestrator/share/" + created["token"])
        self.assertEqual(r.status_code, 410, r.text)

    def test_09_mentions(self):
        self.client.post("/api/orchestrator/tickets/tk_cmt/comments",
                         headers=ADMIN, json={"body": "@李四 请看这条"})
        li = {"X-User-Id": "u_li"}
        r = self.client.get("/api/orchestrator/notifications?unread=1",
                            headers=li)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["unread"], 1)
        self.assertIn("李四", r.json()["items"][0]["body"])
        note = r.json()["items"][0]
        read = self.client.post(
            f"/api/orchestrator/notifications/{note['id']}/read", headers=li)
        self.assertEqual(read.status_code, 200, read.text)
        r = self.client.get("/api/orchestrator/notifications?unread=1",
                            headers=li)
        self.assertEqual(r.json()["unread"], 0)

    def test_08_share_password(self):
        created = self.client.post(
            "/api/orchestrator/tickets/tk_cmt/shares", headers=ADMIN,
            json={"days": 1, "password": "s3cret-pass"}).json()
        self.assertTrue(created["password_required"])
        url = "/api/orchestrator/share/" + created["token"]
        self.assertEqual(self.client.get(url).status_code, 401)
        wrong = self.client.get(url + "?password=nope")
        self.assertEqual(wrong.status_code, 403, wrong.text)
        ok = self.client.get(url + "?password=s3cret-pass")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["ticket"]["id"], "tk_cmt")

    def test_07_presence(self):
        self.client.post("/api/orchestrator/tickets/tk_cmt/presence",
                         headers=ADMIN)
        r = self.client.get("/api/orchestrator/tickets/tk_cmt/presence",
                            headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(any(item["user_id"] == "u_admin"
                            for item in r.json()["users"]))


if __name__ == "__main__":
    unittest.main()