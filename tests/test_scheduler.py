import json
import os
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from ork import cli, dashboard, hc, jobs, limits, mcp, scheduler
from ork.store import CapacityFull, Store, git
from tests.test_store import Base


class SmartQueue(Base):
    def setUp(self):
        super().setUp()
        self.launch = self.enterContext(patch("ork.hc.launch", side_effect=lambda s, a: a))
        lead = hc.start(self.s, self.home, "")
        self.launch.reset_mock()
        self.tools = mcp.tools(self.s, lead["id"])

    def schedule(self, t, **kw):
        return self.tools["schedule"][1](task_id=t["id"], revision=t["revision"], **kw)

    def hold(self):
        limits.configure(self.s, {"max_workers": 1})
        return self.s.reserve(self.task("hold")["id"], 1)

    def release(self, a):
        self.s.sql("UPDATE sessions SET terminal='t42' WHERE id=?", (a["id"],))
        idle = {"status": {"state": "idle"}, "turn": 3}
        with patch("ork.hc.active", return_value=idle), patch("ork.hc.call", return_value=None):
            hc.release(self.s, a["id"])

    def test_second_opinion_is_scoped_scheduled_once_and_never_writes(self):
        source = self.hold()
        worker = jobs.Agent(self.s, source["id"])
        worker.ack(1)
        worker.submit_report(
            "diagnosis",
            "ISSUES",
            "Sesi gagal",
            source["base_sha"],
            [],
            [{"name": "normal", "result": "PASS"}],
            ["Belum tahu penyebab"],
            [],
        )
        name = "investigate_report"
        self.assertNotIn(name, mcp.tools(self.s, source["id"]))
        investigate = self.tools[name][1]
        args = (source["task_id"], "diagnosis", "BE", "Bandingkan respons sesi dan menu")
        with self.assertRaises(ValueError):
            investigate(source["task_id"], "stale", "BE", args[-1])
        task = investigate(*args)
        self.assertEqual((task["request_id"], task["project"], task["mode"]), ("R1", "api", "read"))
        self.assertTrue(task["auto_dispatch"])
        self.assertEqual(task["state"], "queued")
        self.assertFalse(self.s.rows("SELECT * FROM grants"))
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))
        self.assertEqual(investigate(*args), task)
        with self.assertRaises(ValueError):
            investigate(*args[:3], "Hipotesis lain")
        other = investigate(*args[:2], "FE", "Periksa tampilan saat sesi gagal")
        self.assertNotEqual(task["id"], other["id"])
        self.tools["schedule"][1](task_id=other["id"], revision=other["revision"], pause=True)
        self.assertFalse(
            investigate(*args[:2], "FE", "Periksa tampilan saat sesi gagal")["auto_dispatch"]
        )
        limits.configure(self.s, {"max_workers": 2})
        self.assertEqual(self.launch.call_count, 1)
        self.assertEqual(self.launch.call_args.args[1]["task_id"], task["id"])
        self.assertEqual(investigate(*args)["state"], "starting")
        self.assertEqual(self.launch.call_count, 1)

    def test_replan_preserves_manual_scope_history_and_stale_guard(self):
        parent = self.task("parent")
        newer = self.task("newer")
        t = self.task("write", mode="write", paths=["states.json"], depends_on=[parent["id"]])
        grant = self.s.one("SELECT * FROM grants WHERE task_id=?", t["id"])
        replan = self.tools["replan_task"][1]
        with self.assertRaises(ValueError):
            replan(task_id=t["id"], revision=1, reason="Jangan mulai", priority=80)
        revised = replan(
            task_id=t["id"], revision=1, reason="Bukti tab", add_dependencies=[newer["id"]]
        )
        self.assertFalse(revised["auto_dispatch"])
        self.assertEqual(revised["revision"], 2)
        self.assertEqual(json.loads(revised["depends"]), [parent["id"], newer["id"]])
        self.assertEqual(grant, self.s.one("SELECT * FROM grants WHERE task_id=?", t["id"]))
        self.assertEqual(
            self.tools["timeline"][1](request_id="R1")[-1]["detail"]["reason"], "Bukti tab"
        )
        for f in (
            lambda: self.schedule(t),
            lambda: replan(
                task_id=t["id"], revision=1, reason="retry", add_dependencies=[newer["id"]]
            ),
        ):
            with self.assertRaises(ValueError):
                f()
        self.assertFalse(self.launch.called)

    def test_replan_changes_live_schedule_without_racing_dispatch(self):
        held = self.hold()
        self.assertNotIn("replan_task", mcp.tools(self.s, held["id"]))
        t = self.schedule(self.task("audit"), priority=30)
        parent = self.task("contract")
        replan = self.tools["replan_task"][1]
        updated = replan(
            task_id=t["id"],
            revision=t["revision"],
            reason="Kontrak baru",
            add_dependencies=[parent["id"]],
            priority=90,
        )
        self.assertEqual((updated["priority"], updated["auto_dispatch"]), (90, True))
        limits.configure(self.s, {"max_workers": 2})
        self.assertFalse(self.launch.called)
        self.schedule(parent)
        self.assertEqual(self.launch.call_args.args[1]["task_id"], parent["id"])
        with self.assertRaises(ValueError):
            replan(
                task_id=parent["id"],
                revision=self.s.task(parent["id"])["revision"],
                reason="Terlambat",
                add_dependencies=[t["id"]],
            )

    def test_replan_rejects_cycles_special_tasks_and_invalid_arguments_atomically(self):
        t = self.task("first")
        child = self.task("next", depends_on=[t["id"]])
        last = self.task("last", depends_on=[child["id"]])
        other = self.s.create("R2", "api", "other", "Outside")
        replan = self.tools["replan_task"][1]
        for deps in ([], [t["id"]], [last["id"]], [other["id"]], ["bad id"], "text"):
            with self.subTest(deps=deps), self.assertRaises(ValueError):
                replan(task_id=t["id"], revision=1, reason="Jangan ubah", add_dependencies=deps)
        self.s.sql("INSERT INTO metadata VALUES('workflow:R1','{}')")
        independent = self.task("free")
        with self.assertRaises(ValueError):
            replan(
                task_id=t["id"],
                revision=1,
                reason="Tidak boleh",
                add_dependencies=[independent["id"]],
            )
        self.assertEqual(self.s.task(t["id"]), t)
        self.assertFalse(self.s.rows("SELECT * FROM events WHERE kind='task_replanned'"))

    def test_concurrent_replans_cannot_create_cycle(self):
        ids = [self.task(label)["id"] for label in ("one", "two")]
        gate = Barrier(2)

        def change(index):
            store = Store(self.home)
            try:
                gate.wait(timeout=5)
                scheduler.replan_task(
                    store, store.lead()["id"], ids[index], 1, "Perlu hasil lain", [ids[1 - index]]
                )
                return True
            except ValueError as exc:
                self.assertIn("siklus", str(exc))
                return False
            finally:
                store.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(change, range(2))), 1)
        self.assertEqual(sorted(self.s.task(tid)["revision"] for tid in ids), [1, 2])

    def test_replan_priority_does_not_unpause_failed_launch(self):
        self.hold()
        t = self.schedule(self.task("ready"))
        replan = self.tools["replan_task"][1]
        updated = replan(task_id=t["id"], revision=t["revision"], reason="Tunda", priority=0)
        self.assertEqual(updated["priority"], 0)
        self.assertTrue(updated["auto_dispatch"])
        self.s.sql("UPDATE schedules SET error='check' WHERE task_id=?", (t["id"],))
        with self.assertRaises(ValueError):
            replan(task_id=t["id"], revision=updated["revision"], reason="Coba ulang", priority=80)
        self.assertFalse(self.launch.called)

    def test_priority_then_fifo_skip_blocked_and_unapproved(self):
        hold = self.hold()
        manual = self.task("manual")
        unscoped = self.task("legacy", mode="write")
        waiting = self.task("depends", depends_on=[manual["id"]])
        low, first, second = [self.task(key) for key in ("low", "first", "second")]
        for task, priority in [(waiting, 100), (low, 1), (first, 80), (second, 80)]:
            self.schedule(task, priority=priority)
        with self.assertRaisesRegex(ValueError, "cakupan|file"):
            self.schedule(unscoped)
        self.assertFalse(self.launch.called)
        self.assertEqual(self.s.binding(hold["id"]), hold)
        limits.configure(self.s, {"max_workers": 3})
        self.assertEqual(
            [c.args[1]["task_id"] for c in self.launch.call_args_list], [first["id"], second["id"]]
        )
        limits.configure(self.s, {"max_workers": 1})
        self.assertEqual(limits.current(self.s)["active_workers"], 3)
        self.assertEqual(self.s.binding(hold["id"]), hold)
        for t in (low, manual, unscoped, waiting):
            self.assertEqual(self.s.task(t["id"])["state"], "queued")
        rows = {t["id"]: t for t in dashboard.status(self.s)["tasks"]}
        self.assertFalse(rows[manual["id"]]["auto_dispatch"])
        self.assertTrue(rows[waiting["id"]]["auto_dispatch"])
        self.assertEqual(rows[waiting["id"]]["priority"], 100)
        self.assertFalse(rows[first["id"]]["auto_dispatch"])

    def test_cancel_pause_and_priority_changes_survive_reopen(self):
        self.hold()
        a, b, c = [self.schedule(self.task(key)) for key in ("a", "b", "c")]
        self.assertEqual(a["priority"], 50)
        paused = self.schedule(a, pause=True)
        self.assertFalse(paused["auto_dispatch"])
        with self.assertRaises(ValueError):
            self.schedule(a)
        cli.handle(self.s, Namespace(cmd="cancel", id=b["id"], revision=b["revision"]))
        self.schedule(c, priority=75)
        peer = Store(self.home)
        self.addCleanup(peer.close)
        limits.configure(peer, {"max_workers": 4})
        self.assertEqual(peer.task(a["id"])["state"], "queued")
        self.assertEqual(peer.task(b["id"])["state"], "cancelled")
        self.assertEqual(peer.task(c["id"])["state"], "starting")
        self.launch.assert_called_once()

    def test_parallel_triggers_one_start_and_no_oversubscription(self):
        self.hold()
        low = self.schedule(self.task("low"), priority=0)
        high = self.schedule(self.task("high"), priority=100)
        gate = Barrier(2)
        # Simulate a slot freed between processes, before either can drain.
        self.s.sql("UPDATE metadata SET value='2' WHERE key='limits:max_workers'")

        def run(_):
            peer = Store(self.home)
            try:
                gate.wait(timeout=5)
                scheduler.drain(peer)
            finally:
                peer.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(run, range(2)))
        self.launch.assert_called_once()
        self.assertEqual(self.s.task(high["id"])["state"], "starting")
        self.assertEqual(self.s.task(low["id"])["state"], "queued")
        self.assertEqual(limits.current(self.s)["active_workers"], 2)

    def test_review_unblocks_authorized_read_only(self):
        parent = self.task("read")
        a = self.s.reserve(parent["id"], 1)
        worker = mcp.tools(self.s, a["id"])
        self.assertTrue({"schedule", "review_dependency", "confirm_integration"}.isdisjoint(worker))
        self.assertNotIn("confirm_integration", self.tools)
        child = self.schedule(self.task("child", depends_on=[parent["id"]]))
        self.assertEqual(child["state"], "queued")
        worker["ack"][1](1)
        worker["submit_report"][1](
            "report", "PASS", "ok", a["base_sha"], [], [{"name": "check", "result": "PASS"}], [], []
        )
        self.assertFalse(self.launch.called)
        self.tools["review"][1](task_id=parent["id"], report_id="report", verdict="verified")
        self.assertEqual(self.s.task(child["id"])["state"], "starting")
        self.launch.assert_called_once()

    def test_pause_during_selection_invalidates_stale_reservation(self):
        self.hold()
        scheduled = self.schedule(self.task("pause"))
        reserve = self.s.reserve

        def racing_pause(tid, revision):
            self.schedule(scheduled, pause=True)
            return reserve(tid, revision)

        with patch.object(self.s, "reserve", side_effect=racing_pause):
            limits.configure(self.s, {"max_workers": 2})
        scheduler.drain(self.s)
        current = self.s.task(scheduled["id"])
        self.assertEqual(current["state"], "queued")
        self.assertFalse(self.launch.called)
        self.assertFalse(self.s.rows("SELECT * FROM schedules"))

    def test_verified_coordinator_recovers_missed_dispatch_after_capacity_race(self):
        self.hold()
        scheduled = self.schedule(self.task("recover"))
        with patch.object(self.s, "reserve", side_effect=CapacityFull("concurrent claim")):
            limits.configure(self.s, {"max_workers": 2})
        sid = self.s.lead()["id"]
        self.s.sql("UPDATE sessions SET registered=1,terminal='t1' WHERE id=?", (sid,))
        with patch.dict(os.environ, HC_TERMINAL_ID="wrong"), self.assertRaises(ValueError):
            mcp.resume_queue(self.s, sid)
        self.assertFalse(self.launch.called)
        with patch.dict(os.environ, HC_TERMINAL_ID="t1"), patch("ork.hc.active"):
            mcp.resume_queue(self.s, sid)
            mcp.resume_queue(self.s, sid)
        self.launch.assert_called_once()
        self.assertEqual(self.s.task(scheduled["id"])["state"], "starting")

    def test_invalid_priority_or_stale_revision_never_authorizes(self):
        t = self.task("a")
        for p in (True, -1, 101, 2.0, "3"):
            with self.subTest(p=p), self.assertRaises(ValueError):
                self.schedule(t, priority=p)
        with self.assertRaises(ValueError):
            self.schedule({**t, "revision": 2})
        self.assertEqual(self.s.task(t["id"]), t)
        self.assertFalse(self.launch.called)

    def test_drift_pauses_only_invalid_task_and_retries_only_after_reschedule(self):
        self.hold()
        bad = self.task("bad", mode="write", paths=["states.json"])
        self.schedule(bad, priority=100)
        good = self.schedule(self.task("good"))
        path = Path(bad["checkout"]) / "states.json"
        original = path.read_bytes()
        path.write_text("changed")
        limits.configure(self.s, {"max_workers": 3})
        self.assertEqual(self.s.task(good["id"])["state"], "starting")
        paused = next(t for t in dashboard.status(self.s)["tasks"] if t["id"] == bad["id"])
        self.assertTrue(paused["queue_error"])
        self.assertEqual(paused["state"], "queued")
        path.write_bytes(original)
        scheduler.drain(self.s)
        self.launch.assert_called_once()
        self.assertEqual(self.schedule(paused)["state"], "starting")
        self.assertEqual(self.launch.call_count, 2)

    def test_lost_launch_reply_keeps_reservation_until_recovery(self):
        self.launch.side_effect = TimeoutError("no reply")
        t = self.schedule(self.task("lost"))
        self.assertEqual(t["state"], "starting")
        scheduler.drain(self.s)
        self.launch.assert_called_once()
        self.assertTrue(self.s.binding(t["attempt_id"])["active"])
        self.assertTrue(self.s.rows("SELECT * FROM events WHERE kind='queue_error'"))

    def test_one_slot_be_then_fe_needs_intermediate_review_release_and_integration(self):
        limits.configure(self.s, {"max_workers": 1})
        be, fe = self.make_pair()
        self.schedule(fe)
        self.schedule(be)
        a = self.report(be, "backend")
        with self.assertRaisesRegex(ValueError, "belum selesai"):
            self.release(a)
        self.tools["review_dependency"][1](
            task_id=be["id"], report_id="backend", verdict="checked contract"
        )
        self.assertEqual(self.s.task(be["id"])["state"], "review")
        self.assertEqual(self.s.task(fe["id"])["state"], "queued")
        self.assertTrue(self.s.binding(a["id"])["active"])
        self.release(a)
        self.assertEqual(self.s.task(fe["id"])["state"], "starting")
        self.assertEqual(limits.current(self.s)["active_workers"], 1)
        self.report(fe, "frontend")
        self.assertEqual(self.launch.call_count, 2)
        self.finish(be, fe)

    def test_two_slots_review_starts_fe_with_current_checkout(self):
        be, fe = self.make_pair()
        self.schedule(fe)
        self.schedule(be)
        self.report(be, "backend")
        self.launch.assert_called_once()
        self.tools["review_dependency"][1](task_id=be["id"], report_id="backend", verdict="checked")
        self.assertEqual(self.s.task(fe["id"])["state"], "starting")
        self.report(fe, "frontend")
        self.finish(be, fe)

    def test_one_slot_independent_writes_can_release_without_sharing_results(self):
        limits.configure(self.s, {"max_workers": 1})
        be = self.task("be", mode="write", paths=["states.json"])
        fe = self.task("fe", project="ui", mode="write", paths=["states.json"])
        self.schedule(be)
        self.schedule(fe)
        a = self.report(be, "backend")
        jobs.review_dependency(self.s, be["id"], "backend", "checked")
        self.release(a)
        self.report(fe, "frontend")
        self.finish(be, fe)

    def make_pair(self):
        be = self.task("be", mode="write", paths=["states.json"])
        fe = self.task(
            "fe", project="ui", mode="write", paths=["states.json"], depends_on=[be["id"]]
        )
        return be, fe

    def report(self, task, rid):
        a = self.s.binding(self.s.task(task["id"])["attempt_id"])
        worker = jobs.Agent(self.s, a["id"])
        assignment = worker.assignment()
        worker.ack(assignment["revision"])
        path = Path(a["root"]) / "states.json"
        if not json.loads(task["depends"]):
            self.assertEqual(assignment["dependency_results"], [])
            path.write_text('["ready"]')
        else:
            (source,) = assignment["dependency_results"]
            self.assertTrue(source["read_only"])
            path.write_bytes((Path(source["checkout"]) / "states.json").read_bytes())
        self.assertEqual(json.loads(path.read_text()), ["ready"])
        worker.submit_report(
            rid,
            "PASS",
            "ok",
            task["base_sha"],
            [],
            [{"name": "parse", "result": "PASS"}],
            [],
            ["states.json"],
        )
        return a

    def finish(self, be, fe):
        with self.assertRaisesRegex(ValueError, "konfirmasi"):
            jobs.review(self.s, be["id"], "backend", "not yet")
        self.assertEqual(
            (Path(be["checkout"]) / "states.json").read_bytes(),
            (Path(fe["checkout"]) / "states.json").read_bytes(),
        )
        jobs.confirm_integration(self.s, "R1", "same JSON, OK")
        for t, rid in [(be, "backend"), (fe, "frontend")]:
            self.assertEqual(jobs.review(self.s, t["id"], rid, "checked")["state"], "done")
        for repo in (self.api, self.ui):
            self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_schedule_and_board_agree_on_zero_priority_pause_and_dispatch(self):
        self.hold()
        task = self.task("next")
        for options, expected in [
            ({"priority": 0}, (0, True)),
            ({"pause": True}, (None, False)),
            ({"priority": 20}, (20, True)),
        ]:
            task = self.schedule(task, **options)
            board = next(t for t in dashboard.status(self.s)["tasks"] if t["id"] == task["id"])
            for row in (task, board):
                self.assertEqual((row["priority"], row["auto_dispatch"]), expected)
                self.assertIsNone(row["queue_error"])
        limits.configure(self.s, {"max_workers": 2})
        board = next(t for t in dashboard.status(self.s)["tasks"] if t["id"] == task["id"])
        self.assertEqual(board["state"], "starting")
        self.assertIsNone(board["priority"])
        self.assertFalse(board["auto_dispatch"])

    def test_blocked_writer_keeps_its_assignment_when_claudia_asks_for_help(self):
        writer = self.task("writer", mode="write", paths=["states.json"])
        original = self.s.reserve(writer["id"], 1)
        agent = jobs.Agent(self.s, original["id"])
        agent.ack(1)
        agent.submit_report(
            "blocked-log", "BLOCKED", "Respons hilang", original["base_sha"], [], [], [], []
        )
        before = self.s.task(writer["id"])
        helper = self.tools["investigate_report"][1](
            writer["id"], "blocked-log", "QA", "Bandingkan jalur sesi dan menu"
        )
        assignment = jobs.Agent(self.s, helper["attempt_id"]).assignment()
        self.assertEqual(assignment["mode"], "read")
        self.assertEqual(assignment["paths"], [])
        self.assertEqual(assignment["dependency_results"], [])
        self.assertEqual(Path(self.s.binding(helper["attempt_id"])["root"]), self.api)
        self.assertEqual(self.s.task(writer["id"]), before)
        self.assertEqual(before["state"], "blocked")
        self.assertEqual(self.s.rows("SELECT task_id FROM grants"), [{"task_id": writer["id"]}])

    def test_provider_preflight_error_is_visible_in_queue(self):
        from ork import providers

        self.launch.side_effect = providers.Unavailable("Profil Codex tidak sesuai.")
        task = self.schedule(self.task("profile"))
        error = self.s.one(
            "SELECT summary FROM events WHERE task_id=? AND kind='queue_error'", task["id"]
        )
        self.assertIn("Profil Codex tidak sesuai.", error["summary"])

    def stopped_task(self, key="old", *, retire=True, report=True, **kwargs):
        task = self.task(key, job="QA", **kwargs)
        attempt = self.s.reserve(task["id"], 1)
        agent = jobs.Agent(self.s, attempt["id"])
        agent.ack(1)
        args = {"task_id": task["id"], "attempt_id": attempt["id"], "reason": "Versi lama diganti"}
        if report:
            args["report_id"] = "blocked-" + key
            agent.submit_report(
                args["report_id"], "BLOCKED", "TLS", attempt["base_sha"], [], [], ["TLS"], []
            )
        if retire:
            hc.retire(self.s, attempt)
        args["revision"] = self.s.task(task["id"])["revision"]
        return args

    def test_cancel_blocked_preserves_report_and_audit_without_a_terminal(self):
        args = self.stopped_task()
        cancel = self.tools["cancel_blocked"][1]
        report = self.tools["report"][1](args["task_id"])
        with patch("ork.hc.call", side_effect=AssertionError):
            result = cancel(**args)
            with self.assertRaises(ValueError):
                cancel(**args)
        self.assertEqual(result["state"], "cancelled")
        self.assertEqual(result["revision"], args["revision"] + 1)
        self.assertEqual(self.tools["report"][1](args["task_id"]), report)
        events = [e for e in self.tools["timeline"][1](request_id="R1") if e["kind"] == "cancelled"]
        self.assertEqual(len(events), 1)
        self.assertIn(args["reason"], events[0]["summary"])
        self.assertEqual(events[0]["detail"]["coordinator"], self.s.lead()["id"])
        self.assertEqual(events[0]["detail"]["report_id"], args["report_id"])
        self.assertEqual(events[0]["attempt_id"], args["attempt_id"])
        self.launch.assert_not_called()

    def test_cancel_blocked_requires_exact_inactive_attempt_and_report(self):
        args = self.stopped_task(retire=False)
        self.assertNotIn("cancel_blocked", mcp.tools(self.s, args["attempt_id"]))
        cancel = self.tools["cancel_blocked"][1]
        with self.assertRaises(ValueError):
            cancel(**args)
        hc.retire(self.s, self.s.binding(args["attempt_id"]))
        before = self.s.task(args["task_id"])
        for change in (
            {"revision": True},
            {"revision": 1},
            {"attempt_id": "other"},
            {"report_id": "wrong"},
            {"report_id": None},
            {"reason": " "},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                cancel(**(args | change))
        self.assertEqual(self.s.task(args["task_id"]), before)
        missing = self.stopped_task("lost", report=False)
        self.assertEqual(cancel(**missing)["state"], "cancelled")

    def test_cancel_blocked_rejects_active_checks_and_pending_refresh(self):
        cancel = self.tools["cancel_blocked"][1]
        args = self.stopped_task()
        self.s.sql(
            "INSERT INTO metadata VALUES(?,?)",
            ("worker_refresh:" + args["attempt_id"], '{"token":"pending"}'),
        )
        with self.assertRaisesRegex(ValueError, "diperbarui"):
            cancel(**args)
        other = self.stopped_task("check")
        self.s.sql(
            "INSERT INTO verification_runs VALUES('run',?,'unit',?)",
            (other["task_id"], '{"state":"RUNNING"}'),
        )
        with self.assertRaisesRegex(ValueError, "verifikasi"):
            cancel(**other)
        self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE kind='cancelled'"))

    def test_cancel_blocked_protects_writes_dependents_decisions_and_workflow(self):
        cancel = self.tools["cancel_blocked"][1]
        writer = self.stopped_task("write", mode="write", paths=["states.json"])
        parent = self.stopped_task("parent")
        self.task("child", depends_on=[parent["task_id"]])
        waiting = self.stopped_task("waiting")
        self.s.sql("INSERT INTO decisions(id,task_id) VALUES('open',?)", (waiting["task_id"],))
        for args in (writer, parent, waiting):
            with self.subTest(args=args), self.assertRaises(ValueError):
                cancel(**args)
            self.assertEqual(self.s.task(args["task_id"])["state"], "blocked")
        ordinary = self.stopped_task("workflow")
        self.s.sql("INSERT INTO metadata VALUES('workflow:R1','{}')")
        with self.assertRaises(ValueError):
            cancel(**ordinary)
        self.assertEqual(
            self.s.one("SELECT status FROM decisions WHERE id='open'")["status"], "open"
        )
