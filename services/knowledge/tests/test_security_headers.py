# -*- coding: utf-8 -*-
"""Security headers and same-origin enforcement for state changes."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-hdr-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.orchestrator import schema as orch_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


class HeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        orch_schema.init()
        cls.client = TestClient(app)

    def test_01_headers(self):
        r = self.client.get("/api/status")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(r.headers["x-frame-options"], "DENY")
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
        self.assertEqual(r.headers["cache-control"], "no-store")

    def test_04_enforced_requires_session(self):
        os.environ["KNOWLENS_AUTH_MODE"] = "enforced"
        try:
            self.assertEqual(self.client.get("/api/spaces").status_code, 401)
            self.assertEqual(self.client.get("/api/kb2/bases").status_code,
                             401)
            self.assertEqual(self.client.get("/api/status").status_code, 200)
            self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
            share = self.client.get("/api/orchestrator/share/nope")
            self.assertNotEqual(share.status_code, 401)
        finally:
            os.environ["KNOWLENS_AUTH_MODE"] = "legacy"

    def test_05_welcome_page(self):
        r = self.client.get("/welcome")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("text/html", r.headers["content-type"])
        self.assertIn("创建本机管理员", r.text)

    def test_02_cross_origin_post_rejected(self):
        r = self.client.post("/api/auth/login", headers={
            "Origin": "https://evil.example"}, json={
            "identifier": "a@b.c", "password": "x"})
        self.assertEqual(r.status_code, 403, r.text)
        self.assertIn("CSRF", r.json()["detail"])

    def test_03_same_origin_post_allowed(self):
        r = self.client.post("/api/auth/login", headers={
            "Origin": "http://testserver"}, json={
            "identifier": "nobody@example.com", "password": "wrong-pass"})
        self.assertNotEqual(r.status_code, 403, r.text)


    def test_06_health_endpoints(self):
        health = self.client.get("/healthz")
        self.assertEqual(health.status_code, 200, health.text)
        ready = self.client.get("/readyz")
        self.assertEqual(ready.status_code, 200, ready.text)
        self.assertTrue(ready.json()["ok"])
        self.assertTrue(ready.json()["checks"]["database"])
        self.assertTrue(ready.json()["checks"]["data_dir"])

if __name__ == "__main__":
    unittest.main()