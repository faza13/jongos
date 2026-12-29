import subprocess
from unittest.mock import patch

from ork import dashboard, hc, jobs, mcp
from tests.test_store import Base


class Steering(Base):
    def setUp(self):
        super().setUp()
        with patch("ork.hc.launch", side_effect=lambda _s, a: a):
            lead = hc.start(self.s, self.home, "")
        self.actions = mcp.tools(self.s, lead["id"])
        task = self.task(mode="write", paths=["states.json"])
        worker = self.s.reserve(task["id"], 1)
        self.sid = worker["id"]
        self.s.sql(
            "UPDATE sessions SET registered=1,terminal='t99',pid=123,created_ms=456 WHERE id=?",
            (self.sid,),
        )
        self.agent = jobs.Agent(self.s, self.sid)
        self.agent.ack(1)
        self.message = {
            "task_id": task["id"],
            "attempt_id": self.sid,
            "message_id": "m1",
            "message": "Apply $impeccable and Product Design to the existing task.",
        }
        self.terminal = {
            "address": "t99",
            "pid": 123,
            "created_ms": 456,
            "cwd": worker["root"],
            "labels": {"ork": self.s.instance, "ork.session": self.sid},
            "foreground": {"name": "codex", "pid": 123, "cwd": worker["root"]},
            "state": "live",
            "status": {"app": "codex", "state": "working"},
            "records": None,
            "turn": 0,
        }
        self.sends = []
        self.response = {"started": True}
        self.enterContext(patch("ork.hc.call", side_effect=self.core))

    def core(self, cmd, *args):
        if cmd == "get":
            self.assertEqual(args, ("t99",))
            return self.terminal
        self.assertEqual(cmd, "send")
        self.assertEqual(args[:-1], ("--json", "--if", "working", "t99"))
        self.sends.append(args[-1])
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def steer(self, **overrides):
        return self.actions["steer"][1](**(self.message | overrides))

    def test_worker_receives_brief_and_confirms_without_interrupt_or_scope_change(self):
        self.assertNotIn("steer", mcp.tools(self.s, self.sid))
        before = self.agent.assignment()
        result = self.steer()
        self.assertEqual(result["state"], "sent")
        self.assertEqual(result["revision"], 2)
        self.assertEqual(len(self.sends), 1)
        self.assertNotIn("$impeccable", self.sends[0])
        self.assertIn("assignment", self.sends[0])
        row = dashboard.status(self.s)["workers"][0]
        self.assertEqual(row["steering"]["state"], "sent")
        self.assertEqual((row["acknowledged_revision"], row["brief_revision"]), (1, 2))
        after = self.agent.assignment()
        self.assertIn(before["brief"], after["brief"])
        self.assertIn(self.message["message"], after["brief"])
        self.assertEqual(after["revision"], 2)
        for field in ("attempt_id", "task_id", "paths", "mode", "base_sha", "state"):
            self.assertEqual(after[field], before[field])
        self.assertEqual(self.s.binding(self.sid)["ack"], 1)
        with self.assertRaises(ValueError):
            self.agent.ack(1)
        self.assertEqual(self.agent.ack(2), {"ack": 2})
        self.assertEqual(self.steer()["state"], "acked")
        row = dashboard.status(self.s)["workers"][0]
        self.assertEqual(row["steering"]["state"], "acked")
        self.assertEqual((row["acknowledged_revision"], row["brief_revision"]), (2, 2))
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.agent.assignment()["state"], "running")

    def test_repeat_message_id_deduplicates_and_conflicting_text_is_rejected(self):
        self.steer()
        self.assertEqual(self.steer()["revision"], 2)
        with self.assertRaises(ValueError):
            self.steer(message="A different message")
        with self.assertRaises(ValueError):
            self.steer(message_id="m2", message="Wait for the previous ACK first")
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.agent.assignment()["brief"].count(self.message["message"]), 1)
        self.assertEqual(self.s.binding(self.sid)["brief_rev"], 2)

    def test_stale_attempt_or_unrelated_task_rejected(self):
        other = self.task("another")
        for args in ({"attempt_id": "stale"}, {"task_id": other["id"]}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.steer(**args)
        self.assertFalse(self.sends)
        self.assertEqual(self.agent.assignment()["revision"], 1)

    def test_blocked_terminal_never_receives_input(self):
        self.terminal["status"]["state"] = "blocked"
        self.terminal["records"] = {"dialog": {"state": "blocked"}}
        with self.assertRaises(ValueError):
            self.steer()
        self.assertEqual(self.agent.assignment()["revision"], 1)
        self.assertFalse(self.sends)

    def test_replaced_shell_never_receives_input(self):
        self.terminal["foreground"].update(name="zsh", pid=789)
        with self.assertRaises(ValueError):
            self.steer()
        self.assertEqual(self.agent.assignment()["revision"], 1)
        self.assertFalse(self.sends)

    def test_timeout_after_submission_does_not_repeat_input(self):
        self.response = subprocess.TimeoutExpired("hc", 80)
        result = self.steer()
        self.assertEqual(result["state"], "uncertain")
        self.assertEqual(self.steer()["state"], "uncertain")
        self.assertFalse(hc.deliver(self.s, self.sid))
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.agent.ack(2), {"ack": 2})
        self.assertEqual(self.steer()["state"], "acked")

    def test_ack_during_send_is_not_overwritten_by_transport_response(self):
        def acknowledge(cmd, *args):
            response = self.core(cmd, *args)
            if cmd == "send":
                self.agent.ack(2)
            return response

        with patch("ork.hc.call", side_effect=acknowledge):
            self.assertEqual(self.steer()["state"], "acked")
        self.assertEqual(len(self.sends), 1)
        self.assertFalse(hc.deliver(self.s, self.sid))

    def test_unacknowledged_steering_prevents_premature_completion(self):
        self.steer()
        current = self.agent.assignment()
        report = {
            "report_id": "first",
            "outcome": "PASS",
            "summary": "Reviewed the list",
            "base_sha": current["base_sha"],
            "evidence": [],
            "checks": [{"name": "List", "result": "PASS"}],
            "gaps": [],
            "changed_files": [],
        }
        with self.assertRaises(ValueError):
            self.agent.submit_report(**report)
        self.agent.ack(2)
        self.assertEqual(self.agent.submit_report(**report), {"recorded": "first"})
        with self.assertRaises(ValueError):
            self.steer(message_id="m2")
        self.assertEqual(len(self.sends), 1)

    def test_confirm_once_to_lead_and_keep_progress_in_place(self):
        self.agent.progress("Audit", "Checking widths")
        original = self.s.task(self.message["task_id"])
        self.steer()
        with self.assertRaisesRegex(ValueError, "ack"):
            self.agent.request_decision("Should we?", ["Yes", "No"], "Yes")
        for _ in range(2):
            self.agent.ack(2)
        self.assertEqual(original, self.s.task(original["id"]))
        rows = self.s.rows(
            "select e.*,d.target from events e join deliveries d on e.id=d.event_id where e.kind='steer_ack'"
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["target"], self.s.lead()["id"])
        self.assertNotIn(self.message["message"], rows[0]["summary"])
        self.assertEqual(self.steer()["state"], "acked")

    def test_pre_upgrade_worker_ack_reconciled_once(self):
        from ork.steering import reconcile_receipts

        self.steer()
        self.assertEqual(reconcile_receipts(self.s), 0)
        self.s.sql("UPDATE sessions SET ack=2 WHERE id=?", (self.sid,))
        self.assertEqual(reconcile_receipts(self.s), 0)
        self.s.sql("UPDATE deliveries SET state='acked' WHERE target=?", (self.sid,))
        self.assertEqual(reconcile_receipts(self.s), 1)
        self.assertEqual(reconcile_receipts(self.s), 0)
        self.assertEqual(len(self.s.rows("select * from steering_receipts")), 1)

    def test_steering_refuses_secret_empty_oversized_and_inactive_requests(self):
        for message in ["  ", "token=ABC1234567", "x" * 2001]:
            with self.assertRaises(ValueError):
                self.steer(message=message)
        self.s.change(self.message["task_id"], "review", "Reported")
        with self.assertRaises(ValueError):
            self.steer()
        self.assertEqual(self.s.binding(self.sid)["brief_rev"], 1)
        self.assertFalse(self.sends)

    def test_explicit_status_mismatch_defers_to_idle_and_never_interrupts(self):
        self.response = {"started": False}
        self.assertEqual(self.steer()["state"], "pending")
        self.terminal.update(turn=1, status={"app": "codex", "state": "idle"})

        def core(cmd, *args):
            if cmd == "get":
                return self.terminal
            self.assertEqual(cmd, "send")
            self.assertEqual(args[:-1], ("--json", "--if", "idle", "t99"))
            self.assertNotIn(self.message["message"], args[-1])
            return {"started": True}

        with patch("ork.hc.call", side_effect=core):
            self.assertTrue(hc.deliver(self.s, self.sid))
            self.assertFalse(hc.deliver(self.s, self.sid))
        self.assertEqual(self.steer()["state"], "sent")
        self.assertEqual(self.agent.assignment()["revision"], 2)
