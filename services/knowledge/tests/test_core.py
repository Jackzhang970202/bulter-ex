# -*- coding: utf-8 -*-
"""Model- and network-free core tests: text normalization and masking."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))
os.environ.setdefault("KNOWLENS_HOME",
                      tempfile.mkdtemp(prefix="knowlens-test-"))

from knowlens import privacy, qa, textutil  # noqa: E402


class TestTextUtil(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(textutil.norm_text("Hello, 世界!"), "hello世界")
        self.assertEqual(textutil.candidate_key("rule", "A B"),
                         textutil.candidate_key("rule", "a-b"))

    def test_privacy(self):
        fake_key = "sk-" + "abcdefghijkl" + "1234567890"
        s = privacy.mask(f"api_key={fake_key} 电话 13812345678 邮箱 a@b.com")
        self.assertNotIn("abcdefghijkl", s)
        self.assertNotIn("13812345678", s)
        self.assertNotIn("a@b.com", s)


class TestQAUtils(unittest.TestCase):
    def test_strip_preamble(self):
        text = "I'll inspect the docs first.\n\n【结论】可以。"
        self.assertEqual(qa._strip_preamble(text), "【结论】可以。")
        self.assertEqual(qa._strip_preamble("没有标记"), "没有标记")

    def test_small_space_skips_router_llm(self):
        docs = [{"doc_id": f"d{i}", "name": f"文档{i}", "library_id": "l",
                 "tags": [], "description": ""} for i in range(5)]
        with patch("knowlens.qa.llm.complete_json",
                   side_effect=AssertionError("router called")):
            plan = qa.route("sp", "问题", docs, "")
        self.assertEqual(plan["docs"], [d["doc_id"] for d in docs])
        self.assertEqual(plan["queries"], ["问题"])


if __name__ == "__main__":
    unittest.main()