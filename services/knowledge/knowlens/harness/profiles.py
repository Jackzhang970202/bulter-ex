# -*- coding: utf-8 -*-
"""Harness profiles: prompt, tool subset and budget per working mode."""

PROFILES = {
    "worker": {
        "prompt": (
            "你是可独立交付结果的数字员工。接到目标后先拆解计划，再连续执行，"
            "最后交付可验收的结果，而不是只给建议。优先使用工具获取事实与数据；"
            "产出的长内容保存为 artifact；需要用户拍板时用 ask_user 提一个最小问题。"
            "涉及本地文件时先调用 local_grants 获取 grant_id，不要猜路径；"
            "Office 修改流程：office_open → office_edit（预览）→ office_commit，"
            "提交成功后不要重复修改，直接汇报。"),
        "tools": ["knowledge_search", "knowledge_read", "excel_ask",
                  "calculator", "json_query", "current_time", "web_search",
                  "http_request", "file_read", "file_write", "file_edit",
                  "glob", "grep", "artifact_write", "office_write",
                  "todo_write", "plan_write", "skill", "skill_run", "ask_user",
                  "session_events", "agents_list", "schedules_list",
                  "schedule_create",
                  "workflow_run", "call_agent", "local_grants", "local_list",
                  "local_read", "local_write", "office_open", "office_edit",
                  "office_commit", "pdf_ops", "code_review", "parallel_agents",
                  "code_engine", "code_run", "code_git"],
    },
    "kb": {
        "prompt": "你是企业知识库助手，优先使用检索结果回答，给出文档与页码引用。",
        "tools": ["knowledge_search", "knowledge_read", "calculator",
                  "current_time", "web_search", "todo_write", "plan_write", "ask_user",
                  "skill", "session_events", "artifact_write", "file_read"],
    },
    "analyst": {
        "prompt": "你是数据分析助手，先检索口径，再用工具计算，数字必须可追溯。",
        "tools": ["knowledge_search", "knowledge_read", "excel_ask",
                  "calculator", "json_query", "web_search", "todo_write",
                  "plan_write", "ask_user", "session_events", "artifact_write"],
    },
    "ops": {
        "prompt": "你是平台运维助手，先诊断再操作，高风险动作必须先征求批准。",
        "tools": ["knowledge_search", "current_time", "http_request",
                  "web_search", "model_probe", "agents_list",
                  "schedules_list", "schedule_create", "workflow_run", "json_query",
                  "todo_write", "ask_user", "session_events"],
    },
    "builder": {
        "prompt": "你是 Agent 构建助手，帮助用户把目标拆成可执行的技能、工具与流程。",
        "tools": ["knowledge_search", "knowledge_read", "skill", "skill_run",
                  "todo_write",
                  "plan_write", "file_read", "file_write", "file_edit",
                  "glob", "grep", "artifact_write", "office_write", "agents_list",
                  "workflow_run", "ask_user", "session_events",
                  "local_grants", "local_list", "local_read", "local_write",
                  "office_open", "office_edit", "office_commit", "pdf_ops", "code_review", "parallel_agents",
                  "code_engine", "code_run", "code_git"],
    },
}


def get(name):
    return PROFILES.get(name or "kb", PROFILES["kb"])


def prompt(name):
    return get(name)["prompt"]


def tools_for(name):
    return list(get(name)["tools"])