# -*- coding: utf-8 -*-
"""Active-passive snapshot replication to PostgreSQL (skipped without PG)."""
import os
import sys
import tempfile
import unittest
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-ha-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db, pg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from knowlens.ops import ha  # noqa: E402
from knowlens.server import app  # noqa: E402
from knowlens.orchestrator import schema as orch_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402


class HaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("KNOWLENS_PG_HOST"):
            raise unittest.SkipTest("KNOWLENS_PG_HOST not configured")
        os.environ["KNOWLENS_PG_SCHEMA"] = "askbi_ha_" + uuid.uuid4().hex[:8]
        db.init()
        pf_schema.init()
        orch_schema.init()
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

    def test_snapshot_restore(self):
        now = "2026-01-01 00:00:00"
        db.x("INSERT OR REPLACE INTO orch_tickets(id,title,goal,tenant_id,"
             "user_id,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
             ("tk_ha", "HA", "goal", "t_default", "u_admin", "todo", now, now))
        pushed = ha.push()
        self.assertTrue(pushed["ok"], pushed)
        self.assertGreaterEqual(pushed["rows"], 1)
        db.x("DELETE FROM orch_tickets WHERE id='tk_ha'")
        restored = ha.restore()
        self.assertTrue(restored["ok"], restored)
        self.assertEqual(db.one("SELECT title FROM orch_tickets WHERE "
                                "id='tk_ha'")["title"], "HA")
        self.assertIsNotNone(ha.latest())


    def test_role_switch_and_replica_readonly(self):
        promoted = ha.promote()
        self.assertTrue(promoted["ok"], promoted)
        self.assertEqual(ha.status()["role"], "leader")
        ha.demote()
        self.assertEqual(ha.status()["role"], "replica")
        client = TestClient(app)
        blocked = client.post("/api/orchestrator/tickets",
                              json={"goal": "x", "start": False})
        self.assertEqual(blocked.status_code, 503, blocked.text)
        self.assertEqual(client.get("/api/status").status_code, 200)
        ha.promote()
        self.assertEqual(ha.status()["role"], "leader")

if __name__ == "__main__":
    unittest.main()
