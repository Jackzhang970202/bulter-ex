# -*- coding: utf-8 -*-
"""OIDC authorization-code login against a fake identity provider."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-oidc-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.accounts import schema as accounts_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


class FakeIdp(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        body = json.dumps({"access_token": "token-1",
                           "token_type": "Bearer"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        body = json.dumps({"email": "sso@example.com", "name": "SSO 用户",
                           "groups": ["admins"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class OidcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        accounts_schema.init()
        cls.client = TestClient(app)
        cls.server = HTTPServer(("127.0.0.1", 0), FakeIdp)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        os.environ["KNOWLENS_OIDC_AUTH_URL"] = base + "/authorize"
        os.environ["KNOWLENS_OIDC_TOKEN_URL"] = base + "/token"
        os.environ["KNOWLENS_OIDC_USERINFO_URL"] = base + "/userinfo"
        os.environ["KNOWLENS_OIDC_CLIENT_ID"] = "knowlens"
        os.environ["KNOWLENS_OIDC_CLIENT_SECRET"] = "secret"
        os.environ["KNOWLENS_OIDC_ADMIN_GROUPS"] = "admins"
        os.environ["KNOWLENS_OIDC_REDIRECT_URI"] = (
            "http://127.0.0.1:8633/api/auth/oidc/callback")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        for key in ("AUTH_URL", "TOKEN_URL", "USERINFO_URL", "CLIENT_ID",
                    "CLIENT_SECRET", "ADMIN_GROUPS", "REDIRECT_URI"):
            os.environ.pop("KNOWLENS_OIDC_" + key, None)
        db.x("DELETE FROM auth_sessions WHERE user_id IN "
             "(SELECT id FROM pf_users WHERE email='sso@example.com')")
        db.x("DELETE FROM auth_memberships WHERE user_id IN "
             "(SELECT id FROM pf_users WHERE email='sso@example.com')")
        db.x("DELETE FROM pf_users WHERE email='sso@example.com'")

    def test_01_start_and_callback(self):
        status = self.client.get("/api/auth/oidc/status")
        self.assertTrue(status.json()["enabled"])
        started = self.client.get("/api/auth/oidc/start")
        self.assertEqual(started.status_code, 200, started.text)
        data = started.json()
        self.assertIn("state=", data["url"])
        state = data["state"]
        callback = self.client.get(
            "/api/auth/oidc/callback", params={"code": "abc", "state": state},
            follow_redirects=False)
        self.assertEqual(callback.status_code, 302, callback.text)
        self.assertIn("kl_session", callback.headers.get("set-cookie", ""))
        user = db.one("SELECT * FROM pf_users WHERE email='sso@example.com'")
        self.assertIsNotNone(user)
        membership = db.one(
            "SELECT * FROM auth_memberships WHERE user_id=? AND "
            "tenant_id='t_default'", (user["id"],))
        self.assertEqual(membership["role"], "owner")
        me = self.client.get("/api/auth/me")
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["user"]["email"], "sso@example.com")

    def test_02_bad_state(self):
        response = self.client.get(
            "/api/auth/oidc/callback", params={"code": "x", "state": "nope"},
            follow_redirects=False)
        self.assertEqual(response.status_code, 400, response.text)


if __name__ == "__main__":
    unittest.main()