# -*- coding: utf-8 -*-
"""PDF merge/split/rotate/delete inside a granted folder."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-pdf-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


def make_pdf(path, pages):
    from pypdf import PdfWriter
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    with open(path, "wb") as fh:
        writer.write(fh)


class PdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        cls.client = TestClient(app)
        cls.folder = tempfile.mkdtemp(prefix="knowlens-pdf-dir-")
        make_pdf(os.path.join(cls.folder, "a.pdf"), 3)
        make_pdf(os.path.join(cls.folder, "b.pdf"), 2)
        cls.grant = cls.client.post("/api/localfiles/grants", headers=ADMIN,
                                    json={"root": cls.folder}).json()["id"]

    def test_01_info(self):
        r = self.client.get(f"/api/pdf/info?grant_id={self.grant}&path=a.pdf",
                            headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["pages"], 3)

    def test_02_split(self):
        r = self.client.post("/api/pdf/split", headers=ADMIN, json={
            "grant_id": self.grant, "path": "a.pdf", "pages": "1-2",
            "output": "out/split.pdf"})
        self.assertEqual(r.status_code, 200, r.text)
        from pypdf import PdfReader
        self.assertEqual(len(PdfReader(
            os.path.join(self.folder, "out", "split.pdf")).pages), 2)

    def test_03_rotate(self):
        r = self.client.post("/api/pdf/rotate", headers=ADMIN, json={
            "grant_id": self.grant, "path": "a.pdf", "pages": "1",
            "degrees": 90, "output": "out/rot.pdf"})
        self.assertEqual(r.status_code, 200, r.text)
        from pypdf import PdfReader
        page = PdfReader(os.path.join(self.folder, "out", "rot.pdf")).pages[0]
        self.assertEqual(int(page.get("/Rotate", 0)), 90)

    def test_04_merge(self):
        r = self.client.post("/api/pdf/merge", headers=ADMIN, json={
            "grant_id": self.grant, "paths": ["a.pdf", "b.pdf"],
            "output": "out/merged.pdf"})
        self.assertEqual(r.status_code, 200, r.text)
        from pypdf import PdfReader
        self.assertEqual(len(PdfReader(
            os.path.join(self.folder, "out", "merged.pdf")).pages), 5)

    def test_05_delete_pages(self):
        r = self.client.post("/api/pdf/delete-pages", headers=ADMIN, json={
            "grant_id": self.grant, "path": "a.pdf", "pages": "2",
            "output": "out/kept.pdf"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["pages"], 2)

    def test_06_escape_rejected(self):
        r = self.client.post("/api/pdf/split", headers=ADMIN, json={
            "grant_id": self.grant, "path": "a.pdf", "pages": "1",
            "output": "../escape.pdf"})
        self.assertEqual(r.status_code, 400, r.text)

    def test_07_bad_range(self):
        r = self.client.post("/api/pdf/split", headers=ADMIN, json={
            "grant_id": self.grant, "path": "a.pdf", "pages": "9-12",
            "output": "out/bad.pdf"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("越界", r.json()["detail"])

    def test_08_agent_tool(self):
        from knowlens.harness import tools as htools
        self.assertIn("pdf_ops", htools.names())
        result, _ = htools.execute(
            "sess", "pdf_ops",
            {"op": "info", "grant_id": self.grant, "path": "a.pdf"},
            {"user_id": "u_admin"})
        self.assertEqual(result["pages"], 3)
        denied, _ = htools.execute(
            "sess", "pdf_ops",
            {"op": "split", "grant_id": self.grant, "path": "a.pdf",
             "pages": "1", "output": "../x.pdf"}, {"user_id": "u_admin"})
        self.assertIn("error", denied)

    def test_09_ocr(self):
        from unittest.mock import patch
        with patch("knowlens.ingest.vision_ocr_image",
                   return_value="# OCR 结果") as fake:
            r = self.client.post("/api/pdf/ocr", headers=ADMIN, json={
                "grant_id": self.grant, "path": "a.pdf", "pages": "1-2"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["pages"], 2)
        self.assertEqual(body["results"][0]["text"], "# OCR 结果")
        self.assertEqual(fake.call_count, 2)


if __name__ == "__main__":
    unittest.main()