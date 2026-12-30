import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork import jobs, limits, scheduler, testplan
from ork.store import CapacityFull, Store
from tests.test_verification import browser_rule


class ReportFixture(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.s = Store(home / "state")
        self.addCleanup(self.s.close)
        src = home / "src"
        src.mkdir()
        (src / "data.txt").write_text("awal\n")
        self.s.register("a", src, no_git=True)
        self.launch = self.enterContext(patch("ork.hc.launch_worker", side_effect=lambda s, a: a))

    def audit(self):
        self.tid = self.s.create("R", "a", "audit", "Periksa data")["id"]
        self.start_agent()

    def start_agent(self):
        attempt = self.s.reserve(self.tid, 1)
        self.agent = jobs.Agent(self.s, attempt["id"])
        self.agent.ack(1)
        self.sha = attempt["base_sha"]

    def send(self, outcome, results, *, evidence=False, files=()):
        checks = [{"name": f"cek-{i}", "result": result} for i, result in enumerate(results)]
        proof = [{"path": "data.txt", "line": 1, "finding": "Temuan"}] if evidence else []
        return self.agent.submit_report(
            "lap", outcome, "Pemeriksaan", self.sha, proof, checks, [], list(files)
        )


class BlockedReports(ReportFixture):
    def test_blocked_read_rejects_files_then_accepts_same_id_without_proof(self):
        self.audit()
        before = self.s.task(self.tid)
        with self.assertRaisesRegex(ValueError, "changed_files"):
            self.send("BLOCKED", [], files=["data.txt"])
        self.assertEqual(self.s.task(self.tid), before)
        self.assertEqual(self.s.rows("SELECT * FROM reports"), [])
        self.assertEqual(self.send("BLOCKED", []), {"recorded": "lap"})
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")

    def test_blocked_write_can_report_files(self):
        self.tid = self.s.create("R", "a", "edit", "Ubah isi", "write", paths=["data.txt"])["id"]
        self.start_agent()
        self.assertEqual(self.send("BLOCKED", [], files=["data.txt"]), {"recorded": "lap"})
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")


class ReportAndQueue(ReportFixture):
    def test_read_reject_before_record_then_retry_same_id(self):
        self.audit()
        before = self.s.task(self.tid)
        for outcome, evidence, files, reason in (
            ("ISSUES", False, [], "evidence.*PASS"),
            ("PASS", True, [], "Tes gagal"),
            ("ISSUES", True, ["data.txt"], "changed_files"),
        ):
            with self.subTest(outcome=outcome, files=files):
                with self.assertRaisesRegex(ValueError, reason):
                    self.send(outcome, ["FAIL"], evidence=evidence, files=files)
                self.assertEqual(self.s.task(self.tid), before)
                self.assertEqual(self.s.rows("SELECT * FROM reports"), [])
        recorded = self.send("ISSUES", ["FAIL"], evidence=True)
        self.assertEqual(self.send("ISSUES", ["FAIL"], evidence=True), recorded)
        self.assertEqual(jobs.review(self.s, self.tid, "lap", "Diterima")["state"], "done")

    def test_mixed_read_checks(self):
        self.audit()
        self.send("ISSUES", ["FAIL", "PASS"])
        self.assertEqual(jobs.review(self.s, self.tid, "lap", "Diterima")["state"], "done")

    def test_blocked_needs_no_proof(self):
        self.audit()
        self.send("BLOCKED", [])
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")

    def prepare_pair(self):
        limits.configure(self.s, {"max_workers": 2})
        testplan.approve(self.s, "a", [browser_rule("http://localhost:8500")])
        writer = self.s.create("R", "a", "edit", "Ubah isi", "write", paths=["data.txt"])["id"]
        self.s.create("R", "a", "qa", "Tes", job="QA", depends_on=[writer], qa_for=writer)
        limits.configure(self.s, {"max_workers": 1})
        return scheduler.schedule(self.s, writer, 1)

    def test_qa_pair_waits_until_two_slots_available(self):
        writer = self.prepare_pair()
        plan = scheduler.allocation(self.s)
        self.assertEqual(plan["next_tasks"], [])
        self.assertTrue(plan["waiting_for_pair"])
        self.assertTrue(plan["waiting_for_qa"])
        self.assertFalse(scheduler.has_ready(self.s))
        with self.assertRaisesRegex(CapacityFull, "dua slot.*QA"):
            self.s.reserve(writer["id"], writer["revision"])
        self.assertEqual(self.s.task(writer["id"])["state"], "queued")
        self.launch.assert_not_called()
        limits.configure(self.s, {"max_workers": 2})
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[1]["task_id"], writer["id"])

    def test_waiting_pair_does_not_block_single_reader(self):
        writer = self.prepare_pair()
        other = self.s.create("S", "a", "read", "Periksa data")
        with self.s.tx():
            scheduler.enqueue(self.s, other["id"], other["revision"], 20)
        self.assertEqual(scheduler.allocation(self.s)["next_tasks"], [other["id"]])
        scheduler.drain(self.s)
        self.assertEqual(self.launch.call_args.args[1]["task_id"], other["id"])
        self.assertEqual(self.s.task(writer["id"])["state"], "queued")
