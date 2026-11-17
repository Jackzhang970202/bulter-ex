# -*- coding: utf-8 -*-
"""SCIM 2.0 user provisioning."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-scim-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.accounts import schema as accounts_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

TOKEN = "scim-secret"
AUTH = {"Authorization": "Bearer " + TOKEN}


class ScimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        accounts_schema.init()
        cls.client = TestClient(app)
        os.environ["KNOWLENS_SCIM_TOKEN"] = TOKEN
        db.x("DELETE FROM pf_users WHERE email='scim@example.com'")

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("KNOWLENS_SCIM_TOKEN", None)
        rows = db.q("SELECT id FROM pf_users WHERE email='scim@example.com'")
        for row in rows:
            db.x("DELETE FROM auth_memberships WHERE user_id=?", (row["id"],))
            db.x("DELETE FROM pf_users WHERE id=?", (row["id"],))

    def test_01_auth_required(self):
        self.assertEqual(self.client.get("/scim/v2/Users").status_code, 401)
        self.assertEqual(self.client.get(
            "/scim/v2/Users", headers={"Authorization": "Bearer nope"}
        ).status_code, 401)

    def test_02_create_and_filter(self):
        created = self.client.post("/scim/v2/Users", headers=AUTH, json={
            "userName": "scim@example.com",
            "name": {"formatted": "SCIM 用户"},
            "active": True,
            "groups": [{"display": "admins"}]})
        self.assertEqual(created.status_code, 200, created.text)
        body = created.json()
        self.assertEqual(body["userName"], "scim@example.com")
        self.assertEqual(body["groups"][0]["display"], "admin")
        listed = self.client.get(
            '/scim/v2/Users?filter=userName eq "scim@example.com"',
            headers=AUTH)
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual(listed.json()["totalResults"], 1)
        self.assertEqual(listed.json()["Resources"][0]["id"], body["id"])
        config = self.client.get("/scim/v2/ServiceProviderConfig",
                                 headers=AUTH)
        self.assertEqual(config.status_code, 200, config.text)

    def test_03_patch_and_delete(self):
        created = self.client.post("/scim/v2/Users", headers=AUTH, json={
            "userName": "scim@example.com", "active": True}).json()
        patched = self.client.patch(
            "/scim/v2/Users/" + created["id"], headers=AUTH,
            json={"Operations": [{"op": "replace", "path": "active",
                                  "value": False}]})
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertFalse(patched.json()["active"])
        deleted = self.client.delete("/scim/v2/Users/" + created["id"],
                                     headers=AUTH)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        row = db.one("SELECT * FROM pf_users WHERE id=?", (created["id"],))
        self.assertEqual(row["active"], 0)


if __name__ == "__main__":
    unittest.main()