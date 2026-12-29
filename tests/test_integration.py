import json
from pathlib import Path

from ork.operations import approve_scope, metrics, sync_items
from tests.test_store import Base


class Integration(Base):
    def test_grant_and_combined(self):
        from ork.store import git
        from ork.worktrees import verify_changes

        t = self.task("write", mode="write")
        sha = git(self.api, "rev-parse", "HEAD")
        with self.assertRaises(ValueError):
            approve_scope(self.s, t["id"], 1, "a" * 40, ["states.json"])
        grant = approve_scope(self.s, t["id"], 1, sha, ["states.json"])
        checkout = Path(grant["checkout"])
        self.assertEqual(grant, approve_scope(self.s, t["id"], 1, sha, ["states.json"]))
        a = self.s.reserve(t["id"], 1)
        self.assertEqual(a["root"], str(checkout))
        (checkout / "states.json").write_text('["completed","cancelled"]')
        self.assertTrue(verify_changes(checkout, sha, ["states.json"])["ok"])
        self.assertNotEqual(
            set(json.loads((checkout / "states.json").read_text())),
            set(json.loads((self.ui / "states.json").read_text())),
        )
        self.assertEqual(git(self.api, "status", "--porcelain"), "")

    def test_missing_usage(self):
        self.assertIsNone(metrics(self.s)["tokens"])

    def test_replay(self):
        items = [
            {
                "number": 43,
                "state": "open",
                "title": "run me",
                "html_url": "https://github.com/ork/test/pull/43",
                "updated_at": "2026-01-01T00:00:00Z",
            }
        ]
        self.assertEqual(sync_items(self.s, "github", "ork/test", items)["changed"], 1)
        self.assertEqual(sync_items(self.s, "github", "ork/test", items)["changed"], 0)
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))

    def test_combined_failure_then_success_and_drift(self):
        from ork.jobs import Agent, confirm_integration, review
        from ork.store import git

        both = []
        for project, folder in [("api", self.api), ("ui", self.ui)]:
            tid = self.task(project, project=project, mode="write")["id"]
            sha = git(folder, "rev-parse", "HEAD")
            grant = approve_scope(self.s, tid, 1, sha, ["states.json"])
            root = Path(grant["checkout"])
            w = Agent(self.s, self.s.reserve(tid, 1)["id"])
            w.ack(1)
            (root / "states.json").write_text('["completed","failed","cancelled"]')
            w.submit_report(
                project,
                "PASS",
                "OK",
                sha,
                [{"path": "states.json", "line": 1, "finding": "ok"}],
                [{"name": "parse", "result": "PASS"}],
                [],
                ["states.json"],
            )
            both.append((tid, project, root))
        with self.assertRaises(ValueError):
            review(self.s, both[0][0], "api", "OK")
        self.assertEqual(
            (both[0][2] / "states.json").read_bytes(), (both[1][2] / "states.json").read_bytes()
        )
        from ork.dashboard import status

        snapshot = status(self.s)
        self.assertTrue(all(len(t["integration_group"]) == 2 for t in snapshot["tasks"]))
        with self.assertRaisesRegex(ValueError, "Data berubah"):
            confirm_integration(self.s, "R1", "stale", revision=snapshot["revision"] - 1)
        self.assertFalse(self.s.rows("SELECT * FROM integrations"))
        confirm_integration(self.s, "R1", "JSON matches", revision=snapshot["revision"])
        review(self.s, both[0][0], "api", "OK")
        file = both[1][2] / "states.json"
        file.write_text('["changed"]')
        with self.assertRaises(ValueError):
            review(self.s, both[1][0], "ui", "OK")
        file.write_text('["completed","failed","cancelled"]')
        review(self.s, both[1][0], "ui", "OK")
