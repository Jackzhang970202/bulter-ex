# -*- coding: utf-8 -*-
"""Durable local job queue."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-jobs-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.jobs import queue, schema  # noqa: E402


class JobQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        schema.init()

    def setUp(self):
        db.x("DELETE FROM jobs")

    def test_01_enqueue_claim_complete(self):
        job = queue.enqueue("tk_1", "hello")
        self.assertEqual(job["status"], "queued")
        again = queue.enqueue("tk_1", "again")
        self.assertEqual(job["id"], again["id"])
        claimed = queue.claim("w1")
        self.assertEqual(claimed["id"], job["id"])
        self.assertEqual(claimed["payload"]["message"], "hello")
        queue.heartbeat(claimed["id"], "w1")
        done = queue.complete(claimed["id"])
        self.assertEqual(done["status"], "done")

    def test_02_retry_and_dead_letter(self):
        job = queue.enqueue("tk_2", max_attempts=2)
        first = queue.claim("w1")
        failed = queue.fail(first["id"], "boom", retryable=True)
        self.assertEqual(failed["status"], "queued")
        db.x("UPDATE jobs SET run_at='2000-01-01 00:00:00' WHERE id=?",
             (first["id"],))
        second = queue.claim("w1")
        dead = queue.fail(second["id"], "boom", retryable=True)
        self.assertEqual(dead["status"], "failed")
        self.assertIn("boom", dead["last_error"])

    def test_03_recover_running(self):
        job = queue.enqueue("tk_3")
        queue.claim("w1")
        self.assertEqual(queue.recover(), 1)
        row = db.one("SELECT * FROM jobs WHERE id=?", (job["id"],))
        self.assertEqual(row["status"], "failed")
        self.assertIn("重启", row["last_error"])

    def test_04_stats(self):
        queue.enqueue("tk_4")
        self.assertGreaterEqual(queue.stats().get("queued", 0), 1)


    def test_05_retry_dead(self):
        job = queue.enqueue("tk_dead", "x")
        db.x("UPDATE jobs SET status='dead',attempts=3 WHERE id=?",
             (job["id"],))
        retried = queue.retry_dead(job["id"])
        self.assertIsNotNone(retried)
        self.assertEqual(retried["status"], "queued")
        self.assertEqual(retried["attempts"], 0)
        self.assertIsNone(queue.retry_dead(job["id"]))

if __name__ == "__main__":
    unittest.main()