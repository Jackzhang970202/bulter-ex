# -*- coding: utf-8 -*-
"""Golden office set: richer docx/xlsx/pptx round-trips."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-golden-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.office import schema as office_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


class GoldenOfficeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        office_schema.init()
        cls.client = TestClient(app)
        cls.folder = tempfile.mkdtemp(prefix="knowlens-golden-office-")
        cls.grant = cls.client.post(
            "/api/localfiles/grants", headers=ADMIN,
            json={"root": cls.folder, "label": "golden"}).json()["id"]
        cls._make_docx()
        cls._make_xlsx()
        cls._make_pptx()

    @classmethod
    def _image(cls):
        from PIL import Image
        path = os.path.join(cls.folder, "logo.png")
        if not os.path.exists(path):
            Image.new("RGB", (24, 24), (217, 119, 87)).save(path)
        return path

    @classmethod
    def _make_docx(cls):
        from docx import Document
        from docx.shared import Pt
        for name, marker in (("golden_a.docx", "GOLDEN-A"),
                             ("golden_b.docx", "GOLDEN-B")):
            doc = Document()
            doc.sections[0].header.paragraphs[0].text = "页眉 " + marker
            doc.add_heading("季度报告 " + marker, level=1)
            para = doc.add_paragraph("关键指标：")
            run = para.add_run("30")
            run.bold = True
            run.font.size = Pt(14)
            para.add_run(" 天完成")
            table = doc.add_table(rows=2, cols=2)
            table.cell(0, 0).text = "项目"
            table.cell(0, 1).text = "数值"
            table.cell(1, 0).text = "营收"
            table.cell(1, 1).text = "100"
            try:
                doc.add_picture(cls._image())
            except Exception:
                pass
            doc.save(os.path.join(cls.folder, name))

    @classmethod
    def _make_xlsx(cls):
        from openpyxl import Workbook
        from openpyxl.styles import Font
        for name, marker in (("golden_a.xlsx", "GOLDEN-XA"),
                             ("golden_b.xlsx", "GOLDEN-XB")):
            wb = Workbook()
            ws = wb.active
            ws.title = "汇总"
            ws["A1"] = marker
            ws["A1"].font = Font(bold=True)
            ws["B1"] = "=SUM(B2:B3)"
            ws["B2"] = 1
            ws["B3"] = 2
            ws["A4"] = "合并"
            ws.merge_cells("A4:B4")
            ws["A4"].number_format = "@"
            wb.save(os.path.join(cls.folder, name))

    @classmethod
    def _make_pptx(cls):
        from pptx import Presentation
        for name, marker in (("golden_a.pptx", "GOLDEN-PA"),
                             ("golden_b.pptx", "GOLDEN-PB")):
            prs = Presentation()
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = "标题 " + marker
            slide.placeholders[1].text = "正文 " + marker
            slide.notes_slide.notes_text_frame.text = "备注 " + marker
            prs.save(os.path.join(cls.folder, name))

    def _open(self, name):
        r = self.client.post("/api/office/open", headers=ADMIN,
                             json={"grant_id": self.grant, "path": name})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_01_text_golden(self):
        for name, marker in (("golden_a.docx", "GOLDEN-A"),
                             ("golden_b.docx", "GOLDEN-B"),
                             ("golden_a.xlsx", "GOLDEN-XA"),
                             ("golden_a.pptx", "GOLDEN-PA")):
            opened = self._open(name)
            self.assertIn(marker, opened["preview"], name)

    def test_02_docx_edit_preserves_format(self):
        opened = self._open("golden_b.docx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "replace_text", "old": "30", "new": "45"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/"
            f"{change.json()['changeset']['id']}/commit", headers=ADMIN,
            json={"expected_hash": opened["document"]["hash"]})
        self.assertEqual(committed.status_code, 200, committed.text)
        from docx import Document
        doc = Document(os.path.join(self.folder, "golden_b.docx"))
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("45", text)
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual(doc.tables[0].cell(1, 1).text, "100")
        self.assertTrue(doc.sections[0].header.paragraphs[0].text.startswith("页眉"))
        bold = [run.bold for p in doc.paragraphs for run in p.runs
                if run.text == "45"]
        self.assertTrue(bold and all(bold))

    def test_03_xlsx_style_and_formula(self):
        opened = self._open("golden_b.xlsx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "set_cell", "sheet": "汇总", "cell": "C1",
                           "value": "新增"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/"
            f"{change.json()['changeset']['id']}/commit", headers=ADMIN,
            json={"expected_hash": opened["document"]["hash"]})
        self.assertEqual(committed.status_code, 200, committed.text)
        from openpyxl import load_workbook
        wb = load_workbook(os.path.join(self.folder, "golden_b.xlsx"))
        ws = wb["汇总"]
        self.assertEqual(ws["C1"].value, "新增")
        self.assertTrue(str(ws["B1"].value).startswith("="))
        self.assertTrue(ws["A1"].font.bold)
        self.assertIn("A4:B4", [str(item) for item in ws.merged_cells.ranges])

    def test_04_pptx_structure_preserved(self):
        opened = self._open("golden_b.pptx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "replace_text", "old": "GOLDEN-PB",
                           "new": "UPDATED"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/"
            f"{change.json()['changeset']['id']}/commit", headers=ADMIN,
            json={"expected_hash": opened["document"]["hash"]})
        self.assertEqual(committed.status_code, 200, committed.text)
        from pptx import Presentation
        prs = Presentation(os.path.join(self.folder, "golden_b.pptx"))
        slide = prs.slides[0]
        self.assertIn("UPDATED", slide.shapes.title.text)
        self.assertIn("UPDATED", slide.placeholders[1].text)
        self.assertIn("备注", slide.notes_slide.notes_text_frame.text)

    def test_05_docx_structure_and_pdf(self):
        opened = self._open("golden_a.docx")
        doc_id = opened["document"]["id"]
        structure = self.client.get(f"/api/office/{doc_id}/structure",
                                    headers=ADMIN)
        self.assertEqual(structure.status_code, 200, structure.text)
        if structure.json().get("com"):
            self.assertGreaterEqual(structure.json()["tables"], 1)
        pdf = self.client.post(f"/api/office/{doc_id}/pdf", headers=ADMIN)
        if pdf.status_code != 200:
            self.skipTest("PDF export requires Windows Office")
        self.assertTrue(os.path.isfile(pdf.json()["path"]))


if __name__ == "__main__":
    unittest.main()