"""Inbox delivery tests use a real Ork store and a simulated Core transport."""

import subprocess
from unittest.mock import patch

from ork import hc, inbox
from ork.store import now, uid
from tests.test_store import Base


class ThreadDelivery(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch("ork.hc.launch", side_effect=lambda s, a: a))
        self.lead = self.new_lead()
        self.worker = self.s.reserve(self.task()["id"], 1)["id"]
        self.tid = self.s.binding(self.worker)["task_id"]
        self.s.sql(
            "UPDATE sessions SET terminal='t2',registered=1,ack=1 WHERE id=?", (self.worker,)
        )
        self.s.sql("UPDATE tasks SET state='needs_decision' WHERE id=?", (self.tid,))
        self.active = self.enterContext(patch("ork.hc.active"))
        self.active.side_effect = lambda _, a: {
            "address": a["terminal"],
            "status": {"state": "idle"},
            "turn": 2,
            "labels": {"ork.runtime": hc.RUNTIME, "ork.access": "full"},
        }
        self.core = self.enterContext(patch("ork.hc.call", return_value={"started": True}))

    def new_lead(self):
        sid = hc.start(self.s, self.home, "")["id"]
        self.s.sql("UPDATE sessions SET terminal='t1',registered=1 WHERE id=?", (sid,))
        return sid

    def question(self, sid):
        did = uid("d")
        tid = self.s.binding(sid)["task_id"]
        self.s.sql(
            """INSERT INTO decisions(id,attempt_id,task_id,question,options,recommendation)
               VALUES(?,?,?,'Private question','[]','1')""",
            (did, sid, tid),
        )
        return did

    def ask(self, sid, did):
        eid = self.s.event(self.s.binding(sid)["task_id"], "decision_ask", did, sid)
        self.s.sql(
            """INSERT INTO decision_messages(decision_id, role, body, at, event_id)
               VALUES(?, 'user', 'Private message', ?, ?)""",
            (did, now(), eid),
        )
        return eid

    def confirm(self, sid, did, *, legacy=False):
        tid = self.s.binding(sid)["task_id"]
        self.s.sql(
            "UPDATE decisions SET status=? WHERE id=?", ("forwarded" if tid else "answered", did)
        )
        if tid:
            self.s.sql("UPDATE sessions SET brief_rev=2 WHERE id=?", (sid,))
        eid = self.s.event(tid, "follow_up" if tid else "decision_confirm", did, sid)
        if not legacy:
            self.s.sql(
                """INSERT INTO decision_outcomes(decision_id,custom_answer,event_id,brief_rev)
                   VALUES(?, 'Private answer', ?, ?)""",
                (did, eid, 2 if tid else None),
            )
        return eid

    def state(self, eid):
        return self.s.one("SELECT state FROM deliveries WHERE event_id=?", eid)["state"]

    def sent(self, sid, eid):
        self.core.reset_mock()
        self.assertTrue(hc.deliver(self.s, sid))
        self.assertFalse(hc.deliver(self.s, sid))
        self.core.assert_called_once()
        args = self.core.call_args.args
        self.assertEqual(
            args[:-1], ("send", "--json", "--if", "idle", self.s.binding(sid)["terminal"])
        )
        self.assertIn(f"ORK event {eid} ", args[-1])
        self.assertNotIn("Private", args[-1])
        self.assertEqual(self.state(eid), "sent")
        return args[-1]

    def test_follow_up_prompts_for_action_without_replaying_report(self):
        eid = self.s.event(self.tid, "integration_follow_up", "Private log", "lead")
        text = self.sent(self.lead, eid)
        for tool in ("investigate_report", "request_decision", "follow_up_id", "stop_reason"):
            self.assertIn(tool, text)
            self.assertIn(tool, hc.role_prompt("coordinator"))

    def test_blocked_notifies_claudia_with_recovery_tools_without_report_text(self):
        eid = self.s.change(self.tid, "blocked", "Private report", "lead")
        text = self.sent(self.lead, eid)
        for tool in ("resume_blocked", "blocked_report_id", "resume_options"):
            self.assertIn(tool, text)
            self.assertIn(tool, hc.role_prompt("coordinator"))

    def test_ask_both_roles_routes_only_to_their_thread_and_never_resumes(self):
        for sid in (self.lead, self.worker):
            did = self.question(sid)
            eid = self.ask(sid, did)
            text = self.sent(sid, eid)
            self.assertIn(did, text)
            self.assertIn("decision_thread", text)
            self.assertIn("reply_decision", text)
            self.assertNotIn("ork.ack", text)
            self.assertEqual(
                self.s.one("SELECT status FROM decisions WHERE id=?", did)["status"], "open"
            )
        self.assertEqual(self.s.task(self.tid)["state"], "needs_decision")
        self.assertEqual(self.s.binding(self.worker)["brief_rev"], 1)

    def test_live_store_routes_discussion_then_final_to_each_owner(self):
        self.s.sql("UPDATE tasks SET state='running' WHERE id=?", (self.tid,))
        for sid in (self.lead, self.worker):
            did = inbox.request(self.s, sid, "Private question", ["A", "B"], "1")["id"]
            revision = inbox.thread(self.s, sid, did)["revision"]
            ask = inbox.ask(self.s, did, revision, "Private clarification")
            self.assertIn("reply_decision", self.sent(sid, ask["event_id"]))
            reply = inbox.reply(self.s, sid, did, ask["revision"], "Private response")
            self.assertEqual(self.state(ask["event_id"]), "acked")
            self.assertFalse(hc.deliver(self.s, sid))
            self.assertEqual(inbox.thread(self.s, sid, did)["phase"], "discussing")
            answer = inbox.answer(self.s, did, reply["revision"], text="Private answer")
            text = self.sent(sid, answer["event_id"])
            self.assertIn("ack_decision" if sid == self.lead else "ork.assignment", text)

    def test_confirmation_uses_the_current_owner_and_exact_outcome(self):
        did = self.question(self.lead)
        old_ask = self.ask(self.lead, did)
        confirmed = self.confirm(self.lead, did)
        self.assertFalse(hc.deliver(self.s, self.lead))
        self.assertEqual(self.state(old_ask), "cancelled")
        text = self.sent(self.lead, confirmed)
        self.assertIn(did, text)
        self.assertIn("ack_decision", text)
        self.assertNotIn("reply_decision", text)
        stale = self.s.event(None, "decision_confirm", did, self.lead)
        self.assertFalse(hc.deliver(self.s, self.lead))
        self.assertEqual(self.state(stale), "cancelled")

    def test_worker_confirmation_and_pre_thread_forwarded_answers(self):
        for legacy in (True, False):
            did = self.question(self.worker)
            confirmed = self.confirm(self.worker, did, legacy=legacy)
            text = self.sent(self.worker, confirmed)
            self.assertIn("ork.assignment", text)
            self.assertIn("ork.ack", text)
            self.assertNotIn("ack_decision", text)
        self.s.sql("UPDATE sessions SET ack=2 WHERE id=?", (self.worker,))
        self.s.sql("UPDATE deliveries SET state='pending' WHERE event_id=?", (confirmed,))
        self.assertFalse(hc.deliver(self.s, self.worker))
        self.assertEqual(self.state(confirmed), "cancelled")

    def test_stale_ask_wrong_target_and_cancelled_task_are_not_delivered(self):
        did = self.question(self.worker)
        old = self.ask(self.worker, did)
        new = self.ask(self.worker, did)
        self.assertFalse(hc.deliver(self.s, self.worker))
        self.assertEqual(self.state(old), "cancelled")
        self.s.sql("UPDATE tasks SET state='cancelled' WHERE id=?", (self.tid,))
        self.assertFalse(hc.deliver(self.s, self.worker))
        self.assertEqual(self.state(new), "cancelled")
        foreign = self.ask(self.lead, did)
        self.assertFalse(hc.deliver(self.s, self.lead))
        self.assertEqual(self.state(foreign), "cancelled")
        self.core.assert_not_called()

    def test_retiring_worker_cancels_thread_but_not_coordinator(self):
        did = self.question(self.worker)
        other = self.question(self.lead)
        eid = self.ask(self.worker, did)
        self.assertTrue(hc.retire(self.s, self.s.binding(self.worker)))
        self.assertEqual(self.state(eid), "cancelled")
        self.assertEqual(
            dict(self.s.sql("SELECT id,status FROM decisions")), {did: "cancelled", other: "open"}
        )
        self.core.assert_not_called()

    def test_lead_restart_transfers_only_unfinished_decisions_without_sending_twice(self):
        worker_did = self.question(self.worker)
        resolved = self.question(self.lead)
        self.s.sql("UPDATE decisions SET status='forwarded' WHERE id=?", (resolved,))
        did = self.question(self.lead)
        ask = self.ask(self.lead, did)
        self.core.side_effect = subprocess.TimeoutExpired("hc", 80)
        with self.assertRaises(subprocess.TimeoutExpired):
            hc.deliver(self.s, self.lead)
        self.assertEqual(self.state(ask), "uncertain")
        self.core.side_effect = None
        other = self.question(self.lead)
        eid = self.confirm(self.lead, other)
        hc.retire(self.s, self.s.binding(self.lead))
        replacement = self.new_lead()
        owners = dict(self.s.sql("SELECT id,attempt_id FROM decisions"))
        self.assertEqual(
            owners,
            {worker_did: self.worker, resolved: self.lead, did: replacement, other: replacement},
        )
        self.assertEqual(self.state(ask), "uncertain")
        self.assertIn(other, self.sent(replacement, eid))
        hc.retire(self.s, self.s.binding(replacement))
        another = self.new_lead()
        self.core.reset_mock()
        self.assertFalse(hc.deliver(self.s, another))
        self.core.assert_not_called()
        self.assertEqual(self.state(eid), "sent")

    def test_blocked_or_legacy_ask_waits_and_changed_binding_prevents_send(self):
        eid = self.ask(self.worker, self.question(self.worker))
        idle = self.active.side_effect(self.s, self.s.binding(self.worker))
        self.active.side_effect = None
        for change in (
            {"status": {"state": "blocked"}},
            {"status": {"state": "working"}},
            {"records": ["approval"]},
            {"turn": 0},
            {"labels": {"ork.runtime": "worker-tools-v7"}},
        ):
            self.active.return_value = idle | change
            self.assertFalse(hc.deliver(self.s, self.worker))
            self.assertEqual(self.state(eid), "inbox_pending")

        def replace(s, a):
            s.sql("UPDATE sessions SET terminal='t9' WHERE id=?", (a["id"],))
            return idle

        self.active.side_effect = replace
        self.assertFalse(hc.deliver(self.s, self.worker))
        self.assertEqual(self.state(eid), "inbox_pending")
        self.core.assert_not_called()
