import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, handoff, hc, jobs, limits, mcp, profiles, reviews
from ork.store import Store
from tests.test_store import Base


class Handoff(Base):
    next = "Periksa kembali hasil dan uji JSON"

    def stopped(self, task, *, change=False):
        sid = self.s.reserve(task["id"], 1)["id"]
        worker = jobs.Agent(self.s, sid)
        worker.ack(1)
        worker.progress("Periksa", "Baca status", ["states.json"], ["tes awal"])
        if change:
            (Path(task["checkout"]) / "states.json").write_text('["ready"]')
        hc.retire(self.s, self.s.binding(sid))
        return sid

    def test_coordinator_recovery_rechecks_snapshot_and_runs_once(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")["id"]
        recover = mcp.tools(self.s, lead)["recover_worker"][1]
        task = self.task(mode="write", paths=["states.json"])
        old = self.stopped(task, change=True)
        tid = task["id"]
        args = {
            "task_id": tid,
            "attempt_id": old,
            "revision": self.s.task(tid)["revision"],
            "next_steps": self.next,
        }
        pin = recover(**args)["fingerprint"]
        path = Path(task["checkout"]) / "states.json"
        path.write_text('["updated"]')
        with self.assertRaises(ValueError):
            recover(**args, fingerprint=pin)
        pin = recover(**args)["fingerprint"]
        with patch("ork.hc.launch_worker", side_effect=lambda s, a: a) as launch:
            a = recover(**args, fingerprint=pin)
            self.assertEqual(a["root"], task["checkout"])
            with self.assertRaises(ValueError):
                recover(**args, fingerprint=pin)
            worker = jobs.Agent(self.s, a["id"])
            worker.ack(1)
            hc.retire(self.s, self.s.binding(a["id"]))
            with self.assertRaises(ValueError):
                recover(**dict(args, attempt_id=a["id"], revision=self.s.task(tid)["revision"]))
            launch.assert_called_once()
        self.assertEqual(path.read_text(), '["updated"]')

    def test_coordinator_cannot_recover_uncertain_exit_or_unanswered_decision(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")["id"]
        recover = mcp.tools(self.s, lead)["recover_worker"][1]
        for missing in (True, False):
            t = self.task("missing" if missing else "unresolved")
            a = self.s.reserve(t["id"], 1)
            worker = jobs.Agent(self.s, a["id"])
            worker.ack(1)
            if not missing:
                worker.request_decision("Pilihan?", ["a", "b"], "1")
            hc.retire(self.s, self.s.binding(a["id"]), missing=missing)
            with self.assertRaises(ValueError):
                recover(
                    task_id=t["id"],
                    attempt_id=a["id"],
                    revision=self.s.task(t["id"])["revision"],
                    next_steps=self.next,
                )

    def test_operator_transfers_scoped_checkout_into_an_acknowledged_new_session(self):
        profile = profiles.save(self.s, "go", "Telusuri API", [])
        task = self.task(mode="write", paths=["states.json"], profile=profile["ref"])
        tid = task["id"]
        first = self.s.reserve(tid, 1)
        worker = jobs.Agent(self.s, first["id"])
        worker.ack(1)
        q = worker.request_decision("Nama status?", ["ready", "go"], "1")
        jobs.answer(self.s, q["id"], 1, "1")
        jobs.follow_up(self.s, tid, worker.sid, q["id"])
        worker.ack(2)
        worker.progress("Ubah", "Status baru", ["states.json"], ["cek awal"])
        path = Path(first["root"]) / "states.json"
        path.write_text('["ready"]')
        worker.submit_report(
            "first",
            "BLOCKED",
            "Menunggu alat",
            first["base_sha"],
            [],
            [],
            ["cek tes"],
            ["states.json"],
        )
        with self.assertRaisesRegex(ValueError, "aktif"):
            handoff.preview(self.s, tid, self.next)
        hc.retire(self.s, first)
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).parents[1] / "bin/ork.py"),
                "--home",
                str(self.home),
                "handoff",
                tid,
                "--next",
                self.next,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        view = json.loads(result.stdout)
        self.assertEqual(view["changed_files"], ["states.json"])
        self.assertEqual(view["progress"][-1]["checks"], ["cek awal"])
        self.assertEqual(view["decisions"][0]["answer"], "ready")
        self.assertEqual(view["last_report"]["gaps"], ["cek tes"])
        self.assertEqual(self.s.task(tid)["state"], "blocked")
        with patch("ork.hc.launch_worker", side_effect=lambda s, a: a):
            session = handoff.handle(
                self.s,
                argparse.Namespace(task_id=tid, next=self.next, confirm=view.pop("fingerprint")),
            )
        self.assertEqual(session["root"], first["root"])
        self.assertNotEqual(session["id"], worker.sid)
        with self.assertRaises(ValueError):
            worker.assignment()
        actions = mcp.tools(self.s, session["id"])
        data = actions["assignment"][1]()
        self.assertEqual(data["handoff"], view)
        self.assertEqual(data["profile"]["ref"], profile["ref"])
        self.assertIn("ready", data["brief"])
        self.assertEqual(data["paths"], ["states.json"])
        self.assertEqual(data["mode"], "write")
        self.assertEqual(data["base_sha"], first["base_sha"])
        self.assertEqual(path.read_text(), '["ready"]')
        self.assertNotEqual((self.api / "states.json").read_text(), path.read_text())
        args = (
            "second",
            "PASS",
            "selesai",
            data["base_sha"],
            [],
            [{"name": "json", "result": "PASS"}],
            [],
            data["paths"],
        )
        with self.assertRaises(ValueError):
            actions["submit_report"][1](*args)
        actions["ack"][1](1)
        actions["submit_report"][1](*args)
        self.assertEqual(jobs.review(self.s, tid, "second", "ok")["state"], "done")
        self.assertEqual(len(self.s.rows("SELECT * FROM reports")), 2)
        self.assertEqual(len(self.s.rows("SELECT * FROM grants")), 1)
        self.assertEqual(dashboard.status(self.s)["tasks"][0]["report_id"], "second")

    def test_folder_pin_includes_changed_bytes_next_steps_and_scope(self):
        source = self.home.parent / "plain"
        source.mkdir()
        (source / "states.json").write_text("[]")
        self.s.register("plain", source, no_git=True)
        task = self.task(project="plain", mode="write", paths=["states.json"])
        tid = task["id"]
        self.stopped(task, change=True)
        pin = handoff.preview(self.s, tid, self.next)["fingerprint"]
        with self.assertRaises(ValueError):
            handoff.reserve(self.s, tid, "tambahan", pin)
        checkout = Path(task["checkout"])
        (checkout / "states.json").write_text('["other"]')
        with self.assertRaisesRegex(ValueError, "Pratinjau"):
            handoff.reserve(self.s, tid, self.next, pin)
        (checkout / "extra").write_text("di luar izin")
        with self.assertRaises(ValueError):
            handoff.preview(self.s, tid, self.next)
        (checkout / "extra").unlink()
        pin = handoff.preview(self.s, tid, self.next)["fingerprint"]
        new = handoff.reserve(self.s, tid, self.next, pin)
        self.assertEqual(new["root"], str(checkout))
        self.assertEqual((source / "states.json").read_text(), "[]")

    def test_git_dirty_source_or_out_of_scope_worktree_refused(self):
        task = self.task(mode="write", paths=["states.json"])
        self.stopped(task, change=True)
        pin = handoff.preview(self.s, task["id"], self.next)["fingerprint"]
        (self.api / "other").write_text("local")
        with self.assertRaises(ValueError):
            handoff.reserve(self.s, task["id"], self.next, pin)
        (self.api / "other").unlink()
        (Path(task["checkout"]) / "other").write_text("unexpected")
        with self.assertRaises(ValueError):
            handoff.reserve(self.s, task["id"], self.next, pin)
        self.assertEqual(self.s.task(task["id"])["state"], "blocked")

    def test_changed_read_and_replaced_attempt_are_rejected(self):
        task = self.task()
        self.stopped(task)
        view = handoff.preview(self.s, task["id"], self.next)
        (self.api / "other").write_text("local")
        with self.assertRaises(ValueError):
            handoff.reserve(self.s, task["id"], self.next, view["fingerprint"])
        (self.api / "other").unlink()
        hc.retry_read(self.s, task["id"], view["revision"])
        with self.assertRaises(ValueError):
            handoff.reserve(self.s, task["id"], self.next, view["fingerprint"])

    def test_one_winner_and_failed_capacity_preserves_attempt(self):
        task = self.task()
        old = self.stopped(task)
        pin = handoff.preview(self.s, task["id"], self.next)["fingerprint"]
        other = self.s.reserve(self.task("other")["id"], 1)
        limits.configure(self.s, {"max_workers": 1})
        with self.assertRaisesRegex(ValueError, "Slot"):
            handoff.reserve(self.s, task["id"], self.next, pin)
        self.assertEqual(self.s.task(task["id"])["attempt_id"], old)
        self.assertEqual(self.s.task(task["id"])["state"], "blocked")
        hc.retire(self.s, other)

        def claim(_):
            store = Store(self.home)
            try:
                return handoff.reserve(store, task["id"], self.next, pin)
            except ValueError:
                return None
            finally:
                store.close()

        with ThreadPoolExecutor(2) as pool:
            winners = [a for a in pool.map(claim, range(2)) if a]
        self.assertEqual(len(winners), 1)
        assignment = jobs.Agent(self.s, winners[0]["id"]).assignment()
        self.assertEqual(assignment["mode"], "read")
        self.assertEqual(assignment["paths"], [])
        self.assertEqual(assignment["handoff"]["previous_id"], old)

    def test_independent_reviewer_handoff_preserves_verified_read_only_checkout(self):
        task = self.task(mode="write", paths=["states.json"])
        reviews.enable(self.s, task["id"], 1)
        writer = jobs.Agent(self.s, self.s.reserve(task["id"], 1)["id"])
        writer.ack(1)
        (Path(task["checkout"]) / "states.json").write_text('["ready"]')
        with patch("ork.hc.launch_worker", side_effect=lambda s, a: a):
            writer.submit_report(
                "first",
                "PASS",
                "hasil",
                task["base_sha"],
                [],
                [{"name": "tes", "result": "PASS"}],
                [],
                ["states.json"],
            )
        review = reviews.status(self.s, task["id"])["rounds"][0]
        tid = review["review_task_id"]
        old = self.s.binding(review["review_attempt_id"])
        hc.retire(self.s, old)
        pin = handoff.preview(self.s, tid, self.next)["fingerprint"]
        new = handoff.reserve(self.s, tid, self.next, pin)
        data = jobs.Agent(self.s, new["id"]).assignment()
        self.assertTrue(data["code_review"]["read_only"])
        self.assertEqual(data["paths"], [])
        self.assertEqual(new["root"], task["checkout"])

    def test_stopped_writer_keeps_detached_report_findings_and_history_owner(self):
        task = self.task(mode="write", paths=["states.json"])
        tid = task["id"]
        reviews.enable(self.s, tid, 1)
        worker = jobs.Agent(self.s, self.s.reserve(tid, 1)["id"])
        worker.ack(1)
        worker.progress("Periksa", "Progres lama")
        (Path(task["checkout"]) / "states.json").write_text("rusak")
        with patch("ork.hc.launch_worker", side_effect=lambda s, a: a):
            worker.submit_report(
                "first",
                "PASS",
                "hasil lama",
                task["base_sha"],
                [],
                [{"name": "tes", "result": "PASS"}],
                [],
                ["states.json"],
            )
        review = reviews.status(self.s, tid)["rounds"][0]
        reviewer = jobs.Agent(self.s, review["review_attempt_id"])
        reviewer.ack(1)
        issue = {"path": "states.json", "line": 1, "finding": "JSON tidak valid"}
        reviewer.submit_report(
            "review", "ISSUES", "Periksa JSON", task["base_sha"], [issue], [], [], []
        )
        hc.retire(self.s, self.s.binding(reviewer.sid))
        hc.retire(self.s, self.s.binding(worker.sid))
        view = handoff.preview(self.s, tid, self.next)
        self.assertEqual(view["last_report"]["report_id"], "first")
        self.assertEqual(view["findings"], [issue])
        self.s.reserve(self.task("lain", job=task["job"])["id"], 1)
        new = handoff.reserve(self.s, tid, self.next, view["fingerprint"])
        history = dashboard.status(self.s)["history"]
        event = next(r for r in history if r["summary"] == "Progres lama")
        self.assertEqual(event["attempt_id"], worker.sid)
        self.assertNotEqual(event["display_name"], new["display_name"])
        self.assertEqual(
            jobs.Agent(self.s, new["id"]).assignment()["code_review"]["findings"], [issue]
        )

    def test_pending_questions_remain_unanswered_and_unchanged_permissions(self):
        task = self.task()
        worker = jobs.Agent(self.s, self.s.reserve(task["id"], 1)["id"])
        worker.ack(1)
        q = worker.request_decision("Pilih satu", ["A", "B"], "1")
        hc.retire(self.s, self.s.binding(worker.sid))
        view = handoff.preview(self.s, task["id"], self.next)
        self.assertIsNone(view["decisions"][0]["answer"])
        self.assertEqual(view["decisions"][0]["status"], "cancelled")
        new = handoff.reserve(self.s, task["id"], self.next, view["fingerprint"])
        with self.assertRaises(ValueError):
            jobs.answer(self.s, q["id"], 1, "1")
        self.assertEqual(jobs.Agent(self.s, new["id"]).assignment()["paths"], [])
