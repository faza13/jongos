import json

from ork.jobs import Agent, review
from tests.test_store import Base


class Workflow(Base):
    def setUp(self):
        super().setUp()
        self.id = self.task()["id"]
        self.a = self.s.reserve(self.id, 1)
        self.agent = Agent(self.s, self.a["id"])
        self.report = {
            "report_id": "r1",
            "outcome": "PASS",
            "summary": "OK",
            "base_sha": self.a["base_sha"],
            "evidence": [{"path": "states.json", "line": 2, "finding": "completed"}],
            "checks": [{"name": "read", "result": "PASS"}],
            "gaps": [],
            "changed_files": [],
        }

    def test_idle_without_ack(self):
        with self.assertRaises(ValueError):
            self.agent.submit_report(**self.report)
        self.assertEqual(self.s.task(self.id)["state"], "starting")

    def test_large_report(self):
        self.agent.ack(1)
        self.report["summary"] = "a" * 20000
        self.agent.submit_report(**self.report)
        self.agent.submit_report(**self.report)
        self.assertEqual(self.s.task(self.id)["state"], "review")
        self.assertEqual(json.loads(self.s.one("SELECT body FROM reports")["body"]), self.report)
        review(self.s, self.id, "r1", "verified")
        self.assertEqual(self.s.task(self.id)["state"], "done")

    def test_old_report(self):
        self.agent.ack(1)
        self.s.sql("UPDATE sessions SET active=0")
        with self.assertRaises(ValueError):
            self.agent.submit_report(**self.report)

    def test_blocked_not_done(self):
        self.agent.ack(1)
        self.agent.submit_report(**{**self.report, "outcome": "BLOCKED"})
        with self.assertRaises(ValueError):
            review(self.s, self.id, "r1", "ok")

    def test_read_detects_edits(self):
        self.agent.ack(1)
        (self.api / "states.json").write_text('[\n  "different"\n]')
        self.agent.submit_report(**self.report)
        with self.assertRaises(ValueError):
            review(self.s, self.id, "r1", "OK")

    def test_cancel_late_result(self):
        from argparse import Namespace
        from unittest.mock import patch

        from ork.cli import handle

        self.agent.ack(1)
        with patch("ork.hc.call") as core:
            result = handle(
                self.s,
                Namespace(cmd="cancel", id=self.id, revision=self.s.task(self.id)["revision"]),
            )
            core.assert_not_called()
        self.assertTrue(result["stop_pending"])
        with self.assertRaises(ValueError):
            self.agent.submit_report(**self.report)
        self.assertEqual(self.s.task(self.id)["state"], "cancelled")

    def test_git_checks_without_fake_file_citations(self):
        self.agent.ack(1)
        for bad in (".", ".git/HEAD", "../other", str(self.api / "states.json")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.agent.submit_report(
                    **{**self.report, "evidence": [{"path": bad, "line": 1, "finding": "HEAD"}]}
                )
            self.assertEqual(self.s.task(self.id)["state"], "running")
        self.agent.submit_report(
            **{
                **self.report,
                "evidence": [],
                "checks": [{"name": "git status --porcelain, exit 0, clean", "result": "PASS"}],
            }
        )
        self.assertEqual(review(self.s, self.id, "r1", "verified")["state"], "done")
