import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from ork import dashboard, hc, jobs, limits, mcp, scheduler, timeline
from ork.store import Store
from tests.test_store import Base


class AutoRelease(Base):
    def setUp(self):
        super().setUp()
        self.pool = {}
        self.killed = []
        self.screen = {
            "how": "screen",
            "complete": True,
            "text": "Selesai\n\n» Ask Codex to do anything\n\n  GPT · ~/api\n  ? for shortcuts",
        }
        self.launch = self.enterContext(patch("ork.hc.launch", side_effect=lambda s, a: a))
        self.enterContext(patch("ork.hc.call", side_effect=self.core))
        self.enterContext(patch("ork.tracker.capture_model"))
        self.lead = hc.start(self.s, self.home, "")["id"]
        self.connect(self.lead)
        self.enterContext(patch.dict(os.environ, HC_TERMINAL_ID="t1"))
        self.launch.reset_mock()

    def connect(self, sid):
        a = self.s.binding(sid)
        pid = len(self.pool) + 1
        address = f"t{pid}"
        data = {
            "address": address,
            "cwd": a["root"],
            "state": "live",
            "pid": pid,
            "created_ms": pid + 20,
            "labels": {"ork": self.s.instance, "ork.session": sid},
            "status": {"app": "codex", "state": "idle"},
            "foreground": {"pid": pid, "name": "codex", "cwd": a["root"]},
            "turn": 3,
            "screen": "exact",
        }
        self.pool[address] = data
        hc.attach(self.s, a, data)
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (sid,))
        return data

    def worker(self, state="done"):
        task = self.task(f"worker-{len(self.pool)}")
        sid = self.s.reserve(task["id"], 1)["id"]
        data = self.connect(sid)
        jobs.Agent(self.s, sid).ack(1)
        self.s.change(task["id"], state, state)
        return data

    def core(self, cmd, *args):
        if cmd == "ls":
            return {
                "terminals": [
                    {
                        "name": "ork-" + row["labels"]["ork.session"],
                        "address": row["address"],
                        "state": row["state"],
                    }
                    for row in self.pool.values()
                    if "--all" in args or row["state"] == "live"
                ]
            }
        if cmd == "get":
            return self.pool.get(args[0])
        if cmd == "read":
            return self.screen
        self.assertEqual(cmd, "kill")
        self.killed.append(args[0])
        self.pool[args[0]]["state"] = "finished"
        return {}

    def test_cancel_during_launch(self):
        limits.configure(self.s, {"max_workers": 1})
        tid = self.task()["id"]
        a = self.s.reserve(tid, 1)
        rev = self.s.task(tid)["revision"]

        def delayed(s, attempt):
            result = jobs.cancel(s, tid, rev)
            self.assertEqual(result["state"], "cancelled")
            self.assertTrue(result["stop_pending"])
            self.assertEqual(limits.current(s)["available_workers"], 0)
            self.connect(attempt["id"])
            return s.binding(attempt["id"])

        self.launch.side_effect = delayed
        hc.launch_worker(self.s, a)
        self.assertEqual(self.killed, ["t2"])
        self.assertEqual(limits.current(self.s)["available_workers"], 1)
        self.assertEqual(jobs.cancel(self.s, tid, rev + 1)["revision"], rev + 1)
        with self.assertRaises(ValueError):
            jobs.cancel(self.s, tid, rev)
        self.s.reserve(self.task("next")["id"], 1)

    def test_cancel_waits_for_confirmed_exit_before_draining(self):
        limits.configure(self.s, {"max_workers": 1})
        tid = self.task()["id"]
        sid = self.s.reserve(tid, 1)["id"]
        data = self.connect(sid)
        other = self.task("next")["id"]
        scheduler.schedule(self.s, other, 1)
        kills = []

        def delayed(cmd, *args):
            if cmd == "kill":
                kills.append(args)
                return {}
            return self.core(cmd, *args)

        with patch("ork.hc.call", side_effect=delayed):
            rev = self.s.task(tid)["revision"]
            self.assertTrue(jobs.cancel(self.s, tid, rev)["stop_pending"])
            self.assertTrue(jobs.cancel(self.s, tid, rev + 1)["stop_pending"])
            self.assertEqual(kills, [("t2",)])
            self.assertEqual(self.s.task(other)["state"], "queued")
            data["state"] = "finished"
            hc.recover(self.s, True)
            self.assertEqual(self.s.task(other)["state"], "starting")
            self.assertFalse(jobs.cancel(self.s, tid, rev + 1)["stop_pending"])
            self.assertFalse(hc.pending_cancel(self.s, sid))
            self.assertEqual(limits.current(self.s)["active_workers"], 1)

    def test_cancel_recover_after_core_outage(self):
        tid = self.task()["id"]
        a = self.s.reserve(tid, 1)
        data = self.connect(a["id"])
        data["status"]["state"] = "working"
        with patch("ork.hc.call", side_effect=OSError("offline")):
            jobs.cancel(self.s, tid, self.s.task(tid)["revision"])
        self.assertEqual(limits.current(self.s)["active_workers"], 1)
        interrupts = []

        def core(cmd, *args):
            if cmd == "interrupt":
                interrupts.append(args)
                return {}
            return self.core(cmd, *args)

        with patch("ork.hc.call", side_effect=core):
            hc.recover(self.s, False)
            self.assertFalse(interrupts)
            data["pid"] += 1
            hc.recover(self.s, True)
            self.assertFalse(interrupts)
            data["pid"] -= 1
            hc.recover(self.s, True)
            hc.recover(self.s, True)
            self.assertEqual(interrupts, [("t2",)])
            self.assertEqual(limits.current(self.s)["active_workers"], 1)
            data["status"]["state"] = "idle"
            hc.recover(self.s, True)
            hc.recover(self.s, True)
            self.assertEqual(self.killed, ["t2"])
            self.assertEqual(limits.current(self.s)["active_workers"], 0)

    def tick(self):
        mcp.resume_queue(self.s, self.lead)

    def blocked_report(self):
        a = self.s.reserve(self.task("blocked", job="QA")["id"], 1)
        data = self.connect(a["id"])
        worker = jobs.Agent(self.s, a["id"])
        worker.ack(1)
        worker.submit_report("qa1", "BLOCKED", "Server mati", a["base_sha"], [], [], ["QA"], [])
        row = dashboard.lead_view(self.s)["workers"][0]
        self.assertEqual(row["blocked_report"], "qa1")
        return data, {
            "attempt_id": a["id"],
            "reason": "Server belum tersedia, bukti untuk serah terima lengkap.",
            "release_target": row["release_target"],
            "release_turn": row["release_turn"],
        }

    def test_claudia_releases_blocked_once_without_enabling_auto_release(self):
        data, args = self.blocked_report()
        sid = args["attempt_id"]
        tid = self.s.binding(sid)["task_id"]
        before = self.s.task(tid)
        limits.configure(self.s, {"max_workers": 1})
        queued = self.task("waiting")
        scheduler.schedule(self.s, queued["id"], 1)
        tools = mcp.tools(self.s, self.lead)
        self.assertNotIn("release", mcp.tools(self.s, sid))
        msg = {"method": "tools/call", "params": {"name": "release", "arguments": args}}
        with patch.dict(os.environ, HC_TERMINAL_ID="other"):
            self.assertTrue(mcp.rpc(self.s, self.lead, tools, msg)["isError"])
        self.tick()
        self.assertFalse(self.killed)
        result = mcp.rpc(self.s, self.lead, tools, msg)
        self.assertNotIn("isError", result, result)
        self.assertTrue(mcp.rpc(self.s, self.lead, tools, msg)["isError"])
        self.assertEqual(self.killed, [data["address"]])
        self.assertEqual(self.s.task(tid), before)
        self.assertEqual(tools["report"][1](tid)["report_id"], "qa1")
        self.assertEqual(self.s.task(queued["id"])["state"], "starting")
        self.assertFalse(limits.current(self.s)["auto_release"])
        closed = [e for e in timeline.read(self.s, "R1") if e["kind"] == "closed"]
        self.assertEqual(len(closed), 1)
        self.assertIn("Claudia", closed[0]["summary"])
        self.assertIn(args["reason"], closed[0]["summary"])

    def test_claudia_assesses_stuck_workers_across_task_states(self):
        release = mcp.tools(self.s, self.lead)["release"][1]
        for state in ("starting", "running", "review", "done", "failed", "cancelled", "blocked"):
            with self.subTest(state=state):
                a = self.s.reserve(self.task(state)["id"], 1)
                terminal = self.connect(a["id"])
                if state != "starting":
                    agent = jobs.Agent(self.s, a["id"])
                    agent.ack(1)
                    if state == "review":
                        agent.submit_report(
                            "review1",
                            "PASS",
                            "ok",
                            a["base_sha"],
                            [],
                            [{"name": "tes", "result": "PASS"}],
                            [],
                            [],
                        )
                    else:
                        self.s.change(a["task_id"], state, "Periksa")
                row = dashboard.lead_view(self.s)["workers"][0]
                args = {
                    "expected_turn": row["release_turn"],
                    "expected_target": row["release_target"],
                }
                with self.assertRaises(ValueError):
                    hc.release(self.s, a["id"], **args)
                result = release(
                    a["id"],
                    "Sesi tertinggal. Periksa hasil parsial.",
                    row["release_turn"],
                    row["release_target"],
                )
                expected = "blocked" if state in ("starting", "running") else state
                self.assertEqual(result["task_state"], expected)
                self.assertEqual(self.s.task(a["task_id"])["state"], expected)
                self.assertEqual(self.killed.count(terminal["address"]), 1)
                if state == "review":
                    self.assertEqual(
                        mcp.tools(self.s, self.lead)["report"][1](a["task_id"])["report_id"],
                        "review1",
                    )

    def test_stuck_running_worker_kept_when_progress_or_draft_changes(self):
        data = self.worker("running")
        sid = data["labels"]["ork.session"]
        tid = self.s.binding(sid)["task_id"]
        release = mcp.tools(self.s, self.lead)["release"][1]
        row = dashboard.lead_view(self.s)["workers"][0]
        self.s.change(tid, "running", "Ada progres")
        with self.assertRaises(ValueError):
            release(sid, "Macet", row["release_turn"], row["release_target"])
        row = dashboard.lead_view(self.s)["workers"][0]

        def typed(cmd, *args):
            response = self.core(cmd, *args)
            if cmd == "read":
                self.screen = dict(self.screen, text="» draf baru")
            return response

        with patch("ork.hc.call", side_effect=typed), self.assertRaises(ValueError):
            release(sid, "Macet", row["release_turn"], row["release_target"])
        self.assertFalse(self.killed)
        self.assertEqual(self.s.task(tid)["state"], "running")

    def test_claudia_requires_current_blocked_report_idle_empty_and_explicit_reason(self):
        data, args = self.blocked_report()
        sid = args["attempt_id"]
        tid = self.s.binding(sid)["task_id"]
        release = mcp.tools(self.s, self.lead)["release"][1]
        for change in (
            {"reason": " "},
            {"reason": "token=abcdefg"},
            {"release_target": None},
            {"release_turn": None},
            {"release_turn": 4},
            {"release_target": "stale"},
        ):
            with self.assertRaises(ValueError):
                release(**(args | change))
        for change in (
            {"screen": "partial"},
            {"records": {"pending": {}}},
            {"pid": 333},
            {"status": {"app": "codex", "state": "working"}},
            {"status": {"app": "codex", "state": "blocked"}},
        ):
            with patch.dict(data, change), self.assertRaises(ValueError):
                release(**args)
        with patch.dict(self.screen, text="» draf"), self.assertRaises(ValueError):
            release(**args)
        self.s.sql("INSERT INTO decisions(id,attempt_id) VALUES('d',?)", (sid,))
        with self.assertRaises(ValueError):
            release(**args)
        self.s.sql("UPDATE decisions SET attempt_id=? WHERE id='d'", (self.lead,))
        self.s.sql("INSERT INTO metadata VALUES('qa_recheck:d',?)", (tid,))
        with self.assertRaises(ValueError):
            release(**args)
        self.s.sql("UPDATE decisions SET status='cancelled'")
        self.s.event(None, "message", "pending", sid)
        with self.assertRaises(ValueError):
            release(**args)
        self.s.sql("UPDATE deliveries SET state='acked' WHERE target=?", (sid,))
        self.s.change(tid, "blocked", "Kendala lain")
        with self.assertRaises(ValueError):
            release(**args)
        self.s.change(tid, "done", "Selesai")
        with self.assertRaises(ValueError):
            release(**args)
        self.assertTrue(release(sid)["confirmation_required"])
        self.assertFalse(self.killed)

    def test_blocked_monitor_confirmation_and_last_check_before_closing(self):
        data, args = self.blocked_report()
        sid = args["attempt_id"]

        def change(cmd, *parts):
            if cmd == "read":
                self.s.event(None, "message", "follow up", sid)
            return self.core(cmd, *parts)

        with patch("ork.hc.call", side_effect=change), self.assertRaises(ValueError):
            mcp.tools(self.s, self.lead)["release"][1](**args)
        self.assertFalse(self.killed)
        self.assertNotIn("release_turn", dashboard.status(self.s, True)["workers"][0])
        self.s.sql("UPDATE deliveries SET state='acked' WHERE target=?", (sid,))
        with self.assertRaises(ValueError):
            hc.release(self.s, sid, expected_turn=data["turn"])
        hc.release(self.s, sid, expected_turn=data["turn"], expected_target=args["release_target"])
        self.assertEqual(self.killed, [data["address"]])

    def test_off_and_proposal_do_not_close_then_review_releases_slot_once(self):
        limits.configure(self.s, {"max_workers": 1})
        task = self.task("writer", mode="write", paths=["states.json"])
        a = self.s.reserve(task["id"], 1)
        data = self.connect(a["id"])
        worker = jobs.Agent(self.s, a["id"])
        worker.ack(1)
        path = Path(a["root"]) / "states.json"
        path.write_text('["ready"]')
        worker.submit_report(
            "report",
            "PASS",
            "ok",
            a["base_sha"],
            [],
            [{"name": "check", "result": "PASS"}],
            [],
            ["states.json"],
        )
        next_task = self.task("next", depends_on=[task["id"]])
        jobs.review_dependency(self.s, task["id"], "report", "checked")
        scheduler.schedule(self.s, next_task["id"], 1)
        limits.configure(self.s, {"auto_release": True})
        self.tick()
        self.assertEqual(self.killed, [])
        limits.configure(self.s, {"auto_release": False})
        jobs.review(self.s, task["id"], "report", "ok")
        tools = mcp.tools(self.s, self.lead)
        self.assertTrue(tools["release"][1](a["id"])["confirmation_required"])
        self.tick()
        self.assertEqual(self.killed, [])
        self.assertEqual(self.s.task(next_task["id"])["state"], "queued")
        limits.configure(self.s, {"auto_release": True})
        self.tick()
        self.tick()
        self.assertEqual(self.killed, [data["address"]])
        self.assertEqual(self.s.task(next_task["id"])["state"], "starting")
        self.launch.assert_called_once()
        self.assertEqual(self.s.task(task["id"])["state"], "done")
        self.assertEqual(path.read_text(), '["ready"]')
        self.assertEqual(tools["report"][1](task["id"])["report_id"], "report")
        closed = [e for e in timeline.read(self.s, "R1") if e["kind"] == "closed"]
        self.assertEqual([e["attempt_id"] for e in closed], [a["id"]])
        self.assertIn("otomatis", closed[0]["summary"])

    def test_only_verified_lead_can_close_final_workers_even_without_queue(self):
        limits.configure(self.s, {"auto_release": True})
        self.worker("blocked")
        failed = self.worker("failed")
        failed["status"]["state"] = "done"
        cancelled = self.worker("cancelled")
        mcp.resume_queue(self.s, failed["labels"]["ork.session"])
        with patch.dict(os.environ, HC_TERMINAL_ID="wrong"), self.assertRaises(ValueError):
            self.tick()
        self.s.sql("UPDATE sessions SET registered=0 WHERE id=?", (self.lead,))
        self.tick()
        self.assertIs(dashboard.status(self.s, True)["coordinator"]["registered"], False)
        self.assertEqual(self.killed, [])
        mcp.authorize(self.s, self.lead)
        self.assertIs(dashboard.status(self.s, True)["coordinator"]["registered"], True)
        self.tick()
        self.assertEqual(self.killed, [failed["address"], cancelled["address"]])
        self.assertEqual(limits.current(self.s)["active_workers"], 1)
        self.assertEqual(self.s.lead()["id"], self.lead)

    def test_wrapped_codex_footer_recognizes_empty_input_but_not_a_draft_or_menu(self):
        data, args = self.blocked_report()
        footer = (
            "› Ask Codex to do anything\n\n"
            "  GPT-6.3 Astra medium · ~/example · Your Ork display name is\n"
            "  Example [QA]. You are one loc…\n"
            "  ← for agents · ? for shortcuts      ⚠ 4 warnings · f2 to view"
        )
        release = mcp.tools(self.s, self.lead)["release"][1]
        for invalid in (
            footer.replace("› Ask Codex to do anything", "› draf"),
            footer.replace("\n\n", "\n  draf lanjutan\n"),
            footer.rsplit("\n", 1)[0] + "\n  ↑ previous · ↓ next · enter expand · esc back",
            footer + "\n  Harap jawab",
        ):
            with patch.dict(self.screen, text=invalid), self.assertRaises(ValueError):
                release(**args)
        self.assertFalse(self.killed)
        with patch.dict(self.screen, text=footer):
            release(**args)
        self.assertEqual(self.killed, [data["address"]])

    def test_busy_unverified_pending_and_unsent_input_are_preserved(self):
        limits.configure(self.s, {"auto_release": True})
        data = self.worker()
        sid = data["labels"]["ork.session"]
        for change in (
            {"status": {"app": "codex", "state": "working"}},
            {"records": {"dialog": {"state": "blocked"}}},
            {"screen": "unknown"},
            {"turn": 0},
            {"labels": {"ork": "foreign", "ork.session": sid}},
            {"pid": 999},
        ):
            with self.subTest(change=change), patch.dict(data, change):
                self.tick()
                self.assertEqual(self.killed, [])
        for change in (
            {"complete": False},
            {"how": "history"},
            {"text": "» Ask Codex to do anything\n\n  GPT\n\n» draf saya\n\n  GPT"},
            {"text": "» Ask Codex to do anything\n  draf lanjutan\n  GPT\n  ? for shortcuts"},
            {"text": "format lain"},
        ):
            with self.subTest(change=change), patch.dict(self.screen, change):
                self.tick()
                self.assertEqual(self.killed, [])
        self.s.sql("INSERT INTO metadata VALUES(?, '{}')", ("worker_refresh:" + sid,))
        self.tick()
        self.s.sql("DELETE FROM metadata WHERE key=?", ("worker_refresh:" + sid,))
        for field in ("registered", "ack"):
            self.s.sql(f"UPDATE sessions SET {field}=0 WHERE id=?", (sid,))
            self.tick()
            self.s.sql(f"UPDATE sessions SET {field}=1 WHERE id=?", (sid,))
        self.s.sql("INSERT INTO decisions(id,attempt_id) VALUES('d',?)", (sid,))
        self.tick()
        self.s.sql("UPDATE decisions SET status='cancelled'")
        self.s.event(None, "message", "pending", sid)
        self.tick()
        self.assertEqual(self.killed, [])
        self.s.sql("UPDATE deliveries SET state='acked' WHERE target=?", (sid,))
        self.tick()
        self.assertEqual(self.killed, [data["address"]])

    def test_change_during_inspection_blocks_release(self):
        limits.configure(self.s, {"auto_release": True})
        data = self.worker()
        sid = data["labels"]["ork.session"]
        tid = self.s.binding(sid)["task_id"]

        def race(cmd, *args):
            if cmd == "read":
                mutate()
            return self.core(cmd, *args)

        with patch("ork.hc.call", side_effect=race):
            for mutate in (
                lambda: data.update(turn=data["turn"] + 1),
                lambda: limits.configure(self.s, {"auto_release": False}),
                lambda: self.s.change(tid, "review", "pending"),
            ):
                limits.configure(self.s, {"auto_release": True})
                self.tick()
                self.assertEqual(self.killed, [])
        self.assertTrue(self.s.binding(sid)["active"])

    def test_refresh_lock_and_replaced_terminal_with_same_turn_are_preserved(self):
        limits.configure(self.s, {"auto_release": True})
        data = self.worker()
        sid = data["labels"]["ork.session"]
        with hc.worker_lock(self.s):
            self.tick()
        self.assertEqual(self.killed, [])

        def replace(cmd, *args):
            if cmd == "read":
                self.pool["t8"] = dict(data, address="t8", created_ms=32)
                self.s.sql("UPDATE sessions SET terminal='t8',created_ms=32 WHERE id=?", (sid,))
            return self.core(cmd, *args)

        with patch("ork.hc.call", side_effect=replace):
            self.tick()
        self.assertEqual(self.killed, [])
        self.assertEqual(self.s.binding(sid)["terminal"], "t8")

    def test_draft_added_after_first_screen_read_keeps_worker(self):
        limits.configure(self.s, {"auto_release": True})
        data = self.worker()

        def typed(cmd, *args):
            result = self.core(cmd, *args)
            if cmd == "read":
                self.screen = dict(self.screen, text="» draf baru\n\n  GPT\n  ? for shortcuts")
            return result

        with patch("ork.hc.call", side_effect=typed):
            self.tick()
        self.assertEqual(self.killed, [])
        self.assertTrue(self.s.binding(data["labels"]["ork.session"])["active"])

    def test_disable_cannot_finish_while_core_shutdown_is_in_flight(self):
        limits.configure(self.s, {"auto_release": True})
        data = self.worker()
        saving = Event()

        def disable():
            peer = Store(self.home)
            try:
                saving.set()
                return limits.configure(peer, {"auto_release": False})
            finally:
                peer.close()

        def shutdown(cmd, *args):
            if cmd == "kill":
                self.save = pool.submit(disable)
                self.assertTrue(saving.wait(5))
                with self.assertRaises(TimeoutError):
                    self.save.result(timeout=0.15)
            return self.core(cmd, *args)

        with ThreadPoolExecutor(1) as pool, patch("ork.hc.call", side_effect=shutdown):
            self.tick()
        self.assertIs(self.save.result()["auto_release"], False)
        self.worker()
        self.tick()
        self.assertEqual(self.killed, [data["address"]])

    def test_finished_frees_full_queue_once_even_with_auto_release_off(self):
        limits.configure(self.s, {"max_workers": 2})
        lead = self.s.lead()
        live, ended = self.worker(), self.worker()
        live["status"]["state"] = "done"
        sid = ended["labels"]["ork.session"]
        tid = self.s.binding(sid)["task_id"]
        before = self.s.task(tid)
        queued = self.task("wait")
        scheduler.schedule(self.s, queued["id"], 1)
        ended["state"] = "finished"
        mcp.resume_queue(self.s, live["labels"]["ork.session"])
        self.assertTrue(self.s.binding(sid)["active"])
        self.tick()
        self.tick()
        self.assertEqual(self.s.lead(), lead)
        self.assertTrue(self.s.binding(live["labels"]["ork.session"])["active"])
        self.assertEqual(self.s.task(tid), before)
        self.assertEqual(self.killed, [])
        self.assertEqual(self.s.task(queued["id"])["state"], "starting")
        self.launch.assert_called_once()
        closed = [e for e in timeline.read(self.s, "R1") if e["kind"] == "closed"]
        self.assertEqual([e["attempt_id"] for e in closed], [sid])

    def test_finished_without_queue_preserves_review_and_blocks_interrupted_task(self):
        for state in ("review", "running"):
            data = self.worker(state)
            data["state"] = "finished"
            sid = data["labels"]["ork.session"]
            tid = self.s.binding(sid)["task_id"]
            self.tick()
            self.assertEqual(limits.current(self.s)["active_workers"], 0)
            expected = "blocked" if state == "running" else "review"
            self.assertEqual(self.s.task(tid)["state"], expected)
        self.assertEqual(self.killed, [])

    def test_finished_requires_fresh_matching_identity_and_no_pending_refresh(self):
        data = self.worker()
        data["state"] = "finished"
        sid = data["labels"]["ork.session"]

        def stale(cmd, *args):
            if cmd == "get" and args[0] == data["address"]:
                return detail
            return self.core(cmd, *args)

        for detail in (
            None,
            dict(data, state="live"),
            dict(data, pid=99),
            dict(data, created_ms=1),
            dict(data, labels={"ork": "foreign", "ork.session": sid}),
        ):
            with self.subTest(detail=detail), patch("ork.hc.call", side_effect=stale):
                self.tick()
                self.assertTrue(self.s.binding(sid)["active"])
        with patch.dict(self.pool, t9=dict(data, address="t9", state="live")):
            self.tick()
            self.assertTrue(self.s.binding(sid)["active"])
        self.s.sql("INSERT INTO metadata VALUES(?, '{}')", ("worker_refresh:" + sid,))
        self.tick()
        self.assertTrue(self.s.binding(sid)["active"])
        self.assertEqual(self.killed, [])

    def test_finished_scan_rechecks_pid_and_current_attempt_before_retiring(self):
        data = self.worker("running")
        data["state"] = "finished"
        sid = data["labels"]["ork.session"]
        tid = self.s.binding(sid)["task_id"]

        def replace(cmd, *args):
            if cmd == "get" and args[0] == data["address"]:
                self.s.sql(query, (key,))
            return self.core(cmd, *args)

        for query, key in (
            ("UPDATE sessions SET pid=99 WHERE id=?", sid),
            ("UPDATE tasks SET attempt_id=NULL WHERE id=?", tid),
        ):
            with self.subTest(query=query), patch("ork.hc.call", side_effect=replace):
                self.tick()
                self.assertTrue(self.s.binding(sid)["active"])
                self.assertEqual(self.s.task(tid)["state"], "running")
                self.s.sql("UPDATE sessions SET pid=? WHERE id=?", (data["pid"], sid))

    def test_lost_kill_response_recovers_on_next_confirmed_finished_tick(self):
        limits.configure(self.s, {"auto_release": True, "max_workers": 1})
        data = self.worker()
        queued = self.task("wait")
        scheduler.schedule(self.s, queued["id"], 1)

        def lost(cmd, *args):
            result = self.core(cmd, *args)
            if cmd == "kill":
                raise TimeoutError("lost")
            return result

        with patch("ork.hc.call", side_effect=lost):
            self.tick()
            self.assertEqual(limits.current(self.s)["available_workers"], 0)
            self.assertEqual(self.s.task(queued["id"])["state"], "queued")
            self.tick()
        self.assertEqual(self.killed, [data["address"]])
        self.launch.assert_called_once()
        self.assertEqual(self.s.task(queued["id"])["state"], "starting")

    def test_unknown_worker_does_not_block_others_or_free_its_slot(self):
        limits.configure(self.s, {"auto_release": True})
        first, second = self.worker(), self.worker()
        del self.pool[first["address"]]
        self.tick()
        self.assertEqual(self.killed, [second["address"]])
        self.assertEqual(limits.current(self.s)["active_workers"], 1)

    def test_unconfirmed_terminal_after_shutdown_keeps_reservation(self):
        limits.configure(self.s, {"auto_release": True})
        data = self.worker()

        def uncertain(cmd, *args):
            result = self.core(cmd, *args)
            if cmd == "get" and result["state"] == "finished":
                return dict(result, pid=999)
            return result

        with patch("ork.hc.call", side_effect=uncertain):
            self.tick()
        self.assertEqual(self.killed, [data["address"]])
        self.assertEqual(limits.current(self.s)["active_workers"], 1)
