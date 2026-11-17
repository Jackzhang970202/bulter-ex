# -*- coding: utf-8 -*-
"""Consistent SQLite backup and verified restore."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-bak-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.ops import backup  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


class BackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.client = TestClient(app)

    def test_01_create_and_inspect(self):
        r = self.client.post("/api/ops/backup")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(os.path.isfile(data["path"]))
        with zipfile.ZipFile(data["path"]) as zf:
            names = set(zf.namelist())
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            db_bytes = zf.read("kb.db")
        self.assertEqual(names, {"kb.db", "manifest.json"})
        self.assertEqual(hashlib.sha256(db_bytes).hexdigest(),
                         manifest["sha256"])
        self.assertEqual(manifest["version"],
                         __import__("knowlens").config.VERSION)

    def test_02_restore_verified(self):
        data = self.client.post("/api/ops/backup").json()
        target = tempfile.mkdtemp(prefix="knowlens-restore-")
        with open(os.path.join(target, "kb.db"), "wb") as fh:
            fh.write(b"old")
        out = backup.restore(data["path"], target)
        self.assertTrue(out["ok"])
        self.assertTrue(os.path.isfile(os.path.join(target,
                                                    "kb.db.pre-restore")))
        with zipfile.ZipFile(data["path"]) as zf:
            expected = zf.read("kb.db")
        with open(os.path.join(target, "kb.db"), "rb") as fh:
            self.assertEqual(fh.read(), expected)

    def test_03_tampered_archive_rejected(self):
        data = self.client.post("/api/ops/backup").json()
        bad = data["path"] + ".bad.zip"
        with zipfile.ZipFile(data["path"]) as src, \
                zipfile.ZipFile(bad, "w") as dst:
            manifest = json.loads(src.read("manifest.json").decode("utf-8"))
            dst.writestr("manifest.json", json.dumps(manifest))
            dst.writestr("kb.db", b"tampered")
        with self.assertRaises(backup.BackupError) as ctx:
            backup.restore(bad, tempfile.mkdtemp(prefix="knowlens-restore-"))
        self.assertEqual(ctx.exception.code, "BACKUP_CHECKSUM_MISMATCH")

    def test_05_drill(self):
        r = self.client.post("/api/ops/drill")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["mismatched"], {})
        self.assertLess(data["rto_s"], 30)
        self.assertGreater(data["backup"]["bytes"], 0)

    def test_06_schedule(self):
        from knowlens import config
        folder = os.path.join(config.DATA, "backups")
        os.makedirs(folder, exist_ok=True)
        for index in range(10):
            name = "knowlens-backup-2020%02d01-000000.zip" % index
            with open(os.path.join(folder, name), "wb") as fh:
                fh.write(b"old")
        os.environ["KNOWLENS_BACKUP_KEEP"] = "3"
        try:
            status = self.client.get("/api/ops/backup/schedule")
            self.assertEqual(status.status_code, 200, status.text)
            self.assertTrue(status.json()["enabled"])
            run = self.client.post("/api/ops/backup/run")
            self.assertEqual(run.status_code, 200, run.text)
            data = run.json()
            self.assertTrue(data["backup"].endswith(".zip"))
            self.assertTrue(data["last_run"])
            remaining = [name for name in os.listdir(folder)
                         if name.startswith("knowlens-backup-")]
            self.assertLessEqual(len(remaining), 3)
        finally:
            os.environ.pop("KNOWLENS_BACKUP_KEEP", None)

    def test_04_list(self):
        self.client.post("/api/ops/backup")
        items = self.client.get("/api/ops/backups").json()["items"]
        self.assertTrue(items)
        self.assertTrue(items[0]["name"].endswith(".zip"))


if __name__ == "__main__":
    unittest.main()