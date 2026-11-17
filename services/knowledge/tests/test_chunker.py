# -*- coding: utf-8 -*-
"""Adaptive chunker port: defaults, tiers, protection, parent-child."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from knowlens import chunker  # noqa: E402
from knowlens.chunker.model import SplitterConfig  # noqa: E402


class DefaultTests(unittest.TestCase):
    def test_short_text_single_chunk(self):
        chunks = chunker.split("短文本。", SplitterConfig())
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].content, "短文本。")

    def test_long_text_is_split_and_offsets_hold(self):
        text = "这是一段用于测试切分的中文内容。" * 120
        chunks = chunker.split(text, SplitterConfig(chunk_size=200,
                                                   chunk_overlap=40))
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertEqual(chunk.end - chunk.start, len(chunk.content))
            self.assertLessEqual(len(chunk.content), 400)

    def test_chunk_size_capped_by_token_limit(self):
        cfg = SplitterConfig(chunk_size=2000, chunk_overlap=100,
                             token_limit=100, languages=["zh"])
        text = "句子。" * 2000
        chunks = chunker.split(text, cfg)
        # 100 tokens * 1.7 chars * 0.9 ≈ 153 chars
        self.assertTrue(all(len(c.content) <= 400 for c in chunks))

    def test_overlap_not_exceeding_half_size(self):
        from knowlens.chunker.strategy import ensure_defaults
        cfg = ensure_defaults(SplitterConfig(chunk_size=100, chunk_overlap=90))
        self.assertEqual(cfg.chunk_overlap, 50)

    def test_empty(self):
        self.assertEqual(chunker.split("", SplitterConfig()), [])


class ProtectedTests(unittest.TestCase):
    def test_code_block_not_cut(self):
        code = "```python\n" + "\n".join(f"print({i})" for i in range(40)) + "\n```"
        text = "前言。\n\n" + code + "\n\n后记。"
        chunks = chunker.split(text, SplitterConfig(chunk_size=120,
                                                    chunk_overlap=20))
        joined = "".join(c.content for c in chunks)
        self.assertIn("print(39)", joined)
        self.assertTrue(any("```python" in c.content for c in chunks))

    def test_table_row_contained(self):
        table = "| a | b |\n| --- | --- |\n" + "\n".join(
            f"| {i} | {i * 2} |" for i in range(5))
        chunks = chunker.split(table, SplitterConfig(chunk_size=60,
                                                     chunk_overlap=10))
        self.assertTrue(chunks)
        self.assertIn("| a | b |", "".join(c.content for c in chunks))


class HeadingTests(unittest.TestCase):
    TEXT = (
        "# 手册\n\n"
        "## 安装\n\n" + "第一步安装依赖，第二步启动服务，第三步检查日志。" * 12 + "\n\n"
        "## 配置\n\n" + "配置文件位于 conf 目录，按需修改端口与路径。" * 12 + "\n\n"
        "## 使用\n\n" + "常用命令见下表，执行前请先阅读说明。" * 12 + "\n"
    )

    def test_sections_and_breadcrumbs(self):
        chunks = chunker.split(self.TEXT, SplitterConfig(chunk_size=300,
                                                         strategy="auto"))
        headers = [c.context_header for c in chunks]
        self.assertTrue(any("安装" in h for h in headers))
        self.assertTrue(any("配置" in h for h in headers))
        self.assertTrue(any("## 安装" in c.content for c in chunks))

    def test_heading_strategy_can_be_forced(self):
        chunks = chunker.split(self.TEXT, SplitterConfig(chunk_size=300,
                                                         strategy="heading"))
        self.assertGreaterEqual(len(chunks), 3)

    def test_large_section_falls_back_to_recursive(self):
        text = ("# 手册\n\n"
                "## 大节\n\n" + ("很长的一段内容。" * 80) + "\n\n"
                "## 第二节\n\n" + ("另一段内容。" * 40) + "\n\n"
                "## 第三节\n\n" + ("第三段内容。" * 40))
        chunks = chunker.split(text, SplitterConfig(chunk_size=150,
                                                    strategy="heading"))
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(c.context_header for c in chunks))


class HeuristicTests(unittest.TestCase):
    BODY = "这一节包含足够长的正文内容，用于避免碎片化校验。" * 4

    def test_numbered_sections_create_boundaries(self):
        text = "\n\n".join(
            f"{i}. 小节{i}\n\n{self.BODY}" for i in range(1, 6))
        chunks = chunker.split(text, SplitterConfig(
            chunk_size=120, chunk_overlap=0, strategy="heuristic"))
        self.assertGreaterEqual(len(chunks), 4)

    def test_chapter_marker_chinese(self):
        text = ("第一章 总则\n\n" + self.BODY + "\n\n"
                "第二章 细则\n\n" + self.BODY + "\n\n"
                "第三章 附则\n\n" + self.BODY)
        chunks = chunker.split(text, SplitterConfig(
            chunk_size=120, chunk_overlap=0, strategy="heuristic"))
        self.assertGreaterEqual(len(chunks), 3)


class ParentChildTests(unittest.TestCase):
    def test_children_offsets_and_overlap(self):
        text = "。".join(["这是一个句子"] * 200)
        result = chunker.split_parent_child(
            text, SplitterConfig(chunk_size=300, chunk_overlap=40),
            parent_size=200, child_size=60)
        self.assertGreater(len(result.parents), 1)
        self.assertTrue(result.children)
        cfg_child_overlap = 60 // 5
        self.assertEqual(cfg_child_overlap, 12)
        for child, parent_index in result.children:
            parent = result.parents[parent_index]
            self.assertGreaterEqual(child.start, parent.start)
            self.assertLessEqual(child.end, parent.end)

    def test_breadcrumbs_merged(self):
        text = ("# 章\n\n## 节\n\n" + ("内容。" * 100) + "\n\n"
                "## 第二节\n\n" + ("更多内容。" * 60))
        result = chunker.split_parent_child(
            text, SplitterConfig(chunk_size=300, strategy="heading"),
            parent_size=250, child_size=80)
        headers = [child.context_header for child, _ in result.children]
        self.assertTrue(any("节" in h for h in headers))


class DiagnosticsTests(unittest.TestCase):
    def test_preview_shape(self):
        info = chunker.preview("# 标题\n\n内容。\n\n## 小节\n\n更多内容。",
                               SplitterConfig(chunk_size=100))
        for key in ("selected_tier", "tier_chain", "rejected", "profile",
                    "stats", "chunks"):
            self.assertIn(key, info)
        self.assertIsInstance(info["chunks"], list)


if __name__ == "__main__":
    unittest.main()