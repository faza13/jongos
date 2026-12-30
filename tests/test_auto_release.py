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
        if cmd == "get":
            return self.pool.get(args[0])
        if cmd == "read":
            return self.screen
        self.assertEqual(cmd, "kill")
        self.killed.append(args[0])
        self.pool[args[0]]["state"] = "finished"
        return {}

    def tick(self):
        mcp.resume_queue(self.s, self.lead)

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

    def test_lost_kill_response_keeps_slot_until_recovery(self):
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
            self.tick()
        self.assertEqual(self.killed, [data["address"]])
        self.assertEqual(limits.current(self.s)["available_workers"], 0)
        self.assertEqual(self.s.task(queued["id"])["state"], "queued")
        with patch("ork.hc.terminals", return_value=list(self.pool.values())):
            hc.recover(self.s, apply=True)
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
