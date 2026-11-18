# -*- coding: utf-8 -*-
"""HTTP mirror of the MCP knowledge tools, used by the native React pages."""
from __future__ import annotations

import json

from fastapi import APIRouter, Body

from .mcp_server import tool_knowledge_read, tool_knowledge_search

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


@router.post("/knowledge/search")
def knowledge_search(payload: dict = Body(default={})):
    return json.loads(tool_knowledge_search(payload, {}))


@router.post("/knowledge/read")
def knowledge_read(payload: dict = Body(default={})):
    return json.loads(tool_knowledge_read(payload, {}))