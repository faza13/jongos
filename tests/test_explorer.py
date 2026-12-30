import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc
from ork.jobs import Agent, answer
from ork.store import Store


class Explorer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.root)))
        self.s = Store(self.root / "data")
        self.addCleanup(self.s.close)
        project = self.root / "academic"
        project.mkdir()
        (project / "file.txt").write_text("untouched")
        self.s.register("proyek", project, no_git=True)
        self.core = self.enterContext(patch("ork.hc.call", side_effect=self.get))
        self.terminals = {}

    def get(self, command, address):
        self.assertEqual(command, "get")
        return self.terminals[address]

    def attach(self, session, address, pid):
        d = {
            "address": address,
            "pid": pid,
            "created_ms": 1000 + pid,
            "cwd": session["root"],
            "labels": {"ork": self.s.instance, "ork.session": session["id"]},
            "state": "live",
            "status": {"app": "codex", "state": "working"},
            "foreground": {"name": "codex", "pid": pid, "cwd": session["root"]},
            "screen": "Private screen",
        }
        self.terminals[address] = d
        hc.attach(self.s, session, d)
        return d

    def test_empty_cli_snapshot(self):
        cli = Path(__file__).resolve().parents[1] / "bin/ork.py"
        data = json.loads(
            subprocess.check_output(
                [sys.executable, "-I", cli, "--home", self.s.home, "explorer", "--json"]
            )
        )
        self.assertEqual(
            data,
            {
                "revision": self.s.revision(),
                "notify_dir": str(self.s.notify),
                "workers": [],
                "tasks": [],
                "decisions": [],
                "coordinator": None,
            },
        )

    def test_only_linked_active_rows_and_open_decisions(self):
        with patch("ork.hc.launch", side_effect=lambda _s, a: a):
            coordinator = hc.start(self.s, self.root, "Private coordinator brief")
        self.attach(coordinator, "t1", 1)
        task = self.s.create(
            "request",
            "proyek",
            "fe",
            'Permintaan pengguna: "Periksa tabel"\nPrivate details',
            mode="write",
            paths=["file.txt"],
        )
        worker = self.s.reserve(task["id"], 1)
        self.attach(worker, "t2", 2)
        agent = Agent(self.s, worker["id"])
        agent.ack(1)
        decision = agent.request_decision("Private question", ["A", "B"], "A")
        self.s.sql("UPDATE tasks SET summary=? WHERE id=?", ("X" * 400, task["id"]))
        # Newer unrelated work should never push an active worker out of the list.
        with self.s.tx():
            for i in range(251):
                self.s.sql(
                    """INSERT INTO tasks
                    (id,request_id,project,slice_id,title,mode,depends,updated_at)
                    VALUES(?, 'bulk', 'proyek', ?, 'Private unrelated task', 'read', '[]', '2099')""",
                    (str(i), str(i)),
                )
        rev = self.s.revision()
        with patch("ork.dashboard.status", side_effect=AssertionError):
            data = dashboard.explorer(self.s)
        self.assertEqual(rev, self.s.revision())
        self.assertEqual(data["coordinator"]["display_name"], "Claudia")
        self.assertTrue(data["coordinator"]["verified"])
        self.assertEqual(data["coordinator"]["created_ms"], 1001)
        self.assertEqual(len(data["workers"]), 1)
        self.assertEqual(
            data["workers"][0],
            {
                "session_id": worker["id"],
                "task_id": task["id"],
                "terminal": "t2",
                "provider": "codex",
                "requested": None,
                "effort": None,
                "status": "working",
                "verified": True,
                "display_name": worker["display_name"],
                "created_ms": 1002,
                "project": "proyek",
                "project_name": "academic",
                "job": "FE",
            },
        )
        self.assertEqual(len(data["tasks"]), 1)
        row = data["tasks"][0]
        self.assertEqual(row["title"], "Periksa tabel")
        self.assertEqual(row["summary"], "X" * 280)
        self.assertEqual(row["attempt_id"], worker["id"])
        self.assertNotIn("Private", json.dumps(data))
        self.assertNotIn("file.txt", json.dumps(data))
        self.assertEqual(
            data["decisions"],
            [
                {
                    "id": decision["id"],
                    "task_id": task["id"],
                    "status": "open",
                    "phase": "waiting_user",
                }
            ],
        )
        answer(self.s, decision["id"], 1, "1")
        self.assertEqual(dashboard.explorer(self.s)["decisions"], [])
        self.s.sql("UPDATE sessions SET active=0 WHERE id=?", (worker["id"],))
        snap = dashboard.explorer(self.s)
        self.assertFalse(snap["workers"] or snap["tasks"])

    def test_terminal_replacement_and_stale_attempt(self):
        task = self.s.create("request", "proyek", "qa", "A" * 205 + "\nPrivate instructions")
        worker = self.s.reserve(task["id"], 1)
        terminal = self.attach(worker, "t7", 7)
        terminal["records"] = {"permission": {"state": "blocked"}}
        data = dashboard.explorer(self.s)
        self.assertEqual(data["workers"][0]["status"], "blocked")
        self.assertEqual(data["tasks"][0]["title"], "A" * 160)
        for change in [{"pid": 8}, {"labels": {}}, {"foreground": {"name": "zsh"}}]:
            with patch.dict(terminal, change):
                res = dashboard.explorer(self.s)["workers"][0]
                self.assertFalse(res["verified"])
                self.assertEqual(res["status"], "unknown")
        self.s.sql("UPDATE tasks SET attempt_id='other' WHERE id=?", (task["id"],))
        self.core.reset_mock()
        snap = dashboard.explorer(self.s)
        self.assertFalse(snap["workers"] or snap["tasks"] or snap["decisions"])
        self.core.assert_not_called()
