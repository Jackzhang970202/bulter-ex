# -*- coding: utf-8 -*-
"""Local folder grants and Office round-trip transactions."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-lf-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.office import schema as office_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
VIEWER = {"X-User-Id": "u_viewer"}


class LocalFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        office_schema.init()
        cls.client = TestClient(app)
        cls.folder = tempfile.mkdtemp(prefix="knowlens-grant-")
        resp = cls.client.post("/api/localfiles/grants", headers=ADMIN,
                               json={"root": cls.folder, "label": "测试目录"})
        cls.grant = resp.json()["id"]

    def test_01_write_read_and_conflict(self):
        r = self.client.post(f"/api/localfiles/grants/{self.grant}/write",
                             headers=ADMIN,
                             json={"path": "a.txt", "content": "hello"})
        self.assertEqual(r.status_code, 200, r.text)
        first = r.json()
        r = self.client.get(f"/api/localfiles/grants/{self.grant}/read",
                            headers=ADMIN, params={"path": "a.txt"})
        self.assertEqual(r.json()["content"], "hello")
        self.assertEqual(r.json()["hash"], first["hash"])
        r = self.client.post(
            f"/api/localfiles/grants/{self.grant}/write", headers=ADMIN,
            json={"path": "a.txt", "content": "changed",
                  "expected_hash": "deadbeef"})
        self.assertEqual(r.status_code, 409, r.text)
        r = self.client.post(
            f"/api/localfiles/grants/{self.grant}/write", headers=ADMIN,
            json={"path": "a.txt", "content": "v2",
                  "expected_hash": first["hash"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["previous_hash"], first["hash"])

    def test_02_versions_and_restore(self):
        self.client.post(f"/api/localfiles/grants/{self.grant}/write",
                         headers=ADMIN,
                         json={"path": "v.txt", "content": "one"})
        read = self.client.get(f"/api/localfiles/grants/{self.grant}/read",
                               headers=ADMIN, params={"path": "v.txt"}).json()
        self.client.post(f"/api/localfiles/grants/{self.grant}/write",
                         headers=ADMIN,
                         json={"path": "v.txt", "content": "two",
                               "expected_hash": read["hash"]})
        versions = self.client.get(
            f"/api/localfiles/grants/{self.grant}/versions", headers=ADMIN,
            params={"path": "v.txt"}).json()["items"]
        self.assertTrue(versions)
        r = self.client.post(
            f"/api/localfiles/grants/{self.grant}/versions/"
            f"{versions[0]['id']}/restore", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        content = self.client.get(
            f"/api/localfiles/grants/{self.grant}/read", headers=ADMIN,
            params={"path": "v.txt"}).json()["content"]
        self.assertEqual(content, "one")

    def test_03_delete_and_recycle(self):
        self.client.post(f"/api/localfiles/grants/{self.grant}/write",
                         headers=ADMIN,
                         json={"path": "d.txt", "content": "delete me"})
        r = self.client.post(f"/api/localfiles/grants/{self.grant}/delete",
                             headers=ADMIN, json={"path": "d.txt"})
        self.assertEqual(r.status_code, 200, r.text)
        recycle = self.client.get(
            f"/api/localfiles/grants/{self.grant}/recycle",
            headers=ADMIN).json()["items"]
        self.assertTrue(recycle)
        r = self.client.post(
            f"/api/localfiles/grants/{self.grant}/recycle/"
            f"{recycle[0]['id']}/restore", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        content = self.client.get(
            f"/api/localfiles/grants/{self.grant}/read", headers=ADMIN,
            params={"path": "d.txt"}).json()["content"]
        self.assertEqual(content, "delete me")

    def test_03b_mkdir_rename_rmdir(self):
        base = f"/api/localfiles/grants/{self.grant}"
        r = self.client.post(base + "/mkdir", headers=ADMIN,
                             json={"path": "src/components"})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(base + "/write", headers=ADMIN,
                             json={"path": "src/old.txt", "content": "x"})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(base + "/rename", headers=ADMIN,
                             json={"path": "src/old.txt",
                                   "new_path": "src/new.txt"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["path"], "src/new.txt")
        r = self.client.post(base + "/rmdir", headers=ADMIN,
                             json={"path": "src"})
        self.assertEqual(r.status_code, 409, r.text)
        r = self.client.post(base + "/delete", headers=ADMIN,
                             json={"path": "src/new.txt"})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(base + "/rmdir", headers=ADMIN,
                             json={"path": "src/components"})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(base + "/rmdir", headers=ADMIN,
                             json={"path": "src"})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(base + "/mkdir", headers=ADMIN,
                             json={"path": "../escape"})
        self.assertEqual(r.status_code, 400, r.text)

    def test_04_path_escape_and_sensitive_root(self):
        for path in ("../outside.txt", "a/../../x.txt", "C:/Windows/win.ini"):
            r = self.client.get(f"/api/localfiles/grants/{self.grant}/read",
                                headers=ADMIN, params={"path": path})
            self.assertIn(r.status_code, (400, 404), r.text)
        r = self.client.post("/api/localfiles/grants", headers=ADMIN,
                             json={"root": r"C:\Windows"})
        self.assertEqual(r.status_code, 400, r.text)

    def test_06_search_filename_and_content(self):
        self.client.post(f"/api/localfiles/grants/{self.grant}/write",
                         headers=ADMIN,
                         json={"path": "search.txt",
                               "content": "BLUEBIRD-42；其他内容"})
        r = self.client.get(f"/api/localfiles/grants/{self.grant}/search",
                            headers=ADMIN, params={"q": "BLUEBIRD"})
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["items"]
        self.assertTrue(any(item["name"] == "search.txt" for item in items))
        self.assertTrue(any("BLUEBIRD" in (item.get("snippet") or "")
                            for item in items))

    def test_05_grants_are_user_scoped(self):
        r = self.client.get("/api/localfiles/grants", headers=VIEWER)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["items"], [])
        grant_id = self.grant
        r = self.client.get(f"/api/localfiles/grants/{grant_id}/read",
                            headers=VIEWER, params={"path": "a.txt"})
        self.assertEqual(r.status_code, 403, r.text)


    def test_08_python_syntax_guard(self):
        bad = self.client.post(
            f"/api/localfiles/grants/{self.grant}/write", headers=ADMIN,
            json={"path": "broken.py", "content": "def broken(:" + chr(10) + "    pass"})
        self.assertEqual(bad.status_code, 400, bad.text)
        self.assertIn("FS_INVALID_SYNTAX", bad.json()["detail"])
        good = self.client.post(
            f"/api/localfiles/grants/{self.grant}/write", headers=ADMIN,
            json={"path": "ok.py", "content": "def ok():" + chr(10) + "    return 1" + chr(10)})
        self.assertEqual(good.status_code, 200, good.text)

    def test_07_virus_scan(self):
        sample = "X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
        blocked = self.client.post(
            f"/api/localfiles/grants/{self.grant}/write", headers=ADMIN,
            json={"path": "eicar.txt", "content": sample})
        self.assertEqual(blocked.status_code, 400, blocked.text)
        self.assertIn("FS_VIRUS", blocked.json()["detail"])


class ToolExposureTests(unittest.TestCase):
    def test_local_and_office_tools_are_exposed(self):
        from knowlens.harness import profiles, tools
        names = set(tools.names())
        for name in ("local_grants", "local_read", "local_write", "office_open",
                     "office_edit", "office_commit"):
            self.assertIn(name, names)
            self.assertIn(name, profiles.tools_for("worker"))


class OfficeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        office_schema.init()
        cls.client = TestClient(app)
        cls.folder = tempfile.mkdtemp(prefix="knowlens-office-")
        cls.grant = cls.client.post(
            "/api/localfiles/grants", headers=ADMIN,
            json={"root": cls.folder, "label": "Office"}).json()["id"]
        cls._make_docx()
        cls._make_xlsx()
        cls._make_pptx()

    @classmethod
    def _make_docx(cls):
        from docx import Document
        doc = Document()
        doc.add_heading("合同", level=1)
        p = doc.add_paragraph("付款周期：")
        run = p.add_run("30")
        run.bold = True
        p.add_run(" 天。")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "甲方"
        table.cell(0, 1).text = "乙方"
        table.cell(1, 0).text = "A公司"
        table.cell(1, 1).text = "B公司"
        doc.save(os.path.join(cls.folder, "contract.docx"))
        part = Document()
        part.add_paragraph("第一段 ALPHA")
        part.add_paragraph("第二段 BETA")
        part.save(os.path.join(cls.folder, "partial.docx"))
        tracked = Document()
        tracked.add_paragraph("初始 10 天")
        tracked.save(os.path.join(cls.folder, "tracked.docx"))
        commented = Document()
        commented.add_paragraph("第一段")
        commented.add_paragraph("第二段")
        commented.save(os.path.join(cls.folder, "commented.docx"))
        struct = Document()
        struct.add_heading("第一章 总则", 1)
        struct.add_paragraph("正文一")
        struct.add_paragraph("正文二")
        struct.save(os.path.join(cls.folder, "structured.docx"))
        template = Document()
        template.add_paragraph("客户：{{client}}")
        template.add_paragraph("金额：{{amount}}")
        template.save(os.path.join(cls.folder, "plan.docx"))

    @classmethod
    def _make_xlsx(cls):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "旧值"
        ws["B1"] = "=1+1"
        ws["A2"] = "保留"
        wb.save(os.path.join(cls.folder, "data.xlsx"))

    @classmethod
    def _make_pptx(cls):
        from pptx import Presentation
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "旧标题"
        slide.placeholders[1].text = "正文内容"
        prs.save(os.path.join(cls.folder, "deck.pptx"))

    def _open(self, name):
        r = self.client.post("/api/office/open", headers=ADMIN,
                             json={"grant_id": self.grant, "path": name})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_01_docx_roundtrip(self):
        opened = self._open("contract.docx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "replace_text", "old": "30", "new": "45"}]})
        self.assertEqual(change.status_code, 200, change.text)
        payload = change.json()
        self.assertTrue(any("45" in line for line in payload["diff"]))
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{payload['changeset']['id']}/commit",
            headers=ADMIN,
            json={"expected_hash": opened["document"]["hash"]})
        self.assertEqual(committed.status_code, 200, committed.text)
        from docx import Document
        doc = Document(os.path.join(self.folder, "contract.docx"))
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("45", text)
        self.assertNotIn("30", text)
        bold = [run.bold for p in doc.paragraphs for run in p.runs if run.text == "45"]
        self.assertTrue(bold and all(bold))
        versions = self.client.get(f"/api/office/{doc_id}/versions",
                                   headers=ADMIN).json()["items"]
        self.assertTrue(versions)
        r = self.client.post(
            f"/api/office/{doc_id}/versions/{versions[0]['id']}/rollback",
            headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        text = "\n".join(p.text for p in Document(
            os.path.join(self.folder, "contract.docx")).paragraphs)
        self.assertIn("30", text)

    def test_02_xlsx_roundtrip(self):
        opened = self._open("data.xlsx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "set_cell", "sheet": "Sheet", "cell": "A1",
                           "value": "新值"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{change.json()['changeset']['id']}/commit",
            headers=ADMIN,
            json={"expected_hash": opened["document"]["hash"]})
        self.assertEqual(committed.status_code, 200, committed.text)
        from openpyxl import load_workbook
        wb = load_workbook(os.path.join(self.folder, "data.xlsx"))
        self.assertEqual(wb.active["A1"].value, "新值")
        self.assertEqual(wb.active["B1"].value, "=1+1")

    def test_03_pptx_roundtrip(self):
        opened = self._open("deck.pptx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "replace_text", "old": "旧标题",
                           "new": "新标题"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{change.json()['changeset']['id']}/commit",
            headers=ADMIN,
            json={"expected_hash": opened["document"]["hash"]})
        self.assertEqual(committed.status_code, 200, committed.text)
        from pptx import Presentation
        prs = Presentation(os.path.join(self.folder, "deck.pptx"))
        texts = [s.shapes.title.text for s in prs.slides]
        self.assertIn("新标题", texts)

    def test_04_partial_commit(self):
        opened = self._open("partial.docx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [
                {"op": "replace_text", "old": "ALPHA", "new": "A1"},
                {"op": "replace_text", "old": "BETA", "new": "B1"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{change.json()['changeset']['id']}/commit",
            headers=ADMIN, json={"ops": [0]})
        self.assertEqual(committed.status_code, 200, committed.text)
        body = committed.json()
        self.assertEqual(body["changeset"]["status"], "partial")
        self.assertEqual(len(body["rejected"]), 1)
        from docx import Document
        text = "\n".join(p.text for p in Document(
            os.path.join(self.folder, "partial.docx")).paragraphs)
        self.assertIn("A1", text)
        self.assertIn("BETA", text)
        self.assertNotIn("B1", text)

    def test_05_unsafe_office_rejected(self):
        import zipfile
        macro = os.path.join(self.folder, "macro.docx")
        with zipfile.ZipFile(macro, "w") as zf:
            zf.writestr("word/vbaProject.bin", b"x")
        r = self.client.post("/api/office/open", headers=ADMIN,
                             json={"grant_id": self.grant, "path": "macro.docx"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("宏", r.json()["detail"])

        bomb = os.path.join(self.folder, "bomb.docx")
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", b"0" * (1024 * 1024))
        r = self.client.post("/api/office/open", headers=ADMIN,
                             json={"grant_id": self.grant, "path": "bomb.docx"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("压缩炸弹", r.json()["detail"])

    def test_06_pdf_export(self):
        opened = self._open("contract.docx")
        doc_id = opened["document"]["id"]
        r = self.client.post(f"/api/office/{doc_id}/pdf", headers=ADMIN)
        if r.status_code != 200:
            self.skipTest("PDF export requires Windows Office: " + r.text)
        data = r.json()
        self.assertTrue(os.path.isfile(data["path"]))
        with open(data["path"], "rb") as fh:
            self.assertEqual(fh.read(4), b"%PDF")

    def test_07_tracked_revisions(self):
        opened = self._open("tracked.docx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "replace_text", "old": "10", "new": "20"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{change.json()['changeset']['id']}/commit",
            headers=ADMIN, json={"track": True})
        self.assertEqual(committed.status_code, 200, committed.text)
        revisions = self.client.get(f"/api/office/{doc_id}/revisions",
                                    headers=ADMIN)
        self.assertEqual(revisions.status_code, 200, revisions.text)
        body = revisions.json()
        if not body.get("tracked"):
            self.skipTest("Word COM not available")
        self.assertGreaterEqual(body["count"], 1)
        resolved = self.client.post(
            f"/api/office/{doc_id}/revisions/resolve", headers=ADMIN,
            json={"action": "accept"})
        self.assertEqual(resolved.status_code, 200, resolved.text)
        from docx import Document
        text = "\n".join(p.text for p in Document(
            os.path.join(self.folder, "tracked.docx")).paragraphs)
        self.assertIn("20", text)
        self.assertNotIn("10", text)
        after = self.client.get(f"/api/office/{doc_id}/revisions",
                                headers=ADMIN).json()
        self.assertEqual(after["count"], 0)

    def test_08_word_comments(self):
        opened = self._open("commented.docx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [{"op": "add_comment", "index": 2,
                           "text": "请确认金额"}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{change.json()['changeset']['id']}/commit",
            headers=ADMIN, json={})
        self.assertEqual(committed.status_code, 200, committed.text)
        r = self.client.get(f"/api/office/{doc_id}/revisions", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        if not body.get("tracked"):
            self.skipTest("Word COM not available")
        self.assertGreaterEqual(body.get("comment_count", 0), 1)
        self.assertTrue(any("请确认金额" in c["text"]
                            for c in body.get("comments", [])))

    def test_09_template_center(self):
        created = self.client.post("/api/office/templates", headers=ADMIN,
                                   json={"grant_id": self.grant,
                                         "path": "plan.docx",
                                         "name": "合同模板"})
        self.assertEqual(created.status_code, 200, created.text)
        row = created.json()
        self.assertEqual(sorted(row["placeholders"]), ["amount", "client"])
        self.assertEqual(row["version"], 1)
        rendered = self.client.post(
            f"/api/office/templates/{row['id']}/instantiate", headers=ADMIN,
            json={"grant_id": self.grant, "path": "out/contract.docx",
                  "values": {"client": "A公司", "amount": "100万"}})
        self.assertEqual(rendered.status_code, 200, rendered.text)
        from docx import Document
        text = "\n".join(p.text for p in Document(
            os.path.join(self.folder, "out", "contract.docx")).paragraphs)
        self.assertIn("A公司", text)
        self.assertIn("100万", text)
        self.assertNotIn("{{", text)
        again = self.client.post("/api/office/templates", headers=ADMIN,
                                 json={"grant_id": self.grant,
                                       "path": "plan.docx",
                                       "name": "合同模板"})
        self.assertEqual(again.json()["version"], 2)
        missing = self.client.post(
            f"/api/office/templates/{row['id']}/instantiate", headers=ADMIN,
            json={"grant_id": self.grant, "path": "out/x.docx",
                  "values": {"client": "B公司"}})
        self.assertEqual(missing.status_code, 400, missing.text)
        self.assertIn("amount", missing.json()["detail"])
        listed = self.client.get("/api/office/templates", headers=ADMIN)
        self.assertTrue(any(item["id"] == row["id"]
                            for item in listed.json()["items"]))


    def test_10_toc_bookmarks(self):
        opened = self._open("structured.docx")
        doc_id = opened["document"]["id"]
        change = self.client.post(
            f"/api/office/{doc_id}/changesets", headers=ADMIN,
            json={"ops": [
                {"op": "insert_toc", "levels": 3},
                {"op": "add_bookmark", "name": "sec1", "index": 2},
                {"op": "add_cross_reference", "bookmark": "sec1", "index": 3}]})
        self.assertEqual(change.status_code, 200, change.text)
        committed = self.client.post(
            f"/api/office/{doc_id}/changesets/{change.json()['changeset']['id']}/commit",
            headers=ADMIN, json={})
        self.assertEqual(committed.status_code, 200, committed.text)
        r = self.client.get(f"/api/office/{doc_id}/structure", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        if not data.get("com"):
            self.skipTest("Word COM not available")
        self.assertGreaterEqual(data["toc"], 1)
        self.assertGreaterEqual(data["bookmarks"], 1)
        self.assertGreaterEqual(data["fields"], 1)

    def test_11_batch_changesets(self):
        opened = self._open("commented.docx")
        r = self.client.post("/api/office/batch", headers=ADMIN, json={
            "items": [
                {"doc_id": opened["document"]["id"],
                 "ops": [{"op": "replace_text", "old": "第一段",
                          "new": "第一段（改）"}]},
                {"doc_id": "doc_missing",
                 "ops": [{"op": "replace_text", "old": "x", "new": "y"}]}]})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["succeeded"], 1)
        self.assertEqual(body["failed"], 1)
        self.assertFalse(body["ok"])
        failed = [row for row in body["items"] if not row["ok"]][0]
        self.assertIn("文档不存在", failed["error"])

if __name__ == "__main__":
    unittest.main()
