import argparse
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

from ork import cli, dashboard, hc, jobs, mcp, reviews, testplan, verify
from tests.test_store import Base


class Steering(Base):
    def setUp(self):
        super().setUp()
        with patch("ork.hc.launch", side_effect=lambda _s, a: a):
            lead = hc.start(self.s, self.home, "")
        self.actions = mcp.tools(self.s, lead["id"])
        self.setup_worker(self.task(mode="write", paths=["states.json"]))

    def setup_worker(self, task):
        self.tid = task["id"]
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
        self.assertEqual(args[:-1], ("--json", "--if", self.terminal["status"]["state"], "t99"))
        self.sends.append(args[-1])
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def steer(self, **overrides):
        return self.actions["steer"][1](**(self.message | overrides))

    def conflict(self, request="R1"):
        self.submit()
        t = self.s.create(request, "api", "peer", "Cek tab", job="QA")
        worker = self.s.reserve(t["id"], 1)
        agent = jobs.Agent(self.s, worker["id"])
        agent.ack(1)
        agent.submit_report(
            "peer",
            "ISSUES",
            "Tab tersisa",
            worker["base_sha"],
            [],
            [{"name": "tab", "result": "PASS"}],
            [],
            [],
        )
        return {
            "task_id": self.tid,
            "attempt_id": self.sid,
            "report_id": "first",
            "peer_task_id": t["id"],
            "peer_report_id": "peer",
            "evidence": "Tab tersisa",
            "correction": "Cocokkan kontrak dan uji tab",
        }

    def test_conflict_corrects_same_author_once_and_preserves_both_reports(self):
        self.assertNotIn("resolve_conflict", mcp.tools(self.s, self.sid))
        resolve = self.actions["resolve_conflict"][1]
        args = self.conflict()
        old = self.agent.assignment()
        self.assertEqual(resolve(**args)["revision"], 2)
        new = self.agent.assignment()
        self.assertIn("koreksi teknis Claudia", new["brief"])
        for field in ("attempt_id", "base_sha", "mode", "paths"):
            self.assertEqual(new[field], old[field])
        self.assertEqual(new["state"], "running")
        self.agent.ack(2)
        self.assertEqual(resolve(**args)["state"], "acked")
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.actions["report"][1](self.tid, "first")["outcome"], "PASS")
        self.assertEqual(self.actions["report"][1](args["peer_task_id"])["outcome"], "ISSUES")
        self.submit("second")
        for change in ({"report_id": "second"}, {"correction": "Lain"}):
            with self.assertRaises(ValueError):
                resolve(**(args | change))
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        entries = self.actions["timeline"][1](request_id="R1")
        self.assertEqual(
            [e["detail"]["peer_report_id"] for e in entries if e["kind"] == "conflict_revision"],
            ["peer"],
        )

    def test_conflict_rejects_stale_pinned_or_unrelated_evidence(self):
        args = self.conflict()
        resolve = self.actions["resolve_conflict"][1]
        for change in (
            {"report_id": "other"},
            {"peer_report_id": "old"},
            {"evidence": " "},
            {"peer_task_id": self.tid, "peer_report_id": "first"},
        ):
            with self.assertRaises(ValueError):
                resolve(**(args | change))
        self.s.sql(
            "INSERT INTO dependency_reviews VALUES(?,?,?,?)", (self.tid, "first", "hash", "ok")
        )
        with self.assertRaisesRegex(ValueError, "dependensi"):
            resolve(**args)
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.assertFalse(self.sends)
        self.assertFalse(self.s.rows("SELECT * FROM events WHERE kind='conflict_revision'"))

    def test_conflict_rejects_changed_peer_checkout(self):
        args = self.conflict()
        (self.api / "states.json").write_text("changed")
        with self.assertRaises(ValueError):
            self.actions["resolve_conflict"][1](**args)
        self.assertFalse(self.sends)

    def test_conflict_with_writer_requires_intact_peer_snapshot(self):
        self.submit()
        peer = self.task("writer", project="ui", mode="write", paths=["states.json"])
        a = self.s.reserve(peer["id"], 1)
        agent = jobs.Agent(self.s, a["id"])
        agent.ack(1)
        path = Path(a["root"]) / "states.json"
        path.write_text('["a"]')
        agent.submit_report(
            "writer",
            "PASS",
            "Contradiction",
            a["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            ["states.json"],
        )
        resolve = self.actions["resolve_conflict"][1]
        args = {
            "task_id": self.tid,
            "attempt_id": self.sid,
            "report_id": "first",
            "peer_task_id": peer["id"],
            "peer_report_id": "writer",
            "evidence": "Status berbeda",
            "correction": "Uji kontrak",
        }
        path.write_text('["b"]')
        with self.assertRaisesRegex(ValueError, "berubah"):
            resolve(**args)
        path.write_text('["a"]')
        self.assertEqual(resolve(**args)["revision"], 2)
        self.assertEqual(self.s.task(peer["id"])["state"], "review")

    def test_conflict_cannot_use_another_request(self):
        with self.assertRaisesRegex(ValueError, "permintaan yang sama"):
            self.actions["resolve_conflict"][1](**self.conflict("R2"))
        self.assertFalse(self.sends)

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

    def submit(self, rid="first", files=None):
        return self.agent.submit_report(
            rid,
            "PASS",
            "Periksa status",
            self.s.binding(self.sid)["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            files or [],
        )

    def blocked_qa(self, files):
        self.setup_worker(
            self.task("qa", project="ui", job="QA", mode="write", paths=["states.json"])
        )
        self.terminal.update(turn=2, status={"app": "codex", "state": "idle"})
        path = Path(self.terminal["cwd"]) / "states.json"
        path.write_text("[]")
        self.agent.submit_report(
            "blocked-1",
            "BLOCKED",
            "Build belum sesuai",
            self.s.binding(self.sid)["base_sha"],
            [],
            [{"name": "QA", "result": "FAIL"}],
            ["Periksa server"],
            files,
        )
        return argparse.Namespace(
            cmd="resume-qa",
            task_id=self.tid,
            report_id="blocked-1",
            message_id="uji-ulang",
            message="Ulangi QA pada build terbaru.",
        )

    def block(self, rid="stuck"):
        self.terminal.update(turn=2, status={"app": "codex", "state": "idle"})
        self.agent.submit_report(
            rid,
            "BLOCKED",
            "Riwayat kosong",
            self.s.binding(self.sid)["base_sha"],
            [],
            [],
            ["Butuh data uji"],
            [],
        )
        return {
            "task_id": self.tid,
            "attempt_id": self.sid,
            "report_id": rid,
            "diagnosis": "Siapkan data lokal dan periksa dua kondisi.",
        }

    def ask_blocked(self, rid="stuck", **changes):
        from tests.test_inbox import DECISION

        return self.actions["request_decision"][1](
            **{
                **DECISION,
                "blocked_report_id": rid,
                "resume_options": ["1"],
                **changes,
            }
        )["id"]

    def test_coordinator_recovers_blocked_once_with_scope_and_history(self):
        self.assertNotIn("resume_blocked", mcp.tools(self.s, self.sid))
        resume = self.actions["resume_blocked"][1]
        args = self.block()
        before = self.agent.assignment()
        with hc.worker_lock(self.s), self.assertRaises(ValueError):
            resume(**args)
        for change in ({"report_id": "stale"}, {"task_id": "other"}, {"diagnosis": " "}):
            with self.assertRaises(ValueError):
                resume(**(args | change))
        with patch.dict(self.terminal, records={"dialog": {}}), self.assertRaises(ValueError):
            resume(**args)
        self.assertFalse(self.sends)
        self.assertEqual(resume(**args)["state"], "sent")
        self.assertEqual(resume(**args)["revision"], 2)
        self.assertEqual(len(self.sends), 1)
        self.assertNotIn(args["diagnosis"], self.sends[0])
        after = self.agent.assignment()
        self.assertIn(args["diagnosis"], after["brief"])
        self.assertEqual(after["state"], "running")
        for key in ("paths", "mode", "base_sha", "attempt_id", "task_id"):
            self.assertEqual(before[key], after[key])
        with self.assertRaises(ValueError):
            self.submit("done")
        self.agent.ack(2)
        self.assertEqual(resume(**args)["state"], "acked")
        self.assertEqual(self.actions["report"][1](self.tid, "stuck")["outcome"], "BLOCKED")
        again = self.block("again")
        with self.assertRaises(ValueError):
            resume(**again)
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")

    def test_blocked_decision_forwards_only_selected_plan_once(self):
        from ork import inbox
        from tests.test_inbox import DECISION

        args = self.block()
        did = self.ask_blocked()
        self.assertEqual(self.ask_blocked(), did)
        with self.assertRaises(ValueError):
            self.ask_blocked(question="Pertanyaan lain?")
        with self.assertRaises(ValueError):
            self.actions["resume_blocked"][1](**args)
        inbox.ask(self.s, did, 1, "Bagaimana hasilnya?")
        self.actions["reply_decision"][1](
            decision_id=did, revision=2, message="Dua kondisi teruji."
        )
        self.assertFalse(self.sends)
        inbox.answer(self.s, did, 3, "1")
        self.assertEqual(len(self.sends), 1)
        thread = self.actions["decision_thread"][1](decision_id=did)
        self.assertEqual(thread["blocked_report_id"], "stuck")
        self.assertEqual(thread["recovery_state"], "queued")
        brief = self.agent.assignment()["brief"]
        self.assertIn(DECISION["options"][0]["explanation"], brief)
        self.assertNotIn(DECISION["options"][1]["label"], brief)
        self.assertNotIn(DECISION["options"][0]["label"], self.sends[0])
        self.agent.ack(2)
        for _ in range(2):
            self.actions["ack_decision"][1](decision_id=did, revision=4)
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.agent.assignment()["state"], "running")

    def test_blocked_denial_prevents_implicit_resume_and_operator_race(self):
        from ork import inbox

        args = self.blocked_qa(["states.json"])
        did = self.ask_blocked(args.report_id)
        with self.assertRaises(ValueError):
            cli.handle(self.s, args)
        inbox.answer(self.s, did, 1, "2")
        self.actions["ack_decision"][1](decision_id=did, revision=2)
        with self.assertRaises(ValueError):
            self.actions["resume_blocked"][1](
                task_id=self.tid,
                attempt_id=self.sid,
                report_id=args.report_id,
                diagnosis="Lanjutkan pengujian.",
            )
        self.assertFalse(self.sends)
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")

    def test_custom_answer_waits_for_claudia_and_checks_current_revision(self):
        from ork import inbox

        self.setup_worker(self.task("read-only"))
        self.block()
        did = self.ask_blocked()
        inbox.answer(self.s, did, 1, text="Periksa A13 di salinan baca.")
        ack = self.actions["ack_decision"][1]
        for params in ({"revision": 1, "custom_action": "resume"}, {"revision": 2}):
            with self.assertRaises(ValueError):
                ack(decision_id=did, **params)
        self.assertFalse(self.sends)
        ack(decision_id=did, revision=2, custom_action="resume")
        self.assertIn("Periksa A13 di salinan baca.", self.agent.assignment()["brief"])
        self.assertEqual(self.agent.assignment()["mode"], "read")
        self.assertEqual(len(self.sends), 1)

    def test_blocked_resume_retries_after_busy_terminal_without_second_answer(self):
        from ork import inbox

        self.block()
        did = self.ask_blocked()
        with patch.dict(self.terminal, records={"dialog": {}}):
            inbox.answer(self.s, did, 1, "1")
            self.assertFalse(self.sends)
            self.assertEqual(
                self.actions["decision_thread"][1](decision_id=did)["phase"], "decided"
            )
        self.actions["ack_decision"][1](decision_id=did, revision=2)
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.agent.assignment()["revision"], 2)

    def test_recovery_waits_for_idle_if_worker_starts_another_turn_during_delivery(self):
        args = self.block()
        self.response = {"started": False}
        resume = self.actions["resume_blocked"][1]
        self.assertEqual(resume(**args)["state"], "pending")
        self.response = {"started": True}
        with patch.dict(self.terminal["status"], state="working"):
            self.assertFalse(hc.deliver(self.s, self.sid))
        self.assertTrue(hc.deliver(self.s, self.sid))
        self.assertEqual(resume(**args)["state"], "sent")
        self.assertFalse(hc.deliver(self.s, self.sid))

    def test_blocked_checkout_changed_after_report_rejects_same_paths(self):
        args = self.blocked_qa(["states.json"])
        (Path(self.terminal["cwd"]) / "states.json").write_text("[1]")
        with self.assertRaisesRegex(ValueError, "Isi salinan"):
            self.actions["resume_blocked"][1](
                task_id=self.tid,
                attempt_id=self.sid,
                report_id=args.report_id,
                diagnosis="Uji data awal dan akhir.",
            )
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")
        self.assertFalse(self.sends)

    def test_blocked_choices_are_scoped_and_custom_pause_is_final(self):
        from ork import inbox

        self.block()
        for bad in ([], ["0"], ["1", "1"], [1], ["3"]):
            with self.assertRaises(ValueError):
                self.ask_blocked(resume_options=bad)
        with self.assertRaises(ValueError):
            self.ask_blocked(qa_recheck_task_id=self.tid)
        did = self.ask_blocked()
        self.assertIsNone(hc.release_candidate(self.s, self.sid))
        inbox.answer(self.s, did, 1, text="Tunda semua pengujian.")
        ack = self.actions["ack_decision"][1]
        ack(decision_id=did, revision=2, custom_action="hold")
        ack(decision_id=did, revision=2, custom_action="resume")
        self.assertEqual(
            self.actions["decision_thread"][1](decision_id=did)["recovery_state"], "held"
        )
        self.assertFalse(self.sends)

    def test_qa_inbox_continues_after_coordinator_restart_without_monitor(self):
        from ork import inbox

        args = self.blocked_qa(["states.json"])
        did = self.ask_blocked(args.report_id, resume_options=["2"])
        self.s.sql("UPDATE sessions SET active=0 WHERE task_id IS NULL")
        self.assertEqual(inbox.answer(self.s, did, 1, "2")["recovery"]["state"], "sent")
        with patch("ork.hc.launch", side_effect=lambda _s, a: a):
            new_lead = hc.start(self.s, self.home, "")
        actions = mcp.tools(self.s, new_lead["id"])
        self.agent.ack(2)
        receipt = actions["ack_decision"][1](decision_id=did, revision=2)
        self.assertEqual(receipt["recovery"]["state"], "acked")
        self.assertEqual(actions["decision_thread"][1](decision_id=did)["recovery_state"], "acked")
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(self.s.task(self.tid)["state"], "running")

    def test_monitor_resume_qa_is_bound_to_report_turn_terminal_and_release_lock(self):
        args = self.blocked_qa(["states.json"])
        row = next(
            w for w in dashboard.status(self.s, True)["workers"] if w["session_id"] == self.sid
        )
        args.expected_turn = row["release_turn"]
        args.expected_target = row["release_target"]
        with hc.worker_lock(self.s), self.assertRaises(ValueError):
            cli.handle(self.s, args)
        with patch.dict(self.terminal, turn=3), self.assertRaises(ValueError):
            cli.handle(self.s, args)
        with patch.object(args, "expected_target", "old"), self.assertRaises(ValueError):
            cli.handle(self.s, args)
        self.assertFalse(self.sends)
        self.assertEqual(cli.handle(self.s, args)["state"], "sent")
        with self.assertRaises(ValueError):
            hc.release(self.s, self.sid, expected_turn=2, expected_target=args.expected_target)
        self.assertEqual(self.s.task(self.tid)["state"], "running")

    def test_resume_qa_operator_preserves_attempt_history_and_requires_new_ack(self):
        args = self.blocked_qa(["states.json"])
        report = self.actions["report"][1]
        old = report(self.tid)
        before = self.agent.assignment()
        with self.assertRaises(ValueError):
            self.steer(report_id=args.report_id)
        with (
            patch.dict(os.environ, HC_TERMINAL_ID="t99"),
            self.assertRaisesRegex(ValueError, "terminal kontrol"),
        ):
            cli.handle(self.s, args)
        self.assertFalse(self.sends)
        result = cli.handle(self.s, args)
        self.assertEqual(result["state"], "sent")
        self.assertEqual(result["attempt_id"], self.sid)
        self.assertEqual(cli.handle(self.s, args), result)
        self.assertEqual(len(self.sends), 1)
        after = self.agent.assignment()
        for key in ("task_id", "attempt_id", "request_id", "base_sha", "paths", "mode"):
            self.assertEqual(before[key], after[key])
        self.assertEqual(after["state"], "running")
        self.assertIn(args.message, after["brief"])
        self.assertEqual(report(self.tid, args.report_id), old)
        with self.assertRaises(ValueError):
            self.submit("second", ["states.json"])
        self.agent.ack(2)
        self.assertEqual(cli.handle(self.s, args)["state"], "acked")
        args.message = "Instruksi berbeda."
        with self.assertRaises(ValueError):
            cli.handle(self.s, args)
        self.submit("second", ["states.json"])
        self.assertEqual(report(self.tid)["report_id"], "second")
        self.assertEqual(report(self.tid, args.report_id), old)
        self.assertEqual(len(self.sends), 1)

    def test_resume_qa_rejects_wrong_report_diff_and_unverified_terminal(self):
        args = self.blocked_qa([])
        args.report_id = "lama"
        with self.assertRaisesRegex(ValueError, "report_id"):
            cli.handle(self.s, args)
        args.report_id = "blocked-1"
        with self.assertRaisesRegex(ValueError, "Daftar file"):
            cli.handle(self.s, args)
        self.terminal["pid"] = 124
        with self.assertRaisesRegex(ValueError, "terverifikasi"):
            cli.handle(self.s, args)
        self.assertEqual(self.s.task(self.tid)["state"], "blocked")
        self.assertEqual(self.s.binding(self.sid)["brief_rev"], 1)
        self.assertEqual(self.actions["report"][1](self.tid)["report_id"], args.report_id)
        self.assertFalse(self.sends)

    def test_resume_qa_requires_qa_job_and_real_blocked_report(self):
        self.submit()
        args = argparse.Namespace(
            cmd="resume-qa",
            task_id=self.tid,
            report_id="first",
            message_id="qa",
            message="Periksa ulang.",
        )
        with self.assertRaisesRegex(ValueError, "QA"):
            cli.handle(self.s, args)
        self.s.sql("UPDATE tasks SET job='QA',state='blocked' WHERE id=?", (self.tid,))
        with self.assertRaisesRegex(ValueError, "BLOCKED"):
            cli.handle(self.s, args)
        self.assertFalse(self.sends)

    def test_revise_keeps_session_scope_progress_and_archived_report(self):
        self.assertNotIn("report_id", self.actions["steer"][0]["inputSchema"]["required"])
        self.agent.progress("uji", "Pemeriksaan awal")
        path = Path(self.terminal["cwd"]) / "states.json"
        path.write_text("[]")
        self.submit(files=["states.json"])
        before = self.s.task(self.tid)
        original = self.agent.assignment()
        report = self.actions["report"][1]
        first = report(self.tid)
        self.assertEqual(first["report_id"], "first")
        with self.assertRaisesRegex(ValueError, "steer"):
            self.actions["send_message"][1](
                task_id=self.tid, message_id="revise", message="Rapikan kode."
            )
        with self.assertRaisesRegex(ValueError, "report_id"):
            self.steer()
        with self.assertRaisesRegex(ValueError, "report_id"):
            self.steer(report_id="stale")
        self.assertEqual(before, self.s.task(self.tid))
        self.assertFalse(self.sends)
        (self.api / "unrelated.txt").write_text("Catatan pengguna")
        self.terminal.update(turn=2, status={"app": "codex", "state": "idle"})
        receipt = self.steer(report_id="first")
        self.assertEqual(receipt["report_id"], "first")
        self.assertEqual(receipt["state"], "sent")
        self.assertEqual(receipt, self.steer(report_id="first"))
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(path.read_text(), "[]")
        self.assertEqual(self.s.binding(self.sid)["root"], str(path.parent))
        self.assertEqual(self.s.task(self.tid)["revision"], before["revision"] + 1)
        after = self.agent.assignment()
        for key in ("request_id", "attempt_id", "task_id", "paths", "mode", "base_sha"):
            self.assertEqual(after[key], original[key])
        self.assertEqual(after["state"], "running")
        self.assertIn("report_id baru", after["brief"])
        with self.assertRaises(ValueError):
            self.submit("second")
        with self.assertRaises(ValueError):
            self.steer()
        with self.assertRaises(ValueError):
            self.steer(report_id="other")
        with self.assertRaisesRegex(ValueError, "Belum ada"):
            report(self.tid)
        self.assertEqual(report(self.tid, "first"), first)
        with self.assertRaises(ValueError):
            report(self.task("other")["id"], "first")
        self.assertIsNone(dashboard.status(self.s)["tasks"][0]["report_id"])
        self.agent.ack(2)
        self.assertEqual(self.steer(report_id="first")["state"], "acked")
        with self.assertRaises(ValueError):
            self.submit("first")
        path.write_text('["ok"]')
        self.submit("second", files=["states.json"])
        self.assertEqual(report(self.tid)["report_id"], "second")
        self.assertEqual(report(self.tid, "first"), first)
        with self.assertRaises(ValueError):
            self.steer(report_id="first", message_id="m2")
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "first", "Laporan usang")
        self.assertEqual(jobs.review(self.s, self.tid, "second", "Lulus")["state"], "done")
        self.assertEqual(self.steer(report_id="first")["state"], "acked")
        self.assertEqual(len(self.sends), 1)
        self.assertEqual((self.api / "unrelated.txt").read_text(), "Catatan pengguna")
        self.assertTrue(self.s.one("SELECT id FROM events WHERE summary LIKE '%Pemeriksaan awal%'"))

    def test_revise_read_keeps_source_snapshot_and_uses_latest_report(self):
        self.setup_worker(self.task("read"))
        self.submit()
        self.steer(report_id="first")
        self.agent.ack(2)
        self.submit("second")
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.tid, "first", "Laporan usang")
        self.assertEqual(jobs.review(self.s, self.tid, "second", "Lulus")["state"], "done")

    def test_revise_rejects_changed_checkout_refresh_and_conflicts(self):
        self.submit()
        path = Path(self.terminal["cwd"]) / "states.json"
        original = path.read_bytes()
        path.write_text("[]")
        with self.assertRaisesRegex(ValueError, "berubah"):
            self.steer(report_id="first")
        path.write_bytes(original)
        key = "worker_refresh:" + self.sid
        self.s.sql("INSERT INTO metadata VALUES(?,?)", (key, "{}"))
        with self.assertRaisesRegex(ValueError, "pembaruan"):
            self.steer(report_id="first")
        self.s.sql("DELETE FROM metadata WHERE key=?", (key,))
        other = self.s.create("R2", "api", "other", "Cek", mode="write", paths=["states.json"])
        self.s.reserve(other["id"], 1)
        with self.assertRaisesRegex(ValueError, "Konflik"):
            self.steer(report_id="first")
        self.assertEqual(self.actions["report"][1](self.tid)["report_id"], "first")
        self.assertFalse(self.sends)

    def test_revise_rejects_pinned_dependency(self):
        self.submit()
        self.task("child", depends_on=[self.tid])
        jobs.review_dependency(self.s, self.tid, "first", "Lulus")
        with self.assertRaisesRegex(ValueError, "dependensi"):
            self.steer(report_id="first")
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.assertFalse(self.sends)

    def test_revise_rejects_independent_review(self):
        reviews.enable(self.s, self.tid, self.s.task(self.tid)["revision"])
        with patch("ork.scheduler.drain"):
            self.submit()
        with self.assertRaisesRegex(ValueError, "review kode"):
            self.steer(report_id="first")
        self.assertFalse(self.sends)

    def test_revise_rejects_separate_qa_or_integration(self):
        self.submit()
        partner = self.task("qa", job="QA")
        self.s.sql("INSERT INTO verification_qa VALUES(?,?,NULL)", (partner["id"], self.tid))
        with self.assertRaisesRegex(ValueError, "QA"):
            self.steer(report_id="first")
        self.s.sql("DELETE FROM verification_qa")
        self.s.sql(
            """INSERT INTO integration_runs VALUES('run','R1','{"tasks":[{"report_id":"first"}]}')"""
        )
        with self.assertRaisesRegex(ValueError, "gabungan"):
            self.steer(report_id="first")
        self.assertFalse(self.sends)

    def test_revise_invalidates_old_verification_even_without_file_changes(self):
        testplan.approve(
            self.s,
            "ui",
            [
                {
                    "id": "visual",
                    "kind": "manual",
                    "expected": "Terbaca",
                    "reason": "UI",
                    "required": True,
                }
            ],
        )
        self.setup_worker(self.task("ui", project="ui", mode="write", paths=["states.json"]))
        verify.manual(self.s, self.tid, "visual", "PASS", "Tampilan terbaca")
        self.submit()
        self.steer(report_id="first")
        self.agent.ack(2)
        with self.assertRaisesRegex(ValueError, "STALE"):
            self.submit("new")
        verify.manual(self.s, self.tid, "visual", "PASS", "Tetap terbaca")
        self.submit("new")

    def test_revise_rolls_back_on_active_check_or_oversized_brief(self):
        self.submit()
        self.s.sql(
            """INSERT INTO verification_runs VALUES ('run',?,'visual','{"state":"RUNNING"}')""",
            (self.tid,),
        )
        with self.assertRaisesRegex(ValueError, "verifikasi"):
            self.steer(report_id="first")
        self.s.sql("DELETE FROM verification_runs")
        self.s.sql("UPDATE sessions SET brief=? WHERE id=?", ("a" * 31995, self.sid))
        with self.assertRaisesRegex(ValueError, "panjang"):
            self.steer(report_id="first")
        self.assertEqual(self.actions["report"][1](self.tid)["report_id"], "first")
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.assertFalse(self.sends)
