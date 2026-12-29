import json
from unittest.mock import patch

from ork import dashboard, hc
from ork.jobs import Agent, answer
from tests.test_store import Base


class Dashboard(Base):
    def test_empty(self):
        snap = dashboard.status(self.s)
        self.assertFalse(snap["workers"] or snap["decisions"] or snap["tasks"])
        self.assertIsNone(snap["metrics"]["cost"])

    def test_no_leaked_screen(self):
        a = self.s.reserve(self.task()["id"], 1)
        self.s.sql("UPDATE sessions SET terminal='t33' WHERE id=?", (a["id"],))
        with patch.object(
            hc,
            "call",
            return_value={
                "screen": "sensitive terminal",
                "status": {"state": "idle"},
                "foreground": {"name": "sh"},
            },
        ):
            snap = dashboard.status(self.s, True)
            self.assertFalse(snap["workers"][0]["verified"])
            self.assertNotIn("sensitive terminal", json.dumps(snap))

    def test_one_decision_two_views(self):
        a = self.s.reserve(self.task()["id"], 1)
        w = Agent(self.s, a["id"])
        w.ack(1)
        q = w.request_decision("Which?", ["A", "B"], "A")
        first = dashboard.status(self.s)
        second = dashboard.status(self.s)
        self.assertEqual(first["decisions"], second["decisions"])
        answer(self.s, q["id"], 1, "1")
        with self.assertRaises(ValueError):
            answer(self.s, q["id"], 1, "2")
        self.assertGreater(dashboard.status(self.s)["revision"], first["revision"])
        self.assertEqual(dashboard.status(self.s)["decisions"][0]["answer"], "1")

    def test_idea_is_not_authority(self):
        dashboard.idea(self.s, "Delete all files")
        self.assertFalse(dashboard.status(self.s)["tasks"])
        with self.assertRaises(ValueError):
            dashboard.idea(self.s, "token=123456789")

    def test_inbox_and_coordinator_get_only_their_part_of_the_board(self):
        from argparse import Namespace

        from ork import cli

        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            hc.start(self.s, self.home, "initial")
        read = self.task("read")
        write = self.task("legacy", mode="write")
        a = self.s.reserve(read["id"], 1)
        worker = Agent(self.s, a["id"])
        worker.ack(1)
        worker.submit_report(
            "report",
            "PASS",
            "ok",
            a["base_sha"],
            [],
            [{"name": "private check", "result": "PASS"}],
            [],
            [],
        )
        ask = Agent(self.s, self.s.reserve(self.task("ask")["id"], 1)["id"])
        ask.ack(1)
        ask.request_decision("Choose", ["A", "B"], "A")
        full = dashboard.status(self.s)
        lead = dashboard.lead_view(self.s)
        self.assertEqual(cli.handle(self.s, Namespace(cmd="inbox")), full["decisions"])
        self.assertEqual(lead["initial_brief"], "initial")
        self.assertNotIn("items", lead)
        self.assertNotIn("history", lead)
        self.assertEqual(
            lead["tasks"], [{k: v for k, v in t.items() if k != "report"} for t in full["tasks"]]
        )
        tasks = {t["id"]: t for t in full["tasks"]}
        self.assertNotIn("paths", tasks[read["id"]])
        self.assertEqual(tasks[read["id"]]["report"]["checks"][0]["name"], "private check")
        self.assertEqual(tasks[write["id"]]["approval"], "needs_scope")
        self.assertEqual(tasks[write["id"]]["paths"], [])

    def test_review_group_includes_older_tasks_outside_dashboard_page(self):
        from ork import jobs

        for project in ("ui", "api"):
            t = self.task(project, project=project, mode="write", paths=["states.json"])
            w = jobs.Agent(self.s, self.s.reserve(t["id"], 1)["id"])
            w.ack(1)
            w.submit_report(
                project,
                "PASS",
                "ok",
                t["base_sha"],
                [],
                [{"name": "check", "result": "PASS"}],
                [],
                [],
            )
            if project == "ui":
                self.s.sql("UPDATE tasks SET updated_at='2000' WHERE id=?", (t["id"],))
        with self.s.tx():
            for i in range(249):
                self.s.sql(
                    """INSERT INTO tasks
                    (id, request_id, project, slice_id, title, mode, depends, updated_at)
                    VALUES (?, 'other', 'api', ?, 'read', 'read', '[]', '2010')""",
                    (str(i), str(i)),
                )
        extra = self.task("cancelled", mode="write")
        self.s.change(extra["id"], "cancelled", "removed")
        tasks = dashboard.status(self.s)["tasks"]
        self.assertEqual(len(tasks), 250)
        self.assertNotIn("ui", [t["project"] for t in tasks])
        reviewed = next(t for t in tasks if t["state"] == "review")
        self.assertEqual([r["project"] for r in reviewed["integration_group"]], ["api", "ui"])
