import json
import subprocess
import sys
from unittest.mock import patch

from ork import hc, provider_launch
from tests.test_store import Base


class ProviderLaunch(Base):
    def setUp(self):
        super().setUp()
        self.session = self.s.reserve(self.task()["id"], 1)

    def test_claude_scoped_mcp_and_prompt_boundary(self):
        config = {"provider": "claude", "model": "sonnet", "effort": "high"}
        browser = {"installed": True, "node": "/path with spaces/node", "profile": "Profile 2"}
        with patch.object(hc, "BROWSERS", browser):
            args = provider_launch.options(self.s, self.session, config)
        self.assertEqual(
            args[:-2],
            [
                "--dangerously-skip-permissions",
                "--model",
                "sonnet",
                "--effort",
                "high",
                "--mcp-config",
            ],
        )
        self.assertEqual(args[-1], "--")
        servers = json.loads(args[-2])["mcpServers"]
        self.assertEqual(set(servers), {"ork", "ork_browser", "ork_chrome"})
        self.assertEqual(servers["ork"]["command"], sys.executable)
        self.assertEqual(
            servers["ork"]["args"],
            [
                "-I",
                str(hc.ROOT / "bin/ork.py"),
                "--home",
                str(self.home),
                "mcp",
                self.session["id"],
            ],
        )
        self.assertIn("--isolated", servers["ork_browser"]["args"])
        self.assertIn("Profile 2", servers["ork_chrome"]["args"])

    def test_claude_default_model_without_browser(self):
        with patch.object(hc, "BROWSERS", {"installed": False}):
            args = provider_launch.options(self.s, self.session, {"provider": "claude"})
        self.assertNotIn("--model", args)
        self.assertNotIn("--effort", args)
        self.assertEqual(set(json.loads(args[-2])["mcpServers"]), {"ork"})

    def test_unknown_provider_fails_closed(self):
        with self.assertRaises(ValueError):
            provider_launch.options(self.s, self.session, {"provider": "unknown"})

    def test_agy_embedded_server_and_session_options(self):
        config = {"provider": "agy", "model": "gemini-example", "effort": "high"}
        self.assertEqual(
            provider_launch.options(self.s, self.session, config),
            [
                "--dangerously-skip-permissions",
                "--model",
                "gemini-example",
                "--effort",
                "high",
                "--no-server",
            ],
        )
        self.assertEqual(
            provider_launch.options(self.s, self.session, {"provider": "agy"}),
            ["--dangerously-skip-permissions", "--no-server"],
        )

    def test_claude_mcp_command_lists_worker_tools_and_checks_terminal(self):
        args = provider_launch.options(self.s, self.session, {"provider": "claude"})
        server = json.loads(args[-2])["mcpServers"]["ork"]
        requests = [
            {"id": 1, "method": "initialize"},
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "assignment", "arguments": {}}},
        ]
        output = subprocess.check_output(
            [server["command"], *server["args"]],
            input="".join(json.dumps({"jsonrpc": "2.0", **item}) + "\n" for item in requests),
            text=True,
            timeout=10,
        )
        hello, listing, call = [json.loads(line)["result"] for line in output.splitlines()]
        self.assertEqual(hello["serverInfo"]["name"], "ork")
        names = {tool["name"] for tool in listing["tools"]}
        self.assertIn("assignment", names)
        self.assertNotIn("create_task", names)
        self.assertTrue(call["isError"])
        self.assertIn("Terminal MCP", call["content"][0]["text"])
