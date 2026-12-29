import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from ork import hc, jobs, limits, mcp, recurring, scheduler
from ork.store import Store
from tests.test_store import Base


class Recurring(Base):
    def setUp(self):
        super().setUp()
        self.start = int(datetime.fromisoformat("2027-01-01T08:00+07:00").timestamp())
        self.clock = self.enterContext(patch("ork.recurring.time", autospec=True))
        self.clock.time.return_value = self.start
        self.launch = self.enterContext(patch("ork.hc.launch_worker", side_effect=lambda s, a: a))

    def advance(self, minutes):
        self.clock.time.return_value += minutes * 60

    def cli(self, *args):
        data = subprocess.check_output(
            [
                sys.executable,
                "-B",
                str(Path(__file__).parents[1] / "bin/ork.py"),
                "--home",
                str(self.home),
                "recurring",
                *args,
            ],
            text=True,
        )
        return json.loads(data)

    def test_cli_create_list_pause_resume_and_history(self):
        job = self.cli("add", "mingguan", "api", "Laporkan perubahan", "--every-minutes", "10080")
        self.assertEqual(self.cli("list"), [job])
        self.assertTrue(self.cli("pause", "mingguan")["paused"])
        self.assertEqual(self.cli("tick"), {"runs": [], "started": []})
        self.assertFalse(self.cli("resume", "mingguan")["paused"])
        self.assertEqual(self.cli("history", "mingguan"), [])

    def test_interval_with_offset_coalesces_missed_runs_and_keeps_phase(self):
        row = recurring.create(self.s, "qa", "api", "Cek dependensi", 60, "2027-01-01T08:20+07:00")
        self.assertEqual(row["next_at"], "2027-01-01T01:20:00+00:00")
        self.assertFalse(recurring.due(self.s))
        self.advance(205)
        runs = recurring.tick(self.s)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["scheduled_at"], "2027-01-01T04:20:00+00:00")
        self.assertEqual(recurring.schedules(self.s)[0]["next_at"], "2027-01-01T05:20:00+00:00")
        self.assertEqual(recurring.tick(self.s), [])
        task = self.s.task(runs[0]["task_id"])
        self.assertEqual((task["mode"], task["state"]), ("read", "queued"))
        self.assertEqual(self.s.rows("SELECT * FROM grants"), [])
        self.assertFalse(self.launch.called)
        self.advance(60)
        self.assertTrue(recurring.tick(self.s)[0]["skipped"])
        self.assertEqual(len(self.s.rows("SELECT * FROM tasks")), 1)
        self.assertEqual(recurring.history(self.s, "qa", 1, 1)[0]["task_id"], task["id"])

    def test_resume_skips_paused_intervals_and_preserves_pending_work(self):
        recurring.create(self.s, "audit", "api", "Audit kode", 10)
        recurring.pause(self.s, "audit", True)
        self.advance(23)
        self.assertEqual(recurring.tick(self.s), [])
        self.assertEqual(
            recurring.pause(self.s, "audit", False)["next_at"], "2027-01-01T01:30:00+00:00"
        )
        self.assertFalse(recurring.due(self.s))
        self.advance(7)
        tid = recurring.tick(self.s)[0]["task_id"]
        recurring.pause(self.s, "audit", True)
        self.assertEqual(scheduler.allocation(self.s)["next_tasks"], [tid])

    def test_history_and_next_run_waiting_for_slot_after_final_review(self):
        limits.configure(self.s, {"max_workers": 1})
        recurring.create(self.s, "audit", "api", "Audit kode", 10)
        self.advance(10)
        tid = recurring.tick(self.s)[0]["task_id"]
        attempt = scheduler.drain(self.s)[0]
        agent = jobs.Agent(self.s, attempt["id"])
        agent.ack(1)
        agent.submit_report(
            "r1",
            "PASS",
            "Valid",
            attempt["base_sha"],
            [],
            [{"name": "cek", "result": "PASS"}],
            [],
            [],
        )
        row = recurring.history(self.s, "audit")[0]
        self.assertEqual(row["state"], "review")
        self.assertEqual(row["report"]["summary"], "Valid")
        self.advance(10)
        self.assertTrue(recurring.tick(self.s)[0]["skipped"])
        jobs.review(self.s, tid, "r1", "Sesuai")
        self.advance(10)
        second = recurring.tick(self.s)[0]
        self.assertNotEqual(second["task_id"], tid)
        self.assertEqual(scheduler.drain(self.s), [])
        self.assertTrue(self.s.binding(attempt["id"])["active"])
        self.assertEqual(
            [r["state"] for r in recurring.history(self.s, "audit")], ["queued", None, "done"]
        )

        hc.retire(self.s, attempt)
        self.assertEqual(scheduler.drain(self.s)[0]["task_id"], second["task_id"])

    def test_simultaneous_ticks_enqueue_once(self):
        recurring.create(self.s, "audit", "api", "Audit kode", 5)
        self.advance(5)
        gate = Barrier(2)

        def run(_):
            peer = Store(self.home)
            try:
                gate.wait(timeout=5)
                return recurring.tick(peer)
            finally:
                peer.close()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(map(len, pool.map(run, range(2)))), 1)
        self.assertEqual(len(self.s.rows("SELECT * FROM schedules")), 1)
        self.assertEqual(len(recurring.history(self.s, "audit")), 1)
        self.assertEqual(self.s.rows("PRAGMA foreign_key_check"), [])

    def test_only_verified_claudia_can_tick_automatically(self):
        recurring.create(self.s, "audit", "api", "Audit kode", 5)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        self.advance(5)
        mcp.resume_queue(self.s, lead["id"])
        self.assertFalse(recurring.history(self.s, "audit"))
        self.s.sql("UPDATE sessions SET registered=1,terminal='t1' WHERE id=?", (lead["id"],))
        with patch.dict(os.environ, HC_TERMINAL_ID="wrong"), self.assertRaises(ValueError):
            mcp.resume_queue(self.s, lead["id"])
        self.assertFalse(recurring.history(self.s, "audit"))
        with patch.dict(os.environ, HC_TERMINAL_ID="t1"), patch("ork.hc.active"):
            mcp.resume_queue(self.s, lead["id"])
            mcp.resume_queue(self.s, lead["id"])
        self.launch.assert_called_once()
        self.assertEqual(recurring.history(self.s, "audit")[0]["state"], "starting")

    def test_removal_pauses_even_if_alias_restored(self):
        recurring.create(self.s, "audit", "api", "Audit kode", 5)
        self.s.remove_project("api")
        self.s.register("api", self.api)
        self.advance(5)
        self.assertTrue(recurring.schedules(self.s)[0]["paused"])
        self.assertEqual(recurring.tick(self.s), [])

    def test_replaced_root_pauses_only_bad_schedule(self):
        for alias in ("api", "ui"):
            recurring.create(self.s, alias, alias, "Audit kode", 5)
        self.api.rename(self.api.with_name("old"))
        self.api.mkdir()
        self.advance(5)
        runs = recurring.tick(self.s)
        self.assertTrue(runs[0]["skipped"])
        self.assertTrue(recurring.schedules(self.s)[0]["paused"])
        self.assertTrue(runs[1]["task_id"])
        scheduler.drain(self.s)
        self.launch.assert_called_once()

    def test_replacement_after_enqueuing_fails_reservation(self):
        folder = self.api.parent / "plain"
        folder.mkdir()
        self.s.register("plain", folder, no_git=True)
        recurring.create(self.s, "audit", "plain", "Audit kode", 1)
        self.advance(1)
        recurring.tick(self.s)
        folder.rename(folder.with_name("old"))
        folder.mkdir()
        scheduler.drain(self.s)
        self.assertFalse(self.launch.called)
        self.assertIn("berubah", recurring.history(self.s, "audit")[0]["queue_error"])

    def test_validation_never_overwrites_schedule(self):
        for delta in (0, -1, True, 3.2, 525601):
            with self.assertRaises(ValueError):
                recurring.create(self.s, "audit", "api", "Audit kode", delta)
        for stamp in ("2027-01-02T08:00", "2020-01-01T00:00Z", "besok"):
            with self.assertRaises(ValueError):
                recurring.create(self.s, "audit", "api", "Audit kode", 5, stamp)
        with self.assertRaises(ValueError):
            recurring.create(self.s, "audit", "api", "token=abcde123", 5)
        row = recurring.create(self.s, "audit", "api", "Audit kode", 5)
        with self.assertRaises(ValueError):
            recurring.create(self.s, "audit", "ui", "Audit lain", 10)
        self.assertEqual(recurring.schedules(self.s), [row])
