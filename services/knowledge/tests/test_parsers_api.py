# -*- coding: utf-8 -*-
"""Parser engine registry API."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-parserapi-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.kbstore import schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
VIEWER = {"X-User-Id": "u_viewer"}


class ParserApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        cls.client = TestClient(app)

    def test_list_has_builtin_and_externals(self):
        rows = self.client.get("/api/platform/parsers", headers=ADMIN).json()["items"]
        names = {row["name"] for row in rows}
        self.assertTrue({"builtin", "simple", "markitdown"} <= names)
        self.assertTrue({"mineru", "paddleocr_vl", "opendataloader"} <= names)
        builtin = next(r for r in rows if r["name"] == "builtin")
        self.assertTrue(builtin["available"])
        self.assertTrue(builtin["file_types"])
        mineru = next(r for r in rows if r["name"] == "mineru")
        if not mineru["available"]:
            self.assertTrue(mineru.get("reason"))

    def test_test_endpoint(self):
        ok = self.client.post("/api/platform/parsers/builtin/test",
                              headers=ADMIN).json()
        self.assertTrue(ok["ok"])
        missing = self.client.post("/api/platform/parsers/nope/test",
                                   headers=ADMIN)
        self.assertEqual(missing.status_code, 404)
        forbidden = self.client.post("/api/platform/parsers/builtin/test",
                                     headers=VIEWER)
        self.assertEqual(forbidden.status_code, 403)


if __name__ == "__main__":
    unittest.main()
