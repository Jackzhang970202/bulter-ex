# -*- coding: utf-8 -*-
"""Optional PostgreSQL identity mirror (skipped without PG_* env)."""
import os
import sys
import tempfile
import unittest
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-pg-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db, pg  # noqa: E402
from knowlens.accounts import schema as accounts_schema  # noqa: E402
from knowlens.accounts import service as accounts  # noqa: E402
from knowlens.accounts import pg_sync  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402


class FakeRequest:
    def __init__(self, cookies, headers=None):
        self.cookies = cookies
        self.headers = headers or {}


class PgIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("KNOWLENS_PG_HOST"):
            raise unittest.SkipTest("KNOWLENS_PG_HOST not configured")
        os.environ["KNOWLENS_PG_SCHEMA"] = "askbi_test_" + uuid.uuid4().hex[:8]
        db.init()
        pf_schema.init()
        accounts_schema.init()
        pg.ensure_schema()

    @classmethod
    def tearDownClass(cls):
        try:
            with pg.connect() as conn:
                with conn.cursor() as cur:
                    cur.execute('DROP SCHEMA IF EXISTS "%s" CASCADE'
                                % pg.config()["schema"])
        except Exception:
            pass

    def test_01_sync_and_fallback(self):
        health = pg.health()
        self.assertTrue(health["enabled"], health)
        self.assertTrue(health["ok"], health)
        accounts.setup_admin("PG 管理员", "pgadmin@example.com",
                             "password-123456")
        session = accounts.create_session("u_admin", "t_default",
                                          device="pg-test")
        digest = accounts._token_hash(session["token"])
        mirrored = pg_sync.session_from_pg(digest)
        self.assertIsNotNone(mirrored)
        self.assertEqual(mirrored["user_id"], "u_admin")
        # Simulate a second node: local session is gone, PG still validates.
        db.x("DELETE FROM auth_sessions WHERE token_hash=?", (digest,))
        request = FakeRequest({accounts.SESSION_COOKIE: session["token"]})
        user = accounts.user_from_request(request)
        self.assertIsNotNone(user)
        self.assertEqual(user["id"], "u_admin")
        self.assertEqual(user["tenant_id"], "t_default")


if __name__ == "__main__":
    unittest.main()