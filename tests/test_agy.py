"""No real agent account or changes to the user's AGY configuration."""

import json
import os
import subprocess
import sys
from unittest.mock import patch

from ork import agy, hc, models
from tests.test_store import Base


class AgyBridge(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(
            patch.dict(os.environ, HOME=str(self.home.parent), CODEX_HOME=str(self.home))
        )
        self.enterContext(patch("ork.providers.shutil.which", return_value="/mock/agy"))
        self.entry = {"command": sys.executable, "args": ["-I", str(agy.BRIDGE)], "disabled": False}
        self.config = self.home.parent / ".gemini/config/mcp_config.json"
        self.config.parent.mkdir(parents=True)

    def save(self, entry):
        self.config.write_text(
            json.dumps({"mcpServers": {"other": {"command": "other"}, "ork": entry}})
        )

    def test_connect_explicit_idempotent_and_refuses_conflicting_registration(self):
        with patch(
            "ork.agy.subprocess.run", side_effect=lambda *args, **kwargs: self.save(self.entry)
        ) as run:
            self.assertFalse(models.status(self.s)["providers"]["agy"]["connected"])
            with self.assertRaisesRegex(ValueError, "Hubungkan"):
                models.configure(self.s, "qa", None, provider="agy")
            run.assert_not_called()
            agy.connect(self.s, "/mock/agy")
            agy.connect(self.s, "/mock/agy")
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                ["/mock/agy", "mcp", "add", "ork", "--", sys.executable, "-I", str(agy.BRIDGE)],
            )
            self.assertTrue(models.status(self.s)["providers"]["agy"]["connected"])
            for entry in ({"command": "another"}, dict(self.entry, disabled=True)):
                self.save(entry)
                before = self.config.read_bytes()
                with self.assertRaisesRegex(ValueError, "sudah digunakan"):
                    agy.connect(self.s, "/mock/agy")
                self.assertEqual(before, self.config.read_bytes())
            self.config.write_text("{broken")
            self.assertFalse(agy.connected())
            with self.assertRaises(ValueError):
                agy.connect(self.s, "/mock/agy")
            run.assert_called_once()

    def tools(self, sid, terminal):
        env = {
            **os.environ,
            "HC_TERMINAL_ID": terminal,
            "ORK_AGY_SESSION": sid,
            "ORK_AGY_HOME": str(self.home),
        }
        messages = [
            {"jsonrpc": "2.0", "method": "initialize", "id": 1},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "tools/list", "id": 2},
        ]
        result = subprocess.check_output(
            [sys.executable, "-I", str(agy.BRIDGE)],
            input="".join(json.dumps(m) + "\n" for m in messages),
            env=env,
            text=True,
            timeout=10,
        )
        responses = [json.loads(line) for line in result.splitlines()]
        return {tool["name"] for tool in responses[-1]["result"]["tools"]}

    def test_no_tools_outside_active_agy_session(self):
        self.save(self.entry)
        models.configure(self.s, "planner", None, provider="agy")
        with patch("ork.hc.launch", side_effect=lambda _, a: a):
            lead = hc.start(self.s, self.home, "")
        self.s.sql("UPDATE sessions SET terminal='ta' WHERE id=?", (lead["id"],))
        a = self.s.reserve(self.task()["id"], 1)
        self.s.sql("UPDATE sessions SET terminal='tb' WHERE id=?", (a["id"],))
        self.assertEqual(self.tools("", ""), set())
        self.assertEqual(self.tools(a["id"], "ta"), set())
        self.assertIn("create_task", self.tools(lead["id"], "ta"))
        worker = self.tools(a["id"], "tb")
        self.assertIn("assignment", worker)
        self.assertNotIn("create_task", worker)
        self.s.sql("UPDATE sessions SET active=0 WHERE id=?", (a["id"],))
        self.assertEqual(self.tools(a["id"], "tb"), set())
        self.s.sql("UPDATE agent_launches SET provider='codex' WHERE session_id=?", (lead["id"],))
        self.assertEqual(self.tools(lead["id"], "ta"), set())
