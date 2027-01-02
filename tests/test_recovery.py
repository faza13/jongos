from unittest.mock import patch

from ork.hc import attach, recover, verified
from tests.test_store import Base


class Recovery(Base):
    def setUp(self):
        super().setUp()
        self.t = self.task()
        self.a = self.s.reserve(self.t["id"], 1)
        self.data = {
            "address": "t99",
            "cwd": str(self.api),
            "state": "live",
            "pid": 7,
            "created_ms": 20,
            "labels": {"ork": self.s.instance, "ork.session": self.a["id"]},
            "status": {"app": "codex", "state": "idle"},
            "foreground": {"pid": 7, "name": "codex", "cwd": str(self.api)},
        }

    def test_same_address_now_shell(self):
        a = attach(self.s, self.a, self.data)
        self.assertTrue(verified(self.s, a, self.data))
        self.data["foreground"]["name"] = "zsh"
        self.assertFalse(verified(self.s, a, self.data))

    def test_lost_spawn_reply(self):
        with patch("ork.hc.call", return_value=[self.data]):
            recover(self.s, True)
        self.assertEqual(self.s.binding(self.a["id"])["terminal"], "t99")
        with self.assertRaises(ValueError):
            self.s.reserve(self.t["id"], 1)

    def test_cancel_survives_lost_launch_reply_and_reopen(self):
        from ork import jobs, limits
        from ork.store import Store

        tid = self.t["id"]
        result = jobs.cancel(self.s, tid, self.s.task(tid)["revision"])
        self.assertTrue(result["stop_pending"])
        reopened = Store(self.home)
        self.addCleanup(reopened.close)
        self.data["turn"] = 1
        self.data["status"]["state"] = "working"

        def core(command, *args):
            return [self.data] if command == "ls" else self.data

        with patch("ork.hc.call", side_effect=core) as calls:
            self.assertEqual(recover(reopened, False)[0]["action"], "cancel_pending")
            self.assertFalse(reopened.binding(self.a["id"])["terminal"])
            self.assertEqual(recover(reopened, True)[0]["action"], "cancel_pending")
            self.assertEqual(reopened.binding(self.a["id"])["terminal"], "t99")
            calls.assert_called_with("interrupt", "t99")
            self.assertEqual(limits.current(reopened)["active_workers"], 1)
            self.data["state"] = "finished"
            self.assertEqual(recover(reopened, True)[0]["action"], "retire")
            self.assertEqual(limits.current(reopened)["active_workers"], 0)
            self.assertEqual(reopened.task(tid)["state"], "cancelled")

    def test_quarantine_never_sends_to_shell(self):
        from ork.hc import deliver

        a = attach(self.s, self.a, self.data)
        self.s.sql("UPDATE sessions SET registered=1")
        self.s.event(a["task_id"], "follow_up", "d", a["id"])
        self.data["foreground"]["name"] = "zsh"
        with patch(
            "ork.hc.call", side_effect=lambda *args: [self.data] if args[0] == "ls" else self.data
        ) as cmd:
            self.assertEqual(recover(self.s, True)[0]["action"], "quarantine")
            self.assertEqual(self.s.task(self.t["id"])["state"], "blocked")
            with self.assertRaises(ValueError):
                deliver(self.s, a["id"])
            self.assertFalse(any(c.args[0] in ("send", "kill", "read") for c in cmd.call_args_list))

    def test_missing_retry_requires_fencing(self):
        from ork.hc import forget_missing, retry_read

        a = attach(self.s, self.a, self.data)
        with patch("ork.hc.call", return_value=[]):
            self.assertEqual(recover(self.s, False)[0]["action"], "quarantine")
            self.assertEqual(self.s.task(self.t["id"])["state"], "starting")
            recover(self.s, True)
            tid = self.t["id"]
            rev = self.s.task(tid)["revision"]
            with self.assertRaises(ValueError):
                retry_read(self.s, tid, rev)
            forget_missing(self.s, a["id"])
            rev = self.s.task(tid)["revision"]
            new = retry_read(self.s, tid, rev)
            self.assertEqual(new["state"], "queued")
            with self.assertRaises(ValueError):
                self.s.binding(a["id"])
            self.assertNotEqual(self.s.reserve(tid, new["revision"])["id"], a["id"])

    def test_cannot_forget_live(self):
        from ork.hc import forget_missing

        a = attach(self.s, self.a, self.data)
        with patch("ork.hc.call", return_value=[self.data]), self.assertRaises(ValueError):
            forget_missing(self.s, a["id"])
        self.assertTrue(self.s.binding(a["id"])["active"])

    def replace_worker(self):
        from ork import handoff, hc

        tid = self.t["id"]
        hc.retire(self.s, self.a)
        pin = handoff.preview(self.s, tid, "Tinjau cek awal")["fingerprint"]
        return handoff.reserve(self.s, tid, "Tinjau cek awal", pin)

    def test_late_retirement_cannot_block_replacement_or_close_twice(self):
        from ork import hc, jobs

        new = self.replace_worker()
        revision = self.s.revision()
        hc.retire(self.s, self.a)
        self.assertEqual(self.s.revision(), revision)
        jobs.Agent(self.s, new["id"]).ack(1)
        self.assertEqual(self.s.task(self.t["id"])["state"], "running")

    def test_stale_quarantine_cannot_block_replacement(self):
        from ork import jobs

        def changed(store, old, pool, apply):
            new = self.replace_worker()
            jobs.Agent(store, new["id"]).ack(1)
            return "quarantine", old

        with (
            patch("ork.hc.terminals", return_value=[]),
            patch("ork.hc._recovery_action", side_effect=changed),
        ):
            recover(self.s, True)
        self.assertEqual(self.s.task(self.t["id"])["state"], "running")

    def test_worker_started_during_terminal_scan_is_not_evaluated_against_old_pool(self):
        def scan(*args):
            self.replace_worker()
            return []

        with patch("ork.hc.terminals", side_effect=scan):
            recover(self.s, True)
        self.assertEqual(self.s.task(self.t["id"])["state"], "starting")

    def test_finished_and_missing_workers_preserve_receipts_and_cancel_pending_work(self):
        from ork import hc
        from ork.jobs import Agent

        for missing in (False, True):
            with self.subTest(missing=missing):
                task = self.task(f"worker-{missing}")
                session = self.s.reserve(task["id"], 1)
                sid = session["id"]
                agent = Agent(self.s, sid)
                self.s.event(task["id"], "follow_up", "received", sid)
                agent.ack(1)
                decision = agent.request_decision("Proceed?", ["Yes", "No"], "Yes")
                self.s.event(task["id"], "follow_up", "pending", sid)
                if missing:
                    with patch("ork.hc.call", return_value={"terminals": []}):
                        hc.forget_missing(self.s, sid)
                    expected = "detached", "Terminal hilang. Periksa laporan dan perubahan."
                else:
                    hc.retire(self.s, session)
                    expected = "closed", "Proses berhenti. Periksa bukti sebelum melanjutkan."
                self.assertEqual(self.s.task(task["id"])["state"], "blocked")
                self.assertEqual(self.s.task(task["id"])["summary"], expected[1])
                events = self.s.rows(
                    "SELECT kind FROM events WHERE task_id=? ORDER BY id DESC LIMIT 2", task["id"]
                )
                self.assertEqual([e["kind"] for e in events], ["blocked", expected[0]])
                self.assertEqual(
                    self.s.rows("SELECT state FROM deliveries WHERE target=? ORDER BY id", sid),
                    [{"state": "acked"}, {"state": "cancelled"}],
                )
                self.assertEqual(
                    self.s.one("SELECT status FROM decisions WHERE id=?", decision["id"])["status"],
                    "cancelled",
                )

    def test_detaching_after_report_keeps_review_available(self):
        from ork import hc, jobs

        w = jobs.Agent(self.s, self.a["id"])
        w.ack(1)
        w.submit_report(
            "r", "PASS", "ok", self.a["base_sha"], [], [{"name": "read", "result": "PASS"}], [], []
        )
        before = self.s.task(self.t["id"])
        with patch("ork.hc.call", return_value=[]):
            hc.forget_missing(self.s, self.a["id"])
        self.assertEqual(self.s.task(self.t["id"]), before)
        self.assertEqual(jobs.review(self.s, self.t["id"], "r", "verified")["state"], "done")

    def test_missing_attempt_changed_during_lookup_is_not_detached(self):
        from ork import hc

        def changed(*_):
            attach(self.s, self.a, self.data)
            return []

        with patch("ork.hc.call", side_effect=changed), self.assertRaises(ValueError):
            hc.forget_missing(self.s, self.a["id"])
        self.assertEqual(self.s.binding(self.a["id"])["terminal"], "t99")
        self.assertEqual(self.s.task(self.t["id"])["state"], "starting")

    def test_preview_and_apply_for_finished_worker_with_lost_launch_reply(self):
        self.data["state"] = "finished"
        with patch("ork.hc.call", return_value={"terminals": [self.data]}):
            self.assertEqual(recover(self.s)[0]["action"], "attach")
            self.assertIsNone(self.s.binding(self.a["id"])["terminal"])
            self.assertEqual(
                recover(self.s, True), [{"id": self.a["id"], "terminal": "t99", "action": "retire"}]
            )
        self.assertEqual(self.s.task(self.t["id"])["state"], "blocked")

    def test_bare_mcp_release_cannot_close_a_blocked_worker(self):
        from ork import hc, mcp

        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        session = attach(self.s, self.a, self.data)
        self.s.change(self.t["id"], "blocked", "Check")
        with self.assertRaises(ValueError):
            mcp.tools(self.s, lead["id"])["release"][1](session["id"])
        self.data["turn"] = 1
        with patch("ork.hc.call", side_effect=[self.data, None, None]):
            hc.release(self.s, session["id"])
        self.assertEqual(self.s.task(self.t["id"])["state"], "blocked")
        self.assertEqual(self.s.rows("SELECT id FROM sessions WHERE active"), [{"id": lead["id"]}])

    def test_offer_release_only_for_verified_idle_current_turn(self):
        from ork import dashboard, hc

        attach(self.s, self.a, self.data)
        self.data["turn"] = 2
        with patch("ork.hc.call", return_value=self.data):

            def worker():
                return dashboard.status(self.s, True)["workers"][0]

            self.assertNotIn("release_turn", worker())
            self.s.change(self.t["id"], "done", "selesai")
            self.assertEqual(worker()["release_turn"], 2)
            self.data["records"] = {"pending": {"state": "working"}}
            self.assertNotIn("release_turn", worker())
            self.data["records"] = {}
            self.data["turn"] = 3
            with self.assertRaises(ValueError):
                hc.release(self.s, self.a["id"], expected_turn=2)
            self.assertTrue(self.s.binding(self.a["id"])["active"])
