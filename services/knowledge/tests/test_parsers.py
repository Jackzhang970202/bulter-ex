# -*- coding: utf-8 -*-
"""Parser registry: file types, engine routing, markdown output."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-parse-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens.kbstore import parsers  # noqa: E402


class TypeTests(unittest.TestCase):
    def test_supported_and_video(self):
        self.assertTrue(parsers.is_supported("a.pdf"))
        self.assertTrue(parsers.is_supported("a.xlsx"))
        self.assertFalse(parsers.is_supported("a.exe"))
        self.assertTrue(parsers.is_video("a.mp4"))

    def test_engine_routing(self):
        self.assertEqual(parsers.resolve_engine("pdf"), "builtin")
        rules = [{"file_types": ["pdf"], "engine": "simple"}]
        self.assertEqual(parsers.resolve_engine("pdf", rules), "simple")
        self.assertEqual(parsers.resolve_engine("mdx"), "builtin")

    def test_engines_registry(self):
        engines = parsers.available_engines()
        self.assertIn("builtin", engines)
        self.assertTrue(engines["builtin"]["available"])


class ParseTests(unittest.TestCase):
    def test_markdown_and_text(self):
        doc = parsers.parse("正文内容".encode("utf-8"), "a.md")
        self.assertEqual(doc.error, "")
        self.assertIn("正文内容", doc.markdown)

    def test_gbk_text(self):
        doc = parsers.parse("中文编码".encode("gb18030"), "a.txt")
        self.assertEqual(doc.error, "")
        self.assertIn("中文编码", doc.markdown)

    def test_csv(self):
        doc = parsers.parse("月份,销售额\n1月,100\n".encode("utf-8"), "a.csv")
        self.assertIn("| 月份 | 销售额 |", doc.markdown)

    def test_html(self):
        html = ("<html><head><title>制度</title></head><body><article>"
                "<p>正文内容足够长以便通过阈值检测，这里再补充一些文字。</p>"
                "</article></body></html>")
        doc = parsers.parse(html.encode("utf-8"), "a.html")
        self.assertIn("正文内容", doc.markdown)
        self.assertNotIn("<p>", doc.markdown)

    def test_video_rejected(self):
        doc = parsers.parse(b"x", "a.mp4")
        self.assertIn("视频", doc.error)

    def test_unknown_type(self):
        doc = parsers.parse(b"x", "a.bin")
        self.assertIn("不支持", doc.error)

    def test_docx_and_xlsx(self):
        import docx
        from openpyxl import Workbook
        tmp = tempfile.mkdtemp()
        dpath = os.path.join(tmp, "a.docx")
        document = docx.Document()
        document.add_heading("报销制度", 1)
        document.add_paragraph("住宿标准为每晚五百元。")
        document.save(dpath)
        with open(dpath, "rb") as fh:
            doc = parsers.parse(fh.read(), "a.docx")
        self.assertEqual(doc.error, "")
        self.assertIn("报销制度", doc.markdown)
        self.assertIn("五百元", doc.markdown)

        xpath = os.path.join(tmp, "a.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.append(["部门", "金额"])
        ws.append(["一部", 100])
        wb.save(xpath)
        with open(xpath, "rb") as fh:
            doc = parsers.parse(fh.read(), "a.xlsx")
        self.assertEqual(doc.error, "")
        self.assertIn("部门", doc.markdown)

    def test_pdf_pages(self):
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "a.pdf")
        c = canvas.Canvas(path, pagesize=A4)
        c.drawString(60, 760, "Travel Policy")
        c.drawString(60, 730, "Hotel limit is 500 CNY per night.")
        c.showPage()
        c.drawString(60, 760, "Approval")
        c.drawString(60, 730, "Over limit needs director approval.")
        c.save()
        with open(path, "rb") as fh:
            doc = parsers.parse(fh.read(), "a.pdf")
        self.assertEqual(doc.error, "", doc.error)
        self.assertIn("<!-- page:1 -->", doc.markdown)
        self.assertIn("<!-- page:2 -->", doc.markdown)
        self.assertEqual(doc.metadata.get("pages"), 2)

    def test_epub(self):
        from ebooklib import epub
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "a.epub")
        book = epub.EpubBook()
        book.set_identifier("id1")
        book.set_title("T")
        chapter = epub.EpubHtml(title="C1", file_name="c1.xhtml", lang="zh")
        chapter.content = "<h1>第一章</h1><p>内容正文。</p>"
        book.add_item(chapter)
        book.toc = (chapter,)
        book.spine = ["nav", chapter]
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        epub.write_epub(path, book)
        with open(path, "rb") as fh:
            doc = parsers.parse(fh.read(), "a.epub")
        self.assertEqual(doc.error, "", doc.error)
        self.assertIn("第一章", doc.markdown)


if __name__ == "__main__":
    unittest.main()