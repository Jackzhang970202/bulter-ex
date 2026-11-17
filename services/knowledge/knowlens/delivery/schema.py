# -*- coding: utf-8 -*-
"""Additive schema for delivery runs (idempotent ALTERs only)."""
import json

from .. import db


def _cols(conn, table):
    return {row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)}


def _add(conn, table, columns):
    existing = _cols(conn, table)
    for name, ddl in columns:
        if name not in existing:
            conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, ddl))


def init():
    conn = db.conn()
    _add(conn, "pf_workflows", [("mode", "TEXT DEFAULT 'workflow'"),
                                ("delivery_config", "JSON DEFAULT '{}'")])
    _add(conn, "pf_agents", [("duty", "TEXT DEFAULT ''"),
                             ("rules", "TEXT DEFAULT ''"),
                             ("artifacts", "JSON DEFAULT '[]'"),
                             ("gate", "JSON DEFAULT '{}'")])
    _add(conn, "orch_tickets", [("flow_id", "TEXT DEFAULT ''"),
                                ("delivery_run_id", "TEXT DEFAULT ''"),
                                ("delivery_state", "TEXT DEFAULT ''")])
    _add(conn, "pf_runs", [("ticket_id", "TEXT DEFAULT ''"),
                           ("workspace", "JSON DEFAULT '{}'"),
                           ("current_node", "TEXT DEFAULT ''"),
                           ("flow_snapshot", "JSON DEFAULT '{}'"),
                           ("cost", "REAL DEFAULT 0"),
                           ("pause_reason", "TEXT DEFAULT ''")])
    _add(conn, "pf_run_steps", [("node_id", "TEXT DEFAULT ''"),
                                ("attempt", "INTEGER DEFAULT 0"),
                                ("rework_count", "INTEGER DEFAULT 0"),
                                ("gate_result", "TEXT DEFAULT ''"),
                                ("feedback", "TEXT DEFAULT ''"),
                                ("session_id", "TEXT DEFAULT ''"),
                                ("artifact_ids", "JSON DEFAULT '[]'"),
                                ("tokens_in", "INTEGER DEFAULT 0"),
                                ("tokens_out", "INTEGER DEFAULT 0"),
                                ("cost", "REAL DEFAULT 0"),
                                ("started_at", "TEXT DEFAULT ''"),
                                ("finished_at", "TEXT DEFAULT ''")])
    _add(conn, "pf_artifacts", [("step_id", "TEXT DEFAULT ''"),
                                ("node_id", "TEXT DEFAULT ''"),
                                ("sha256", "TEXT DEFAULT ''"),
                                ("media_type", "TEXT DEFAULT ''")])
    conn.commit()
    _seed()


ROLES = [
    ("ag_delivery_planner", "方案设计", "planner",
     "你是交付方案的规划者。只读分析，输出可执行的分步方案、影响范围、风险与验收标准。",
     ["local_grants", "local_list", "local_read", "glob", "grep",
      "knowledge_search", "todo_write"]),
    ("ag_delivery_implementer", "开发实现", "implementer",
     "你是实现者。按方案做最小改动，遵守工作区约束，完成后说明改了哪些文件以及如何验证。",
     ["local_grants", "local_list", "local_read", "local_write", "glob",
      "grep", "code_run", "code_git", "todo_write"]),
    ("ag_delivery_reviewer", "独立评审", "reviewer",
     "你是独立评审者。只读审查改动，只报告阻断问题与必要建议，不要为改动背书。",
     ["local_grants", "local_list", "local_read", "glob", "grep",
      "code_review"]),
    ("ag_delivery_tester", "测试执行", "tester",
     "你是测试执行者。只阅读与解析测试结果，不修改代码；测试由流程的脚本阶段执行。",
     ["local_grants", "local_list", "local_read", "glob", "grep"]),
]

TEMPLATES = [
    {
        "name": "代码缺陷修复",
        "description": "方案 → 确认 → 实现 → 测试 → 评审 → 验收 → 交付",
        "nodes": [
            {"id": "start", "type": "start", "next": "plan"},
            {"id": "plan", "type": "agent", "label": "方案设计",
             "agent_id": "ag_delivery_planner",
             "prompt": "分析需求，输出分步方案、影响范围、风险与验收标准。",
             "next": "confirm_plan"},
            {"id": "confirm_plan", "type": "approval", "label": "确认方案",
             "next": "implement"},
            {"id": "implement", "type": "agent", "label": "开发实现",
             "agent_id": "ag_delivery_implementer",
             "prompt": "按方案修改工作区文件，完成后说明改动与验证方式。",
             "next": "test"},
            {"id": "test", "type": "script", "label": "自动校验",
             "command": "pytest -q", "timeout": 600,
             "on_failure": "rework", "reject_to": "implement",
             "next": "review"},
            {"id": "review", "type": "agent", "label": "独立评审",
             "agent_id": "ag_delivery_reviewer",
             "prompt": "审查本次改动，只报告阻断问题与必要建议。",
             "next": "accept"},
            {"id": "accept", "type": "approval", "label": "人工验收",
             "next": "deliver"},
            {"id": "deliver", "type": "deliver", "label": "交付",
             "next": "end"},
            {"id": "end", "type": "end"},
        ],
    },
    {
        "name": "文档交付",
        "description": "大纲 → 起草 → 校验 → 验收 → 交付",
        "nodes": [
            {"id": "start", "type": "start", "next": "outline"},
            {"id": "outline", "type": "agent", "label": "大纲",
             "agent_id": "ag_delivery_planner",
             "prompt": "为文档列出大纲、读者、关键结论与素材需求。",
             "next": "draft"},
            {"id": "draft", "type": "agent", "label": "起草",
             "agent_id": "ag_delivery_implementer",
             "prompt": "按大纲起草文档，保存为工作区文件。",
             "next": "verify"},
            {"id": "verify", "type": "approval", "label": "内容校验",
             "next": "deliver"},
            {"id": "deliver", "type": "deliver", "label": "交付",
             "next": "end"},
            {"id": "end", "type": "end"},
        ],
    },
]


def _seed():
    now = db.now()
    for agent_id, name, duty, prompt, tools in ROLES:
        tool_json = json.dumps(tools, ensure_ascii=False)
        if db.one("SELECT id FROM pf_agents WHERE id=?", (agent_id,)):
            db.x("UPDATE pf_agents SET duty=?, status='published', "
                 "tool_ids=?, updated_at=? WHERE id=?",
                 (duty, tool_json, now, agent_id))
            continue
        db.x("INSERT INTO pf_agents(id,name,title,description,system_prompt,"
             "tool_ids,status,duty,version,owner_id,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
             (agent_id, name, name, duty, prompt, tool_json,
              "published", duty, 1, "u_admin", now, now))
    for template in TEMPLATES:
        name = template["name"]
        if db.one("SELECT id FROM pf_workflows WHERE name=? AND mode='delivery'",
                  (name,)):
            continue
        flow_id = "wf_delivery_" + str(abs(hash(name)) % 10 ** 8)
        db.x("INSERT OR REPLACE INTO pf_workflows(id,name,description,nodes,"
             "input_schema,kb_ids,status,version,owner_id,created_at,"
             "updated_at,mode) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
             (flow_id, name, template["description"],
              "[]",
              "[]", "[]", "published", 1, "u_admin", now, now, "delivery"))
        # store nodes through json
        db.x("UPDATE pf_workflows SET nodes=? WHERE id=?",
             (json.dumps(template["nodes"], ensure_ascii=False), flow_id))