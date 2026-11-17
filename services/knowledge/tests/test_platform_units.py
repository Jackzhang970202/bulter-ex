# -*- coding: utf-8 -*-
"""Unit tests for platform primitives (no server, no network)."""
import datetime as dt
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-unit-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens.platform import (designer, excel, external, llm_client,
                               runtime, scheduler, services, skills, tools,
                               webingest, workflows)  # noqa: E402


class ModelTests(unittest.TestCase):
    def test_suffix_normalisation(self):
        self.assertEqual(llm_client.normalize_model("qwen3.8-flash[1m]"),
                         "qwen3.8-flash")
        self.assertEqual(llm_client.normalize_model(" glm-5.3 "), "glm-5.3")
        self.assertEqual(llm_client.normalize_model("deepseek-v4[128k]"),
                         "deepseek-v4")

    def test_stub_stream_contract(self):
        os.environ["KNOWLENS_LLM_STUB"] = "1"
        events = list(llm_client.stream([
            {"role": "user", "content": "你好"}]))
        types = [e["type"] for e in events]
        self.assertIn("delta", types)
        self.assertEqual(types[-1], "done")
        text = "".join(e.get("text", "") for e in events if e["type"] == "delta")
        self.assertIn("你好", text)


class ToolTests(unittest.TestCase):
    def test_calculator(self):
        self.assertEqual(tools.safe_eval("2*(3+4)"), 14)
        self.assertEqual(tools.safe_eval("round(2.345, 2)"), 2.35)

    def test_calculator_rejects_code(self):
        for expr in ("__import__('os').system('x')", "open('x')",
                     "a + 1", "exec('x')"):
            with self.assertRaises(Exception):
                tools.safe_eval(expr)

    def test_json_query(self):
        data = {"a": {"b": [{"c": 42}]}}
        self.assertEqual(tools.json_path(data, "a.b.0.c"), 42)

    def test_ssrf_guard_blocks_private(self):
        for url in ("http://127.0.0.1/x", "http://localhost/x",
                    "http://192.168.1.2/x", "file:///etc/passwd"):
            with self.assertRaises(Exception):
                tools.safe_url(url)

    def test_safe_join(self):
        root = tempfile.mkdtemp()
        self.assertTrue(tools.safe_join(root, "a/b.txt").endswith("b.txt"))
        for bad in ("../x", "a/../../x", os.path.abspath("x")):
            with self.assertRaises(Exception):
                tools.safe_join(root, bad)

    def test_delegation_depth_guard(self):
        result = tools.execute("call_agent",
                               {"agent_id": "ag_x", "message": "hi"},
                               {"delegation_depth": 2})
        self.assertIn("error", result)

    def test_script_ops(self):
        self.assertEqual(tools.run_script("template",
                         {"template": "hi {name}", "vars": {"name": "x"}})
                         ["result"], {"result": "hi x"})
        self.assertEqual(tools.run_script("json_query",
                         {"data": '{"a":1}', "path": "a"})["result"], 1)
        self.assertIn("error", tools.run_script("nope", {}))


class CronTests(unittest.TestCase):
    def test_next_daily(self):
        after = dt.datetime(2026, 10, 26, 10, 30)
        nxt = scheduler.compute_next("0 9 * * *", after)
        self.assertEqual(nxt, dt.datetime(2026, 10, 27, 9, 0))

    def test_same_day(self):
        after = dt.datetime(2026, 10, 26, 8, 0)
        self.assertEqual(scheduler.compute_next("0 9 * * *", after),
                         dt.datetime(2026, 10, 26, 9, 0))

    def test_step_and_list(self):
        after = dt.datetime(2026, 10, 26, 9, 1)
        self.assertEqual(scheduler.compute_next("*/15 * * * *", after),
                         dt.datetime(2026, 10, 26, 9, 15))
        after = dt.datetime(2026, 10, 26, 9, 1)
        self.assertEqual(scheduler.compute_next("0 9,18 * * *", after),
                         dt.datetime(2026, 10, 26, 18, 0))

    def test_day_or_weekday_semantics(self):
        # 2026-01-01 is Thursday; the next Monday is 2026-01-05.
        after = dt.datetime(2026, 1, 2, 10, 0)
        self.assertEqual(scheduler.compute_next("0 9 1 * 1", after),
                         dt.datetime(2026, 1, 5, 9, 0))

    def test_invalid(self):
        for cron in ("", "* * *", "60 * * * *", "x y z a b"):
            with self.assertRaises(Exception):
                scheduler.parse(cron)


class WebIngestTests(unittest.TestCase):
    def test_extract_prefers_article_and_drops_chrome(self):
        html = """<html><head><title>测试文章</title></head><body>
          <nav>导航项</nav><script>alert(1)</script>
          <article><h1>标题</h1><p>第一段正文内容，足够长以通过阈值检测。</p>
          <p>第二段正文内容，继续补充一些文字。</p></article>
          <footer>页脚</footer></body></html>"""
        title, md = webingest.extract(html, "https://example.com/a")
        self.assertTrue(title in ("测试文章", "标题"))
        self.assertIn("第一段正文", md)
        self.assertNotIn("alert(1)", md)
        fb_title, fb_md = webingest._fallback(html)
        self.assertEqual(fb_title, "测试文章")
        self.assertNotIn("导航项", fb_md)
        self.assertNotIn("页脚", fb_md)

    def test_fallback_extractor_keeps_lists(self):
        html = ("<html><title>T</title><body><h2>小节</h2>"
                "<ul><li>甲</li><li>乙</li></ul><p>段落</p></body></html>")
        title, md = webingest._fallback(html)
        self.assertEqual(title, "T")
        self.assertIn("## 小节", md)
        self.assertIn("- 甲", md)


class SecurityRegressionTests(unittest.TestCase):
    def test_high_risk_tool_gate(self):
        self.assertFalse(runtime.tool_allowed("file_read", "u_viewer"))
        self.assertTrue(runtime.tool_allowed("calculator", "u_viewer"))
        self.assertTrue(runtime.tool_allowed("file_read", "u_admin"))

    def test_temperature_zero_preserved(self):
        self.assertEqual(runtime._temperature(0), 0.0)
        self.assertEqual(runtime._temperature(None), 0.2)
        self.assertEqual(runtime._temperature(0.7), 0.7)

    def test_redirect_to_private_is_rejected_before_fetch(self):
        from unittest.mock import patch

        class Fake:
            status_code = 302
            headers = {"location": "http://127.0.0.1:8633/api/status"}

            def close(self):
                pass

        with patch("knowlens.platform.webingest.requests.get",
                   return_value=Fake()) as getter:
            with self.assertRaises(Exception):
                webingest.fetch_page("https://1.1.1.1/page")
            self.assertEqual(getter.call_count, 1)

    def test_import_url_blocks_loopback(self):
        from knowlens.platform import skills
        row, error = skills.import_url("http://127.0.0.1:8633/api/status")
        self.assertIsNone(row)
        self.assertIn("不允许", error)


class ExcelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pandas as pd
        cls.tmp = tempfile.mkdtemp(prefix="kp-xl-")
        cls.path = os.path.join(cls.tmp, "sales.xlsx")
        with pd.ExcelWriter(cls.path) as writer:
            pd.DataFrame({"月份": ["1月", "2月"],
                          "销售额": [100, 150]}).to_excel(
                writer, sheet_name="销售", index=False)

    def test_profile_and_run(self):
        prof = excel.profile_public("fa_unit", self.path)
        self.assertEqual(prof["sheets"][0]["name"], "销售")
        self.assertEqual(prof["sheets"][0]["rows"], 2)
        data = excel.profile("fa_unit", self.path)
        files = [s["file"] for s in data["sheets"]]
        meta = [{"sheet": s["sheet"], "columns": s["columns"],
                 "row_count": s["row_count"]} for s in data["sheets"]]
        run = excel.run_code(
            "df = pd.read_excel(FILE_LIST[0])\n"
            "RESULT = int(pd.to_numeric(df['销售额']).sum())", files, meta)
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["result"], 250)

    def test_chinese_result_is_not_mojibake(self):
        # -I ignores PYTHON* env vars; the child must still emit UTF-8.
        run = excel.run_code(
            "df = pd.read_excel(FILE_LIST[0])\n"
            "RESULT = {'first': str(df['月份'].iloc[0]), 'sum': 250}",
            [self.path], [])
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["result"]["first"], "1月")

    def test_code_guard_blocks_dangerous_input(self):
        for code in ("import os", "open('x')",
                     "pd.read_csv('http://evil')", "df.__class__",
                     "async def f(): pass", "class X: pass"):
            with self.assertRaises(Exception):
                excel.validate_code(code)

    def test_simple_function_allowed(self):
        tree = excel.validate_code(
            "def pick(value):\n    return int(value)\nRESULT = pick(3)")
        self.assertIsNotNone(tree)

    def test_suggestions(self):
        items = excel.suggestions("fa_unit", self.path)
        self.assertTrue(items)
        self.assertLessEqual(len(items), 6)


class DesignerTests(unittest.TestCase):
    def test_workflow_draft_valid(self):
        from unittest.mock import patch
        payload = {"name": "AI流程", "description": "d",
                   "summary": "先检索再回答", "questions": ["发给谁？"],
                   "nodes": [
                       {"id": "start", "type": "start", "next": "a"},
                       {"id": "a", "type": "llm", "next": "end",
                        "config": {"prompt": "{input}"}},
                       {"id": "end", "type": "end"}]}
        with patch("knowlens.platform.llm_client.complete",
                   return_value={"text": __import__("json").dumps(payload)}):
            result = designer.draft("workflow", "做一个流程")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["draft"]["name"], "AI流程")
        self.assertEqual(result["questions"], ["发给谁？"])

    def test_chat_updates_draft(self):
        from unittest.mock import patch
        payload = {"reply": "已调整", "changes": ["移动审批"],
                   "ready": True,
                   "draft": {"name": "对话草稿", "nodes": [
                       {"id": "start", "type": "start", "next": "a"},
                       {"id": "a", "type": "llm", "next": "end",
                        "config": {"prompt": "{input}"}},
                       {"id": "end", "type": "end"}]}}
        with patch("knowlens.platform.llm_client.complete",
                   return_value={"text": __import__("json").dumps(payload)}):
            result = designer.chat("workflow", [
                {"role": "user", "content": "做一个流程"}], None)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["reply"], "已调整")
        self.assertIn("移动审批", result["changes"])
        self.assertEqual(result["draft"]["name"], "对话草稿")

    def test_workflow_draft_invalid(self):
        from unittest.mock import patch
        payload = {"name": "坏流程", "nodes": [{"id": "a", "type": "llm"}]}
        with patch("knowlens.platform.llm_client.complete",
                   return_value={"text": __import__("json").dumps(payload)}):
            result = designer.draft("workflow", "x")
        self.assertFalse(result["ok"])


class ExternalRuntimeTests(unittest.TestCase):
    def test_map_events(self):
        state = {"text": "", "session_id": ""}
        delta = external.map_event({"type": "content", "content": "你好"}, state)
        self.assertEqual(delta["type"], "delta")
        self.assertEqual(state["text"], "你好")
        result = external.map_event({"type": "done", "session_id": "s1"}, state)
        self.assertEqual(result["type"], "result")
        self.assertEqual(result["session_id"], "s1")
        self.assertEqual(result["output"], "你好")

    def test_map_error(self):
        event = external.map_event({"type": "error", "content": "boom"},
                                   {"text": ""})
        self.assertEqual(event["type"], "error")
        self.assertIn("boom", event["message"])


class SkillPackageTests(unittest.TestCase):
    def test_download_package(self):
        from unittest.mock import patch
        import shutil

        class Fake:
            status_code = 200
            content = b"# skill\nhello"

        entry = {
            "raw_url": "https://raw.githubusercontent.com/o/r/main/skills/demo/SKILL.md",
            "source_url": "https://github.com/o/r/blob/main/skills/demo/SKILL.md",
        }
        tree = [
            {"type": "blob", "path": "skills/demo/SKILL.md"},
            {"type": "blob", "path": "skills/demo/scripts/run.py"},
            {"type": "blob", "path": "skills/other/SKILL.md"},
        ]
        with patch("knowlens.platform.skills._github_tree",
                   return_value=tree),                 patch("knowlens.platform.skills.requests.get",
                      return_value=Fake()):
            files = skills._download_package(entry, "sk_unit")
        paths = [f["path"] for f in files]
        self.assertIn("SKILL.md", paths)
        self.assertIn("scripts/run.py", paths)
        self.assertNotIn("../SKILL.md", paths)
        folder = os.path.join(skills.SKILLS_ROOT, "sk_unit")
        self.assertTrue(os.path.exists(os.path.join(folder, "manifest.json")))
        shutil.rmtree(folder, ignore_errors=True)


class WorkflowTests(unittest.TestCase):
    def test_validate(self):
        self.assertTrue(workflows.validate([]))
        bad = [{"id": "a", "type": "start", "next": "missing"}]
        self.assertTrue(any("missing" in e for e in workflows.validate(bad)))
        ok = [{"id": "s", "type": "start", "next": "e"},
              {"id": "e", "type": "end"}]
        self.assertEqual(workflows.validate(ok), [])

    def test_cycle_detected(self):
        nodes = [
            {"id": "s", "type": "start", "next": "a"},
            {"id": "a", "type": "llm", "next": "b"},
            {"id": "b", "type": "llm", "next": "a"},
            {"id": "end", "type": "end"},
        ]
        errors = workflows.validate(nodes)
        self.assertTrue(any("环" in e for e in errors), errors)

    def test_end_must_be_reachable(self):
        nodes = [
            {"id": "s", "type": "start", "next": "a"},
            {"id": "a", "type": "llm"},
            {"id": "end", "type": "end"},
        ]
        errors = workflows.validate(nodes)
        self.assertTrue(any("无法到达 end" in e for e in errors), errors)

    def test_condition_requires_branches(self):
        nodes = [
            {"id": "s", "type": "start", "next": "c"},
            {"id": "c", "type": "condition", "next": "end"},
            {"id": "end", "type": "end"},
        ]
        errors = workflows.validate(nodes)
        self.assertTrue(any("branches.true" in e for e in errors), errors)

    def test_condition(self):
        self.assertTrue(workflows.eval_condition(
            "len(input) > 3", {"input": "hello"}))
        self.assertTrue(workflows.eval_condition(
            "contains(input, 'askbi')", {"input": "AskBI 升级"}))
        self.assertFalse(workflows.eval_condition(
            "input == 'x'", {"input": "y"}))
        with self.assertRaises(Exception):
            workflows.eval_condition("__import__('os')", {"input": "x"})


class StateMachineTests(unittest.TestCase):
    def test_editor_cannot_publish(self):
        status, error = services.transition("review", "approve", "editor")
        self.assertIsNone(status)
        self.assertIn("管理员", error)

    def test_admin_publish(self):
        self.assertEqual(services.transition("review", "approve", "admin")[0],
                         "published")

    def test_invalid_transition(self):
        self.assertIsNone(services.transition("draft", "approve", "admin")[0])


class SearchHelpersTests(unittest.TestCase):
    def test_keywords_and_score(self):
        terms = services.keywords("AskBI 升级方案")
        self.assertIn("askbi", terms)
        self.assertGreater(services.score_text("升级", "AskBI 升级方案"), 0)

    def test_page(self):
        rows = list(range(70))
        out = services.page(rows, limit=10, offset=5)
        self.assertEqual(out["total"], 70)
        self.assertEqual(out["items"][0], 5)
        self.assertEqual(len(out["items"]), 10)

    def test_tags(self):
        self.assertEqual(services.parse_tags("a, b，c;d"),
                         ["a", "b", "c", "d"])


class KB2Tests(unittest.TestCase):
    """Chunk-level knowledge base: chunking, ingestion, FTS5 retrieval."""

    @classmethod
    def setUpClass(cls):
        from knowlens import db, kb2
        from knowlens.kb2 import engine as kb2_engine
        db.init()
        kb2.init()
        cls.engine = kb2_engine
        cls.base = kb2_engine.create_base("单测分块库", "unit", 120, 20)

    def _wait(self, kid, timeout=15):
        import time
        end = time.time() + timeout
        while time.time() < end:
            row = self.engine.db.one(
                "SELECT status,error FROM kb2_knowledges WHERE id=?", (kid,))
            if row["status"] in ("ready", "failed"):
                return row
            time.sleep(0.05)
        return {"status": "timeout", "error": ""}

    def test_chunk_markdown_heading_and_page(self):
        md = "# 报销制度\n\n员工出差需在十日内提交报销单据。\n\n" \
             "<!-- page:3 -->\n\n## 审批\n\n金额超过一万元需总监审批。"
        page_map = [(md.index("。\n\n") + 1, 1), (len(md), 3)]
        rows = self.engine.chunk_markdown(md, size=200, overlap=20,
                                          page_map=page_map)
        self.assertGreaterEqual(len(rows), 2)
        self.assertEqual(rows[0]["heading"], "报销制度")
        self.assertIn("报销", rows[0]["content"])
        self.assertTrue(any(r["page"] == 3 for r in rows))

    def test_page_boundary_flushes_chunk(self):
        md = ("<!-- page:0 -->\n\n甲段落内容。\n\n<!-- page:1 -->\n\n"
              "乙段落内容。\n\n<!-- page:2 -->\n\n丙段落内容。")
        page_map = [(md.index("<!-- page:1 -->"), 1),
                    (md.index("<!-- page:2 -->"), 2), (len(md), 3)]
        rows = self.engine.chunk_markdown(md, size=200, overlap=20,
                                          page_map=page_map)
        self.assertEqual([r["page"] for r in rows], [1, 2, 3])

    def test_chunk_respects_size(self):
        md = "。".join(["这是一句比较长的测试语句用来验证切块大小"] * 40)
        rows = self.engine.chunk_markdown(md, size=100, overlap=10)
        self.assertGreater(len(rows), 1)
        self.assertTrue(all(len(r["content"]) <= 220 for r in rows))

    def test_overlap_present(self):
        md = "甲" * 200
        rows = self.engine.chunk_markdown(md, size=60, overlap=20)
        self.assertGreaterEqual(len(rows), 3)
        self.assertEqual(rows[1]["content"][:20], rows[0]["content"][-20:])
        self.assertEqual(rows[2]["content"][:20], rows[1]["content"][-20:])

    def test_upload_txt_search_and_delete(self):
        text = ("研发费用报销制度\n\n"
                "第十条 研发人员的差旅费用按实际发生额报销。\n\n"
                "第十一条 研发采购需提供三家比价记录。")
        row, err = self.engine.add_file(
            self.base["id"], "burden.txt", text.encode("utf-8"), "u_test")
        self.assertEqual(err, "")
        self.assertTrue(row and row["id"])
        state = self._wait(row["id"])
        self.assertEqual(state["status"], "ready", state)
        hits = self.engine.search(self.base["id"], "研发费用", 5)
        self.assertTrue(hits, "中文子串检索应该有命中")
        self.assertIn("研发", hits[0]["content"])
        self.assertEqual(hits[0]["doc"], "burden.txt")
        # chunk list and delete cascade
        chunks = self.engine.chunks(row["id"])
        self.assertGreaterEqual(len(chunks), 1)
        self.assertTrue(self.engine.delete_doc(row["id"]))
        left = self.engine.db.one(
            "SELECT COUNT(*) c FROM kb2_chunks WHERE knowledge_id=?",
            (row["id"],))["c"]
        self.assertEqual(left, 0)
        self.assertEqual(self.engine.search(self.base["id"], "研发费用", 5), [])

    def test_long_question_finds_tail_terms(self):
        # A long question must not lose its tail when terms are sampled.
        row, _ = self.engine.add_file(
            self.base["id"], "long.txt",
            "研发采购需提供三家比价记录。".encode("utf-8"), "u_test")
        self._wait(row["id"])
        text = self.engine.chunk_markdown(
            "研发采购需提供三家比价记录。", 200, 20)[0]["content"]
        self.assertIn("比价", text)
        hits = self.engine.search(
            self.base["id"],
            "本月销售额最高的部门是哪个？研发采购需要几家比价记录", 5)
        self.assertTrue(any("比价" in h["content"] for h in hits), hits)
        self.engine.delete_doc(row["id"])

    def test_csv_gbk_parse(self):
        path = os.path.join(tempfile.mkdtemp(prefix="kp-kb2-"), "数据.csv")
        with open(path, "w", encoding="gb18030") as fh:
            fh.write("月份,销售额\n1月,100\n2月,150\n")
        md, page_map = self.engine.parse_file(path, "数据.csv")
        self.assertIn("销售额", md)
        self.assertIn("| 1月 | 100 |", md)
        self.assertEqual(page_map, [])

    def test_duplicate_upload_rejected(self):
        data = "重复上传的内容。".encode("utf-8")
        row, err = self.engine.add_file(
            self.base["id"], "dup.txt", data, "u_test")
        self.assertEqual(err, "")
        self._wait(row["id"])
        again, err2 = self.engine.add_file(
            self.base["id"], "dup.txt", data, "u_test")
        self.assertIsNone(again)
        self.assertIn("已存在", err2)
        self.engine.delete_doc(row["id"])

    def test_disable_document_hides_chunks(self):
        row, _ = self.engine.add_file(
            self.base["id"], "off.txt",
            "停用测试内容：报销额度上限。".encode("utf-8"), "u_test")
        self._wait(row["id"])
        self.assertTrue(self.engine.search(self.base["id"], "报销额度", 5))
        self.engine.update_doc(row["id"], enabled=False)
        self.assertEqual(self.engine.search(self.base["id"], "报销额度", 5), [])
        self.engine.update_doc(row["id"], enabled=True, tags=["制度", "财务"])
        doc = self.engine.db.one(
            "SELECT tags FROM kb2_knowledges WHERE id=?", (row["id"],))
        self.assertIn("制度", doc["tags"])
        self.assertTrue(self.engine.search(self.base["id"], "报销额度", 5))
        self.engine.delete_doc(row["id"])

    def test_chunk_toggle(self):
        row, _ = self.engine.add_file(
            self.base["id"], "ct.txt",
            "分块停用测试：专项预算。".encode("utf-8"), "u_test")
        self._wait(row["id"])
        chunk = self.engine.chunks(row["id"])[0]
        self.engine.set_chunk_enabled(chunk["id"], False)
        self.assertEqual(self.engine.search(self.base["id"], "专项预算", 5), [])
        self.engine.set_chunk_enabled(chunk["id"], True)
        self.assertTrue(self.engine.search(self.base["id"], "专项预算", 5))
        self.engine.delete_doc(row["id"])

    def test_reindex_with_new_chunk_size(self):
        row, _ = self.engine.add_file(
            self.base["id"], "rx.txt",
            ("长文本句子用于验证重新切块。" * 30).encode("utf-8"), "u_test")
        self._wait(row["id"])
        before = len(self.engine.chunks(row["id"]))
        self.engine.update_base(self.base["id"], chunk_size=60)
        self.engine.reindex_doc(row["id"])
        self._wait(row["id"], timeout=20)
        after = len(self.engine.chunks(row["id"]))
        self.assertGreater(after, before)
        self.engine.update_base(self.base["id"], chunk_size=120)
        self.engine.delete_doc(row["id"])

    def test_numbers_do_not_cross_match(self):
        row, _ = self.engine.add_file(
            self.base["id"], "num.txt",
            "住宿标准为每晚五百元。".encode("utf-8"), "u_test")
        self._wait(row["id"])
        # 八百 must not be answered by 五百
        self.assertEqual(self.engine.search(self.base["id"], "八百元", 5), [])
        # but digit and Chinese forms bridge
        self.assertTrue(self.engine.search(self.base["id"], "500元", 5))
        self.assertTrue(self.engine.search(self.base["id"], "五百元", 5))
        self.engine.delete_doc(row["id"])

    def test_validity_window_filters_hits(self):
        row, _ = self.engine.add_file(
            self.base["id"], "valid.txt",
            "有效期测试：门禁规则。".encode("utf-8"), "u_test")
        self._wait(row["id"])
        self.engine.update_doc(row["id"], valid_from="2026-01-01",
                               valid_to="2026-12-31")
        self.assertTrue(self.engine.search(self.base["id"], "门禁规则", 5,
                                           day="2026-06-01"))
        self.assertEqual(self.engine.search(self.base["id"], "门禁规则", 5,
                                            day="2027-01-01"), [])
        self.engine.update_doc(row["id"], valid_from="2026-06-01")
        self.assertEqual(self.engine.search(self.base["id"], "门禁规则", 5,
                                            day="2026-05-31"), [])
        self.engine.delete_doc(row["id"])

    def test_new_version_and_rollback(self):
        row, _ = self.engine.add_file(
            self.base["id"], "ver.txt",
            "版本一：旧的报销口径。".encode("utf-8"), "u_test")
        self._wait(row["id"])
        self.assertTrue(self.engine.search(self.base["id"], "旧的报销口径", 5))
        updated, err = self.engine.add_version(
            row["id"], "ver.txt",
            "版本二：新的报销口径。".encode("utf-8"), "u_test")
        self.assertEqual(err, "")
        self.assertEqual(updated["version"], 2)
        self._wait(row["id"])
        self.assertTrue(self.engine.search(self.base["id"], "新的报销口径", 5))
        versions = self.engine.list_versions(row["id"])
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["version"], 1)
        back, err2 = self.engine.rollback(row["id"], 1)
        self.assertEqual(err2, "")
        self.assertEqual(back["version"], 3)
        self._wait(row["id"])
        self.assertTrue(self.engine.search(self.base["id"], "旧的报销口径", 5))
        self.engine.delete_doc(row["id"])

    def test_unsupported_type_reports_error(self):
        row, _ = self.engine.add_file(
            self.base["id"], "a.unknownext", b"x", "u_test")
        state = self._wait(row["id"])
        self.assertEqual(state["status"], "failed")
        self.engine.delete_doc(row["id"])


class NumberParsingTests(unittest.TestCase):
    def test_chinese_to_int(self):
        from knowlens.kb2 import engine
        for text, value in (("五百", 500), ("十五", 15), ("一百二十", 120),
                            ("两万", 20000), ("一千零一", 1001)):
            self.assertEqual(engine.cn_to_int(text), value, text)

    def test_int_to_chinese(self):
        from knowlens.kb2 import engine
        for value, text in ((500, "五百"), (15, "十五"), (120, "一百二十"),
                            (20000, "二万"), (1001, "一千零一")):
            self.assertEqual(engine.int_to_cn(value), text)

    def test_numbers_in_unifies_forms(self):
        from knowlens.kb2 import engine
        self.assertEqual(engine.numbers_in("每晚500元"), {500.0})
        self.assertEqual(engine.numbers_in("每晚五百元"), {500.0})


class ContextTests(unittest.TestCase):
    """Knowledge bases attach to every module through one context layer."""

    @classmethod
    def setUpClass(cls):
        from knowlens import db, kb2
        from knowlens.kb2 import engine as kb2_engine
        db.init()
        kb2.init()
        cls.engine = kb2_engine
        cls.base = kb2_engine.create_base("口径库", "unit", 200, 30)
        text = ("差旅报销制度\n\n"
                "住宿标准为一线城市每晚五百元，其他城市三百元。\n\n"
                "研发采购需提供三家比价记录。")
        row, _ = kb2_engine.add_file(cls.base["id"], "差旅.md",
                                     text.encode("utf-8"), "u_test")
        import time
        for _ in range(200):
            st = kb2_engine.db.one(
                "SELECT status FROM kb2_knowledges WHERE id=?", (row["id"],))
            if st["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)

    def test_plan_modes(self):
        from knowlens.platform import context
        self.assertEqual(context.plan("q", [], [])["mode"], "none")
        self.assertEqual(context.plan("q", ["kb"], [])["mode"], "kb")
        self.assertEqual(context.plan("q", [], ["f"])["mode"], "excel")
        both = context.plan("差旅标准是多少", ["kb"], ["f"])
        self.assertEqual(both["mode"], "both")
        self.assertTrue(both["use_kb"] and both["use_excel"])

    def test_classify(self):
        from knowlens.platform import context
        self.assertEqual(context.classify("本月销售额排名前五"), "data")
        self.assertEqual(context.classify("报销制度怎么规定"), "policy")
        self.assertEqual(context.classify("按制度口径统计超标金额"), "mixed")

    def test_retrieve_and_render(self):
        from knowlens.platform import context
        hits = context.retrieve("住宿标准", kb_ids=[self.base["id"]])
        self.assertTrue(hits)
        self.assertEqual(hits[0]["source"], "kb2")
        self.assertIn("五百元", hits[0]["content"])
        kept, text = context.render(hits)
        self.assertIn("差旅.md", text)
        self.assertEqual(len(kept), len(hits))
        cites = context.citations(kept)
        self.assertEqual(cites[0]["base"], "口径库")

    def test_agent_system_includes_kb(self):
        from knowlens.platform import runtime, services
        agent = {"id": "ag_unit", "name": "t", "system_prompt": "",
                 "space_id": "", "library_ids": "[]",
                 "kb_ids": services.jdump([self.base["id"]]),
                 "skill_ids": "[]", "memory_enabled": 0}
        system, snippets, _, _, _ = runtime.build_system(
            agent, "u_test", "住宿标准")
        self.assertIn("## 知识检索结果", system)
        self.assertIn("五百元", system)
        self.assertTrue(snippets)

    def test_agent_without_kb_has_no_kb_block(self):
        from knowlens.platform import runtime
        agent = {"id": "ag_unit2", "name": "t", "system_prompt": "",
                 "space_id": "", "library_ids": "[]", "kb_ids": "[]",
                 "skill_ids": "[]", "memory_enabled": 0}
        system, snippets, _, _, _ = runtime.build_system(
            agent, "u_test", "住宿标准")
        self.assertNotIn("## 知识检索结果", system)
        self.assertEqual(snippets, [])


if __name__ == "__main__":
    unittest.main()