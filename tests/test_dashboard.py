import json
from unittest.mock import patch

from ork import dashboard, hc
from ork.jobs import Agent, answer
from ork.store import Store
from tests.test_store import Base


class Dashboard(Base):
    def test_board_one_revision_during_reserve(self):
        from argparse import Namespace

        from ork import cli

        peer = Store(self.home)
        self.addCleanup(peer.close)
        task = self.task()
        before = self.s.revision()
        sessions = dashboard._sessions

        def reserve_after_read(*args):
            result = sessions(*args)
            peer.reserve(task["id"], 1)
            return result

        args = Namespace(cmd="dashboard", timeline="R1", timeline_limit=40)
        with patch.object(dashboard, "_sessions", side_effect=reserve_after_read):
            board = cli.handle(self.s, args)
        self.assertEqual(board["revision"], before)
        self.assertEqual(board["tasks"][0]["state"], "queued")
        self.assertFalse(board["workers"])
        self.assertEqual(board["limits"]["active_workers"], 0)
        self.assertEqual(board["history"][0]["id"], before)
        self.assertEqual(board["timeline"][-1]["id"], before)
        self.assertFalse(self.s.db.in_transaction)
        current = dashboard.status(self.s)
        self.assertGreater(current["revision"], before)
        self.assertEqual(current["workers"][0]["task_id"], task["id"])

    def test_explorer_and_lead_keep_revision(self):
        peer = Store(self.home)
        self.addCleanup(peer.close)
        with patch.object(hc, "launch", side_effect=lambda s, a: a):
            hc.start(self.s, self.home, "initial")
        revision = self.s.revision

        def change_after_revision():
            before = revision()
            with peer.tx():
                peer.sql("UPDATE sessions SET brief='updated' WHERE task_id IS NULL")
                peer.event(None, "idea", "update", "lead")
            return before

        with patch.object(self.s, "revision", side_effect=change_after_revision):
            self.assertEqual(dashboard.lead_view(self.s)["initial_brief"], "initial")
        self.assertEqual(self.s.lead()["brief"], "updated")

        task = self.task()

        def start_after_revision():
            before = revision()
            peer.reserve(task["id"], 1)
            return before

        with patch.object(self.s, "revision", side_effect=start_after_revision):
            self.assertFalse(dashboard.explorer(self.s)["workers"])
        self.assertEqual(dashboard.explorer(self.s)["workers"][0]["task_id"], task["id"])

    def test_changed_terminal_during_probe(self):
        peer = Store(self.home)
        self.addCleanup(peer.close)
        worker = self.s.reserve(self.task()["id"], 1)
        self.s.sql("UPDATE sessions SET terminal='t1' WHERE id=?", (worker["id"],))

        def get(command, terminal):
            self.assertEqual((command, terminal), ("get", "t1"))
            self.assertFalse(self.s.db.in_transaction)
            peer.sql("UPDATE sessions SET terminal='t2' WHERE id=?", (worker["id"],))
            return {"status": {"state": "idle"}}

        with patch.object(hc, "call", side_effect=get):
            row = dashboard.status(self.s, True)["workers"][0]
        self.assertEqual(row["terminal"], "t2")
        self.assertFalse(row["verified"])
        self.assertEqual(row["status"], "unknown")

    def test_status_without_unixepoch(self):
        import sqlite3

        def authorize(action, name, function, database, trigger):
            if action == sqlite3.SQLITE_FUNCTION and function == "unixepoch":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        self.s.db.set_authorizer(authorize)
        self.assertFalse(dashboard.status(self.s)["tasks"])
        tid = self.task()["id"]
        for kind, seconds in (("scheduled", "01"), ("starting", "14")):
            self.s.event(tid, kind, kind)
            self.s.sql(
                "UPDATE events SET at=? WHERE id=(SELECT max(id) FROM events)",
                ("2026-01-01T00:00:" + seconds + "Z",),
            )
        for source, stamp in (
            ("github", "2024-01-01T00:00:00Z"),
            ("clickup", "1704067200500"),
            ("gitlab", "2024-01-01T01:00:01+01:00"),
        ):
            self.s.sql(
                "INSERT INTO items VALUES(?, '@me', '1', 'Test', 'url', ?)", (source, stamp)
            )
        data = dashboard.status(self.s)
        self.assertEqual(data["metrics"]["coordination"]["queue_seconds"], 13)
        self.assertEqual([r["source"] for r in data["items"]], ["gitlab", "clickup", "github"])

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
