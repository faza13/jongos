import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from ork import dashboard, handoff, hc, jobs, limits, reviews, scheduler
from ork.store import Store, git
from tests.test_store import Base


class CodeReview(Base):
    def setUp(self):
        super().setUp()
        self.launch = self.enterContext(patch("ork.hc.launch_worker", side_effect=lambda s, a: a))
        self.write = self.task("be", mode="write", paths=["states.json"])
        self.tid = self.write["id"]
        self.path = Path(self.write["checkout"]) / "states.json"
        self.finding = {"path": "states.json", "line": 4, "finding": "Status salah eja"}

    def cli(self, *args):
        parser = argparse.ArgumentParser()
        reviews.add_commands(parser.add_subparsers(dest="cmd"))
        return reviews.handle(self.s, parser.parse_args(["code-review", *args]))

    def start(self, task=None, *, enable=True):
        task = task or self.write
        if enable:
            reviews.enable(self.s, task["id"], task["revision"])
        attempt = self.s.reserve(task["id"], task["revision"])
        agent = jobs.Agent(self.s, attempt["id"])
        agent.ack(1)
        return agent

    def submit(self, agent, rid, outcome="PASS", *, evidence=None, checks=None, files=None):
        a = self.s.binding(agent.sid)
        writing = self.s.task(a["task_id"])["mode"] == "write"
        return agent.submit_report(
            rid,
            outcome,
            "Periksa status",
            a["base_sha"],
            evidence or [],
            [{"name": "validasi JSON", "result": "PASS"}] if checks is None else checks,
            [],
            (["states.json"] if writing else []) if files is None else files,
        )

    def implement(self):
        worker = self.start()
        self.path.write_text('[\n  "completed",\n  "failed",\n  "canceled"\n]\n')
        self.submit(worker, "w1")
        return worker

    def reviewer(self):
        attempt = self.launch.call_args.args[1]
        agent = jobs.Agent(self.s, attempt["id"])
        agent.ack(1)
        return agent

    def test_enable_is_explicit_per_write_and_idempotent(self):
        self.assertFalse(self.cli("status", self.tid)["enabled"])
        with self.assertRaises(ValueError):
            self.cli("enable", self.task("audit")["id"], "1")
        with self.assertRaises(ValueError):
            self.cli("enable", self.tid, "2")
        enabled = self.cli("enable", self.tid, "1")
        self.assertTrue(enabled["enabled"])
        event = self.s.revision()
        self.assertEqual(self.cli("enable", self.tid, "1"), enabled)
        self.assertEqual(self.s.revision(), event)
        self.assertFalse(self.launch.called)
        peer = Store(self.home)
        self.addCleanup(peer.close)
        self.assertEqual(reviews.status(peer, self.tid), enabled)
        self.assertEqual(peer.sql("PRAGMA user_version").fetchone()[0], 4)

    def test_findings_reopen_the_same_attempt_then_a_fresh_reviewer_checks_the_fix(self):
        worker = self.implement()
        self.submit(worker, "w1")
        scheduler.drain(self.s)
        self.launch.assert_called_once()
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "w1", "Terlalu awal")
        reviewer = self.reviewer()
        review = reviewer.assignment()
        self.assertEqual((review["job"], review["mode"], review["paths"]), ("REVIEW", "read", []))
        self.assertNotEqual(reviewer.sid, worker.sid)
        self.assertEqual(self.s.binding(reviewer.sid)["root"], self.write["checkout"])
        target = review["code_review"]
        self.assertEqual(target["task_id"], self.tid)
        self.assertEqual(target["report"]["report_id"], "w1")
        self.assertEqual(target["previous_findings"], [])
        self.assertEqual(target["checkout"], self.write["checkout"])
        self.assertTrue(target["read_only"])
        self.assertEqual(len(target["digest"]), 64)
        self.assertIn("canceled", (Path(target["checkout"]) / "states.json").read_text())
        self.submit(reviewer, "r1", "ISSUES", evidence=[self.finding])
        self.submit(reviewer, "r1", "ISSUES", evidence=[self.finding])
        revision = worker.assignment()
        self.assertEqual(revision["revision"], 2)
        self.assertEqual(revision["state"], "running")
        self.assertEqual(revision["paths"], ["states.json"])
        self.assertEqual(revision["code_review"]["findings"], [self.finding])
        self.assertEqual(
            len(
                self.s.rows(
                    "SELECT * FROM deliveries WHERE target=? AND state='pending'", worker.sid
                )
            ),
            1,
        )
        with self.assertRaises(ValueError):
            self.submit(worker, "w2")
        worker.ack(2)
        with self.assertRaises(ValueError):
            self.submit(worker, "w1")
        self.path.write_text(self.path.read_text().replace("canceled", "cancelled"))
        self.assertEqual(json.loads(self.path.read_text())[-1], "cancelled")
        self.submit(worker, "w2")
        self.assertEqual(self.launch.call_count, 2)
        second = self.reviewer()
        self.assertNotEqual(second.sid, reviewer.sid)
        new = second.assignment()["code_review"]
        self.assertNotEqual(new["digest"], target["digest"])
        self.assertEqual(new["report_id"], "w2")
        self.assertEqual(new["previous_findings"], [self.finding])
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "w2", "Belum")
        self.submit(second, "r2")
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "w1", "Laporan lama")
        self.assertEqual(jobs.review(self.s, self.tid, "w2", "Diperiksa")["state"], "done")
        rounds = self.cli("status", self.tid)["rounds"]
        self.assertEqual([r["report_id"] for r in rounds], ["w1", "w2"])
        self.assertEqual([r["outcome"] for r in rounds], ["ISSUES", "PASS"])
        self.assertEqual(rounds[0]["findings"], [self.finding])
        self.assertEqual(rounds[0]["report"]["report_id"], "w1")
        self.assertEqual(rounds[0]["attempt_id"], worker.sid)
        self.assertEqual(rounds[0]["review_report_id"], "r1")
        self.assertEqual(rounds[0]["digest"], target["digest"])
        self.assertEqual(rounds[1]["digest"], new["digest"])
        self.assertEqual(git(self.api, "status", "--porcelain"), "")
        self.assertFalse(self.s.rows("PRAGMA foreign_key_check"))

    def test_reviewer_pass_with_open_gaps_keeps_writer_waiting(self):
        self.implement()
        reviewer = self.reviewer()
        with self.assertRaisesRegex(ValueError, "gaps"):
            reviewer.submit_report(
                "r1",
                "PASS",
                "Sebagian",
                reviewer.assignment()["base_sha"],
                [],
                [{"name": "JSON", "result": "PASS"}],
                ["Kontrak belum diperiksa"],
                [],
            )
        self.assertIsNone(self.cli("status", self.tid)["rounds"][0]["review_report_id"])
        self.submit(reviewer, "r1")
        self.assertEqual(jobs.review(self.s, self.tid, "w1", "OK")["state"], "done")

    def test_repeated_output_pauses_and_only_current_review_can_resume_once(self):
        worker = self.implement()
        self.submit(self.reviewer(), "r1", "ISSUES", evidence=[self.finding])
        worker.ack(2)
        self.submit(worker, "w2")
        self.submit(self.reviewer(), "r2", "ISSUES", evidence=[self.finding])
        state = self.cli("status", self.tid)
        self.assertEqual(state["paused"], "unchanged")
        board = next(t for t in dashboard.status(self.s)["tasks"] if t["id"] == self.tid)
        self.assertEqual(board["code_review"]["paused"], "unchanged")
        self.assertEqual(board["code_review"]["review_report_id"], "r2")
        self.assertEqual(state["state"], "review")
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "w2", "OK")
        with self.assertRaises(ValueError):
            reviews.resume(self.s, self.tid, "r1")
        original = self.path.read_text()
        self.path.write_text(original + " ")
        with self.assertRaises(ValueError):
            reviews.resume(self.s, self.tid, "r2")
        self.path.write_text(original)
        self.assertEqual(self.cli("resume", self.tid, "r2")["state"], "running")
        self.assertEqual(worker.assignment()["revision"], 3)
        with self.assertRaises(ValueError):
            reviews.resume(self.s, self.tid, "r2")
        self.assertEqual(worker.assignment()["paths"], ["states.json"])

    def test_two_automatic_fixes_then_stop_even_if_output_changes(self):
        worker = self.implement()
        for i in range(1, 4):
            if i > 1:
                worker.ack(i)
                self.path.write_text(self.path.read_text() + " ")
                self.submit(worker, f"w{i}")
            reviewer = self.reviewer()
            self.submit(reviewer, f"r{i}", "ISSUES", evidence=[self.finding])
        self.assertEqual(reviews.status(self.s, self.tid)["paused"], "limit")
        self.assertEqual(worker.assignment()["revision"], 3)
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))
        self.assertTrue(hc.retire(self.s, self.s.binding(worker.sid)))
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")
        self.assertEqual(
            handoff.preview(self.s, self.tid, "Periksa ulang")["findings"], [self.finding]
        )

    def test_claudia_can_authorize_one_extra_fix_only_on_verified_progress(self):
        limits.configure(self.s, {"max_workers": 5})
        from ork import mcp

        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")["id"]
        fix = mcp.tools(self.s, lead)["adaptive_review_fix"][1]
        worker = self.implement()
        other = dict(self.finding, line=2, finding="Periksa status awal")
        for i in range(1, 4):
            if i > 1:
                worker.ack(i)
                self.path.write_text(
                    self.path.read_text().replace(
                        "completed" if i == 2 else "corrected", "corrected" if i == 2 else "done"
                    )
                )
                self.submit(worker, f"w{i}")
            self.submit(
                self.reviewer(),
                f"r{i}",
                "ISSUES",
                evidence=[self.finding, other] if i < 3 else [self.finding],
            )
        self.assertTrue(reviews.status(self.s, self.tid)["adaptive_available"])
        diagnosis = "Literal pembatalan berbeda dari kontrak"
        for rid, reason in (("r2", diagnosis), ("r3", self.finding["finding"])):
            with self.assertRaises(ValueError):
                fix(self.tid, rid, reason, "Uji nilai JSON")
        old = self.path.read_text()
        self.path.write_text("[]")
        with self.assertRaises(ValueError):
            fix(self.tid, "r3", diagnosis, "Uji nilai JSON")
        self.path.write_text(old)
        self.assertEqual(fix(self.tid, "r3", diagnosis, "Uji nilai JSON")["state"], "running")
        self.assertIn(diagnosis, worker.assignment()["brief"])
        worker.ack(4)
        self.path.write_text(old.replace("canceled", "cancelled"))
        self.submit(worker, "w4")
        self.submit(self.reviewer(), "r4", "ISSUES", evidence=[self.finding])
        self.assertFalse(reviews.status(self.s, self.tid)["adaptive_available"])
        with self.assertRaises(ValueError):
            fix(self.tid, "r4", diagnosis, "Uji nilai JSON")
        self.assertEqual(len(self.s.rows("SELECT * FROM events WHERE kind='adaptive_repair'")), 1)

    def test_schedule_failure_rolls_back_the_submission_and_allows_safe_retry(self):
        worker = self.start()
        self.path.write_text("[]")
        self.s.sql("""CREATE TEMP TRIGGER unavailable BEFORE INSERT ON schedules
                   BEGIN SELECT RAISE(ABORT,'unavailable'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.submit(worker, "w1")
        self.assertEqual(self.s.task(self.tid)["state"], "running")
        self.assertFalse(reviews.status(self.s, self.tid)["rounds"])
        self.assertFalse(self.s.rows("SELECT * FROM tasks WHERE job='REVIEW'"))
        self.launch.assert_not_called()
        self.s.sql("DROP TRIGGER unavailable")
        self.submit(worker, "w1")
        self.launch.assert_called_once()

    def test_lost_launch_response_never_restarts_the_reviewer(self):
        self.launch.side_effect = TimeoutError()
        worker = self.implement()
        self.submit(worker, "w1")
        scheduler.drain(self.s)
        self.launch.assert_called_once()
        (row,) = reviews.status(self.s, self.tid)["rounds"]
        self.assertEqual(row["review_state"], "starting")
        self.assertEqual(row["review_attempt_id"], self.launch.call_args.args[1]["id"])
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "w1", "Belum")

    def test_manual_review_and_unselected_write_keep_their_normal_flow(self):
        manual = self.task("audit", job="REVIEW")
        reader = self.start(manual, enable=False)
        self.assertNotIn("code_review", reader.assignment())
        self.assertEqual(Path(self.s.binding(reader.sid)["root"]), self.api)
        self.submit(reader, "audit")
        self.assertEqual(self.s.task(manual["id"])["state"], "review")
        jobs.review(self.s, manual["id"], "audit", "OK")
        worker = self.start(enable=False)
        self.path.write_text("[]")
        self.submit(worker, "write")
        with self.assertRaises(ValueError):
            reviews.enable(self.s, self.tid, self.s.task(self.tid)["revision"])
        self.assertEqual(jobs.review(self.s, self.tid, "write", "OK")["state"], "done")
        self.launch.assert_not_called()

    def test_busy_queue_survives_reopen_and_racing_drains_only_dispatch_once(self):
        limits.configure(self.s, {"max_workers": 1})
        worker = self.implement()
        self.submit(worker, "w1")
        self.launch.assert_not_called()
        (row,) = reviews.status(self.s, self.tid)["rounds"]
        self.assertEqual(row["review_state"], "queued")
        self.assertIsNone(row["review_attempt_id"])
        self.assertEqual(self.s.binding(worker.sid)["active"], 1)
        gate = Barrier(2)

        def run(_):
            peer = Store(self.home)
            try:
                gate.wait(timeout=5)
                scheduler.drain(peer)
            finally:
                peer.close()

        self.s.sql("UPDATE metadata SET value='2' WHERE key='limits:max_workers'")
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(run, range(2)))
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[1]["task_id"], row["review_task_id"])
        self.assertEqual(self.launch.call_args.args[1]["root"], self.write["checkout"])
        self.assertEqual(limits.current(self.s)["active_workers"], 2)

    def test_drift_before_reservation_pauses_until_restored_and_rescheduled(self):
        limits.configure(self.s, {"max_workers": 1})
        self.implement()
        original = self.path.read_bytes()
        self.path.write_bytes(original.replace(b"canceled", b"modified"))
        limits.configure(self.s, {"max_workers": 2})
        self.launch.assert_not_called()
        (row,) = reviews.status(self.s, self.tid)["rounds"]
        task = self.s.task(row["review_task_id"])
        self.assertEqual(task["state"], "queued")
        self.assertIn("berubah", task["summary"])
        self.path.write_bytes(original)
        scheduler.drain(self.s)
        self.launch.assert_not_called()
        scheduler.schedule(self.s, task["id"], task["revision"])
        self.launch.assert_called_once()

    def test_plain_folder_detects_drift_at_assignment_submission_and_final_review(self):
        root = self.home.parent / "folder"
        root.mkdir()
        (root / "states.json").write_text("[]")
        self.s.register("folder", root, no_git=True)
        task = self.s.create("R2", "folder", "docs", "Edit", mode="write", paths=["states.json"])
        writer = self.start(task)
        path = Path(task["checkout"]) / "states.json"
        path.write_text('["AA"]')
        self.submit(writer, "folder")
        reviewer = self.reviewer()
        self.assertEqual(self.s.binding(reviewer.sid)["root"], str(path.parent))
        self.assertEqual(reviewer.assignment()["base_sha"], task["base_sha"])
        path.write_text('["BB"]')
        with self.assertRaises(ValueError):
            reviewer.assignment()
        with self.assertRaises(ValueError):
            self.submit(reviewer, "r")
        path.write_text('["AA"]')
        self.submit(reviewer, "r")
        path.write_text('["CC"]')
        with self.assertRaises(ValueError):
            jobs.review(self.s, task["id"], "folder", "Berubah")
        path.write_text('["AA"]')
        self.assertEqual(jobs.review(self.s, task["id"], "folder", "OK")["state"], "done")
        self.assertEqual((root / "states.json").read_text(), "[]")
        self.assertFalse((root / ".git").exists())

    def test_bad_implementation_never_schedules_or_consumes_a_report(self):
        worker = self.start()
        self.path.write_text("[]")
        for options in ({"files": []}, {"checks": [{"name": "uji", "result": "FAIL"}]}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.submit(worker, "w1", **options)
        (self.path.parent / "other").write_text("unexpected")
        with self.assertRaises(ValueError):
            self.submit(worker, "w1")
        self.assertEqual(self.s.task(self.tid)["state"], "running")
        self.assertFalse(reviews.status(self.s, self.tid)["rounds"])
        self.launch.assert_not_called()

    def test_invalid_findings_and_failed_checks_cannot_approve_or_reopen_the_writer(self):
        worker = self.implement()
        reviewer = self.reviewer()
        for evidence in (
            [],
            [{**self.finding, "line": True}],
            [{**self.finding, "line": 6}],
            [{**self.finding, "path": "../states.json"}],
        ):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                self.submit(reviewer, "r", "ISSUES", evidence=evidence)
        for checks in (
            [],
            [{"name": "uji", "result": "FAIL"}],
            [{"name": "uji", "result": "SKIP"}],
        ):
            with self.subTest(checks=checks), self.assertRaises(ValueError):
                self.submit(reviewer, "r", checks=checks, evidence=[self.finding])
        with self.assertRaises(ValueError):
            self.submit(reviewer, "r", files=["states.json"])
        self.assertEqual(worker.assignment()["revision"], 1)
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.submit(reviewer, "r", "BLOCKED", checks=[])
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "w1", "Tertahan")
        self.assertEqual(reviews.status(self.s, self.tid)["rounds"][0]["review_state"], "blocked")

    def test_pass_gates_dependency_review_and_still_requires_combined_tests(self):
        child = self.task(
            "fe", mode="write", paths=["states.json"], project="ui", depends_on=[self.tid]
        )
        self.implement()
        with self.assertRaises(ValueError):
            jobs.review_dependency(self.s, self.tid, "w1", "Belum")
        self.submit(self.reviewer(), "r1")
        content = self.path.read_bytes()
        self.path.write_text("[]")
        with self.assertRaises(ValueError):
            jobs.review_dependency(self.s, self.tid, "w1", "Berubah")
        self.path.write_bytes(content)
        jobs.review_dependency(self.s, self.tid, "w1", "Diperiksa")
        fe = self.start(child)
        (ref,) = fe.assignment()["dependency_results"]
        self.assertEqual(ref["checkout"], self.write["checkout"])
        other = Path(child["checkout"]) / "states.json"
        other.write_bytes(content)
        self.submit(fe, "fe")
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R1", "Belum")
        self.submit(self.reviewer(), "r2")
        with self.assertRaisesRegex(ValueError, "tes gabungan"):
            jobs.review(self.s, self.tid, "w1", "Belum")
        self.assertEqual(json.loads(other.read_text()), json.loads(self.path.read_text()))
        jobs.confirm_integration(self.s, "R1", "Isi JSON cocok")
        for tid, report in ((self.tid, "w1"), (child["id"], "fe")):
            self.assertEqual(jobs.review(self.s, tid, report, "Diperiksa")["state"], "done")

    def test_findings_on_deleted_files_use_verified_base_lines(self):
        for alias in ("api", "notes"):
            if alias == "notes":
                root = self.home.parent / "notes"
                root.mkdir()
                (root / "states.json").write_text("first\nsecond\n")
                self.s.register("notes", root, no_git=True)
                self.write = self.s.create(
                    "notes", "notes", "be", "edit", "write", paths=["states.json"]
                )
            agent = self.start()
            (Path(self.write["checkout"]) / "states.json").unlink()
            self.submit(agent, "delete-" + alias)
            reviewer = self.reviewer()
            issue = {**self.finding, "line": 1, "finding": "Penghapusan tidak diperlukan"}
            with self.assertRaises(ValueError):
                self.submit(reviewer, "bad-" + alias, "ISSUES", evidence=[{**issue, "line": 1000}])
            self.submit(reviewer, "review-" + alias, "ISSUES", evidence=[issue])
            self.assertEqual(agent.assignment()["code_review"]["findings"], [issue])

    def test_last_free_slot_waits_for_reviewer_not_unrelated_work(self):
        limits.configure(self.s, {"max_workers": 2})
        worker = self.start()
        self.path.write_text("[]")
        other = self.task("urgent")
        queued = scheduler.schedule(self.s, other["id"], 1, priority=100)
        self.assertEqual(queued["state"], "queued")
        self.assertFalse(queued["queue_error"])
        self.assertFalse(scheduler.has_ready(self.s))
        with self.assertRaisesRegex(ValueError, "reviewer"):
            self.s.reserve(other["id"], queued["revision"])
        self.submit(worker, "w1")
        self.assertEqual(self.s.task(other["id"])["state"], "queued")
        self.assertEqual(self.reviewer().assignment()["job"], "REVIEW")
        self.launch.assert_called_once()

    def test_independent_audit_cannot_take_automatic_review_slot(self):
        limits.configure(self.s, {"max_workers": 2})
        self.start()
        audit = self.task("audit", job="REVIEW")
        self.assertEqual(scheduler.schedule(self.s, audit["id"], 1)["state"], "queued")
        self.assertFalse(scheduler.has_ready(self.s))

    def test_write_waits_while_an_automatic_review_can_reopen_the_writer(self):
        self.implement()
        other = self.s.create("R2", "api", "new", "new", "write", paths=["states.json"])
        with self.assertRaisesRegex(ValueError, "Konflik"):
            self.s.reserve(other["id"], 1)
