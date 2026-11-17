# -*- coding: utf-8 -*-
"""Local accounts, sessions, API keys and enforcement."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-auth-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.accounts import schema as accounts_schema  # noqa: E402
from knowlens.accounts import service as accounts_service  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.office import schema as office_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        office_schema.init()
        accounts_schema.init()
        os.environ["KNOWLENS_AUTH_MODE"] = "enforced"
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        # Do not leak an enforced password into other test modules.
        os.environ["KNOWLENS_AUTH_MODE"] = "legacy"
        db.x("UPDATE pf_users SET password_hash='' WHERE id='u_admin'")
        db.x("DELETE FROM auth_sessions")
        db.x("DELETE FROM auth_api_keys")
        db.x("DELETE FROM auth_attempts")

    def test_01_setup_and_login(self):
        r = self.client.get("/api/auth/status")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["setup_required"])
        r = self.client.post("/api/auth/setup", json={
            "email": "owner@example.com", "password": "correct-horse-battery",
            "name": "Owner"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        me = self.client.get("/api/auth/me")
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["user"]["role"], "owner")
        self.assertEqual(me.json()["tenant"], "t_default")

    def test_02_logout_and_login_required(self):
        self.client.post("/api/auth/logout")
        r = self.client.get("/api/auth/me")
        self.assertEqual(r.status_code, 401)
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": "wrong-password"})
        self.assertEqual(r.status_code, 401)
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com",
            "password": "correct-horse-battery"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        # Legacy header must not work when auth is enforced.
        anon = TestClient(app)
        r = anon.get("/api/orchestrator/tickets", headers=ADMIN)
        self.assertEqual(r.status_code, 401, r.text)

    def test_03_api_key(self):
        self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com",
            "password": "correct-horse-battery"})
        r = self.client.post("/api/auth/api-keys", json={"name": "ci"})
        self.assertEqual(r.status_code, 200, r.text)
        key = r.json()["key"]
        other = TestClient(app)
        r = other.get("/api/auth/me", headers={"X-API-Key": key})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["user"]["id"], "u_admin")

    def test_05_login_lockout(self):
        for _ in range(5):
            self.client.post("/api/auth/login", json={
                "identifier": "owner@example.com", "password": "bad"})
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com",
            "password": "new-correct-horse-battery"})
        self.assertEqual(r.status_code, 429, r.text)
        db.x("DELETE FROM auth_attempts")

    def test_04_change_password_revokes_sessions(self):
        self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com",
            "password": "correct-horse-battery"})
        r = self.client.post("/api/auth/password", json={
            "old_password": "correct-horse-battery",
            "new_password": "new-correct-horse-battery"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com",
            "password": "new-correct-horse-battery"})
        self.assertEqual(r.status_code, 200, r.text)

    def test_06_mfa(self):
        password = "new-correct-horse-battery"
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        setup = self.client.post("/api/auth/mfa/setup")
        self.assertEqual(setup.status_code, 200, setup.text)
        secret = setup.json()["secret"]
        self.assertIn("otpauth://totp/", setup.json()["otpauth"])
        me = self.client.get("/api/auth/me").json()
        self.assertNotIn("mfa_secret", me["user"])
        code = accounts_service._totp(secret)
        enabled = self.client.post("/api/auth/mfa/enable",
                                   json={"code": code})
        self.assertEqual(enabled.status_code, 200, enabled.text)
        self.client.post("/api/auth/logout")

        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": password})
        self.assertEqual(r.status_code, 401, r.text)
        self.assertIn("MFA_REQUIRED", r.json()["detail"])
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": password,
            "code": "000000"})
        self.assertEqual(r.status_code, 401, r.text)
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": password,
            "code": accounts_service._totp(secret)})
        self.assertEqual(r.status_code, 200, r.text)

        disabled = self.client.post("/api/auth/mfa/disable", json={
            "password": password, "code": accounts_service._totp(secret)})
        self.assertEqual(disabled.status_code, 200, disabled.text)
        self.assertFalse(disabled.json()["enabled"])


    def test_07_tenants(self):
        listing = self.client.get("/api/auth/tenants")
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertTrue(any(item["id"] == "t_default"
                            for item in listing.json()["items"]))
        created = self.client.post("/api/auth/tenants",
                                   json={"name": "交付空间"})
        self.assertEqual(created.status_code, 200, created.text)
        tenant_id = created.json()["id"]
        try:
            invited = self.client.post(
                f"/api/auth/tenants/{tenant_id}/members",
                json={"email": "member@example.com", "role": "viewer"})
            self.assertEqual(invited.status_code, 200, invited.text)
            member_id = invited.json()["user_id"]
            members = self.client.get(
                f"/api/auth/tenants/{tenant_id}/members")
            self.assertEqual(members.status_code, 200, members.text)
            self.assertEqual(len(members.json()["items"]), 2)
            changed = self.client.patch(
                f"/api/auth/tenants/{tenant_id}/members/{member_id}",
                json={"role": "editor"})
            self.assertEqual(changed.status_code, 200, changed.text)
            self.assertEqual(changed.json()["role"], "editor")
            transferred = self.client.post(
                f"/api/auth/tenants/{tenant_id}/transfer",
                json={"user_id": member_id})
            self.assertEqual(transferred.status_code, 200, transferred.text)
            blocked = self.client.delete(
                f"/api/auth/tenants/{tenant_id}/members/{member_id}")
            self.assertEqual(blocked.status_code, 400, blocked.text)
        finally:
            db.x("DELETE FROM auth_memberships WHERE tenant_id=?",
                 (tenant_id,))
            db.x("DELETE FROM auth_tenants WHERE id=?", (tenant_id,))
            db.x("DELETE FROM pf_users WHERE email='member@example.com'")

    def test_08_sessions(self):
        password = "new-correct-horse-battery"
        r = self.client.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        other = TestClient(app)
        r = other.post("/api/auth/login", json={
            "identifier": "owner@example.com", "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        listed = self.client.get("/api/auth/sessions")
        self.assertEqual(listed.status_code, 200, listed.text)
        items = listed.json()["items"]
        self.assertGreaterEqual(len(items), 2)
        self.assertTrue(any(item["current"] for item in items))
        revoked_any = False
        for item in items:
            if item["current"]:
                continue
            revoked = self.client.delete("/api/auth/sessions/" + item["id"])
            self.assertEqual(revoked.status_code, 200, revoked.text)
            revoked_any = True
        self.assertTrue(revoked_any)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

if __name__ == "__main__":
    unittest.main()