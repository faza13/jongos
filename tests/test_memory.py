import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ork import jobs, mcp
from tests.test_store import Base


class Memory(Base):
    def command(self, *args, fail=False):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).parents[1] / "bin/ork.py"),
                "--home",
                str(self.s.home),
                "memory",
                *map(str, args),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, int(fail), result.stderr)
        return result.stderr if fail else json.loads(result.stdout)

    def test_only_current_approved_notes_in_project(self):
        note = self.command("add", "api", "api", "GET /orders")
        self.assertEqual(self.command("list", "api"), [note])
        self.assertEqual(self.command("list", "ui"), [])
        a = self.s.reserve(self.task()["id"], 1)
        b = self.s.reserve(self.task("fe", project="ui")["id"], 1)
        agent = jobs.Agent(self.s, a["id"])
        self.assertEqual(agent.assignment()["project_memory"], [])
        self.command("approve", "api", note["id"], 1)
        self.assertEqual(agent.assignment()["project_memory"][0]["text"], "GET /orders")
        self.assertEqual(jobs.Agent(self.s, b["id"]).assignment()["project_memory"], [])
        self.command("edit", "api", note["id"], 1, "stale", fail=True)
        self.command("edit", "api", note["id"], 2, "GET /items")
        self.assertEqual(agent.assignment()["project_memory"], [])
        self.command("approve", "api", note["id"], 3)
        self.command("delete", "ui", note["id"], 4, fail=True)
        self.command("delete", "api", note["id"], 4)
        self.assertEqual(self.command("list", "api"), [])
        self.assertNotIn("/items", str(self.s.rows("SELECT * FROM events")))

    def test_no_worker_approval_or_secret(self):
        self.command("add", "api", "business", "token=secretValue", fail=True)
        note = self.command("add", "api", "architecture", "REST")
        a = self.s.reserve(self.task()["id"], 1)
        self.s.sql("UPDATE sessions SET terminal='t1' WHERE id=?", (a["id"],))
        self.assertNotIn("memory", mcp.tools(self.s, a["id"]))
        with patch.dict(os.environ, HC_TERMINAL_ID="t1"):
            self.command("approve", "api", note["id"], 1, fail=True)
        self.assertEqual(self.command("list", "api"), [note])
