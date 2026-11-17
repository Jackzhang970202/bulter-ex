# -*- coding: utf-8 -*-
"""MCP stdio client: initialize, tools/list and tools/call."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-mcp-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.platform import mcp_stdio, schema as pf_schema  # noqa: E402
from knowlens.platform import skills  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from knowlens.server import app  # noqa: E402

SERVER = r'''
import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg.get("method")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {},
                  "serverInfo": {"name": "fake", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "echo", "description": "echo",
                             "inputSchema": {"type": "object"}}]}
    elif method == "tools/call":
        text = str((msg.get("params") or {}).get("arguments", {}).get("input", ""))
        result = {"content": [{"type": "text", "text": text}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}),
          flush=True)
'''


class McpStdioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.folder = tempfile.mkdtemp(prefix="knowlens-mcp-server-")
        cls.script = os.path.join(cls.folder, "server.py")
        with open(cls.script, "w", encoding="utf-8") as fh:
            fh.write(SERVER)
        cls.command = "python"
        cls.args = [cls.script]

    def test_01_list_tools(self):
        tools = mcp_stdio.list_tools(self.command, self.args)
        self.assertEqual([tool["name"] for tool in tools], ["echo"])

    def test_02_call_tool(self):
        result = mcp_stdio.call_tool(self.command, self.args, tool="echo",
                                     arguments={"input": "hello-mcp"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "hello-mcp")

    def test_03_command_denied(self):
        with self.assertRaises(mcp_stdio.MCPError) as ctx:
            mcp_stdio.list_tools("powershell", ["-c", "echo"])
        self.assertEqual(ctx.exception.code, "MCP_COMMAND_DENIED")

    def test_04_skill_execute(self):
        row, error = skills.create_custom({
            "name": "stdio-echo", "kind": "mcp_stdio", "content": "说明",
            "config": {"command": self.command, "args": self.args,
                       "tool": "echo",
                       "arguments": {"input": "{{input}}"}}})
        self.assertFalse(error, error)
        result = skills.execute(row, "from-skill")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["output"], "from-skill")

    def test_05_api_list_tools(self):
        client = TestClient(app)
        r = client.post("/api/platform/mcp/stdio/tools",
                        headers={"X-User-Id": "u_admin"},
                        json={"command": self.command, "args": self.args})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([tool["name"] for tool in r.json()["tools"]], ["echo"])
        bad = client.post("/api/platform/mcp/stdio/tools",
                          headers={"X-User-Id": "u_admin"},
                          json={"command": "bash"})
        self.assertEqual(bad.status_code, 400, bad.text)


if __name__ == "__main__":
    unittest.main()