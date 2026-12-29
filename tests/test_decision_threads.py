"""Decisions persist across turns. Only a final user answer resumes work."""

import io
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from unittest.mock import patch

from ork import cli, dashboard, handoff, hc, inbox, jobs, mcp
from ork.store import Store
from tests.test_inbox import DECISION
from tests.test_store import Base


class DecisionThreads(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch("ork.hc.launch", side_effect=lambda s, a: a))
        self.lead = hc.start(self.s, self.home, "")["id"]
        self.tools = {k: v[1] for k, v in mcp.tools(self.s, self.lead).items()}

    def worker(self):
        a = self.s.reserve(self.task()["id"], 1)
        worker = jobs.Agent(self.s, a["id"])
        worker.ack(1)
        return worker

    def test_global_questions_independent_of_projects_and_tasks(self):
        request = self.tools["request_decision"]
        did = request(**DECISION)["id"]
        self.assertEqual(request(**DECISION)["id"], did)
        other = request(**{**DECISION, "question": "Pilihan akun kedua?"})["id"]
        self.assertNotEqual(did, other)
        self.assertEqual(self.s.rows("SELECT id FROM tasks"), [])
        asked = inbox.ask(self.s, did, 1, "Apa dampaknya bagi akun lama?")
        with self.assertRaises(ValueError):
            self.tools["ack_event"](asked["event_id"])
        thread = self.tools["decision_thread"](decision_id=did)
        self.assertIsNone(thread["task_id"])
        self.assertIsNone(thread["project"])
        self.assertEqual(thread["owner_role"], "coordinator")
        self.assertEqual(thread["phase"], "waiting_agent")
        self.assertEqual(thread["owner_name"], self.s.lead()["display_name"])
        self.tools["reply_decision"](
            decision_id=did, revision=2, message="Tidak perlu mengubah nama pengguna."
        )
        self.assertEqual(self.tools["decision_thread"](decision_id=did)["phase"], "discussing")
        with self.assertRaises(ValueError):
            self.tools["ack_decision"](decision_id=did, revision=3)
        final = inbox.answer(self.s, did, 3, text="Pindahkan akun staf saja.")
        with self.assertRaises(ValueError):
            self.tools["ack_event"](final["event_id"])
        with self.assertRaises(ValueError):
            self.tools["ack_decision"](decision_id=did, revision=3)
        self.assertEqual(self.tools["decision_thread"](decision_id=did)["phase"], "decided")
        self.tools["ack_decision"](decision_id=did, revision=4)
        self.assertEqual(self.tools["decision_thread"](decision_id=other)["phase"], "waiting_user")
        restarted = Store(self.home)
        self.addCleanup(restarted.close)
        row = inbox.thread(restarted, self.lead, did)
        self.assertEqual(row["phase"], "resumed")
        self.assertEqual(row["custom_answer"], "Pindahkan akun staf saja.")
        self.assertIsNone(row["answer"])
        self.assertEqual([m["role"] for m in row["messages"]], ["user", "agent"])
        self.assertEqual(self.tools["next_events"](timeout_s=0), [])

    def test_worker_rounds_only_final_answer_advances_brief_and_handoff(self):
        worker = self.worker()
        initial = self.s.binding(worker.sid)
        tid = initial["task_id"]
        tools = {k: v[1] for k, v in mcp.tools(self.s, worker.sid).items()}
        self.assertNotIn("ack_decision", tools)
        self.assertNotIn("answer", tools)
        did = tools["request_decision"](**DECISION)["id"]
        for i in (1, 3):
            inbox.ask(self.s, did, i, "Apa contohnya?")
            with self.assertRaises(ValueError):
                inbox.ask(self.s, did, i + 1, "Jelaskan juga.")
            with self.assertRaises(ValueError):
                worker.ack(1)
            with self.assertRaises(ValueError):
                worker.progress("lanjut", "Tidak boleh.")
            self.assertEqual(worker.assignment()["inbox_decision_id"], did)
            tools["reply_decision"](decision_id=did, revision=i + 1, message=f"Contoh {i}")
            with self.assertRaises(ValueError):
                tools["reply_decision"](decision_id=did, revision=i + 1, message="Balasan kedua")
            with self.assertRaises(ValueError):
                inbox.answer(self.s, did, i + 1, "1")
            self.assertEqual(self.s.binding(worker.sid), initial)
            self.assertEqual(self.s.task(tid)["state"], "needs_decision")
        final = inbox.answer(self.s, did, 5, text="Pindahkan akun staf saja.")
        decision = tools["decision_thread"](decision_id=did)
        self.assertEqual(decision["phase"], "decided")
        self.assertEqual(len(decision["messages"]), 4)
        self.assertEqual(self.s.task(tid)["state"], "needs_decision")
        self.assertEqual(
            jobs.follow_up(self.s, tid, worker.sid, did),
            {"revision": 2, "event_id": final["event_id"]},
        )
        self.assertEqual(worker.assignment()["brief"].count("Pindahkan akun staf saja."), 1)
        self.assertNotIn("Contoh 3", worker.assignment()["brief"])
        self.assertEqual(
            handoff._context(self.s, tid)["decisions"][0]["answer"], decision["custom_answer"]
        )
        with self.assertRaises(ValueError):
            worker.ack(1)
        worker.ack(2)
        self.assertEqual(tools["decision_thread"](decision_id=did)["phase"], "resumed")
        self.assertEqual(self.s.task(tid)["state"], "running")
        self.assertEqual(self.s.task(tid)["attempt_id"], worker.sid)
        self.assertEqual(self.s.binding(worker.sid)["root"], initial["root"])

    def test_question_and_reply_are_scoped_to_original_agent(self):
        worker = self.worker()
        lead_id = self.tools["request_decision"](**DECISION)["id"]
        worker_id = worker.request_decision(**DECISION)["id"]
        for did, outsider in ((lead_id, worker.sid), (worker_id, self.lead)):
            inbox.ask(self.s, did, 1, "Contoh?")
            with self.assertRaises(ValueError):
                inbox.thread(self.s, outsider, did)
            with self.assertRaises(ValueError):
                inbox.reply(self.s, outsider, did, 2, "Bukan milik saya")
            inbox.answer(self.s, did, 2, "1")
            owner = self.lead if did == lead_id else worker.sid
            with self.assertRaises(ValueError):
                inbox.reply(self.s, owner, did, 2, "Terlambat")
            self.assertEqual(len(inbox.thread(self.s, owner, did)["messages"]), 1)
        with self.assertRaises(ValueError):
            inbox.acknowledge(self.s, worker.sid, lead_id, 3)
        self.assertEqual(len(self.s.rows("SELECT * FROM deliveries WHERE state='cancelled'")), 2)

    def test_older_mcp_cannot_drain_thread_messages_even_if_send_did_not_start(self):
        worker = self.worker()
        did = worker.request_decision(**DECISION)["id"]
        event = inbox.ask(self.s, did, 1, "Bagaimana?")
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (worker.sid,))
        idle = {
            "address": "t1",
            "status": {"state": "idle"},
            "turn": 1,
            "labels": {"ork.runtime": hc.RUNTIME},
        }
        with (
            patch("ork.hc.active", return_value=idle),
            patch("ork.hc.call", return_value={"started": False}),
        ):
            self.assertEqual(inbox.notify(self.s, event)["delivery"], "pending")
        self.assertFalse(
            self.s.rows("SELECT * FROM deliveries WHERE state='pending' AND target=?", worker.sid)
        )
        visible = next(
            d for d in dashboard.status(self.s)["deliveries"] if d["event_id"] == event["event_id"]
        )
        self.assertEqual(visible["state"], "pending")

    def test_offline_claudia_takes_over_only_unanswered_turn(self):
        did = self.tools["request_decision"](**DECISION)["id"]
        hc.retire(self.s, self.s.lead())
        inbox.ask(self.s, did, 1, "Jelaskan.")
        final = inbox.answer(self.s, did, 2, "2")
        replacement = hc.start(self.s, self.home, "")["id"]
        self.assertEqual(
            self.s.rows("SELECT target,event_id FROM deliveries"),
            [{"target": replacement, "event_id": final["event_id"]}],
        )
        inbox.acknowledge(self.s, replacement, did, 3)
        self.assertEqual(inbox.thread(self.s, replacement, did)["phase"], "resumed")

    def test_conflicting_confirm_and_reply_commit_one_revision_only(self):
        worker = self.worker()
        did = worker.request_decision(**DECISION)["id"]
        inbox.ask(self.s, did, 1, "Coba jelaskan.")

        def attempt(choice):
            session = Store(self.home)
            try:
                if choice:
                    return inbox.answer(session, did, 2, "1")
                return inbox.reply(session, worker.sid, did, 2, "Sudah dijelaskan.")
            except ValueError:
                return None
            finally:
                session.close()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(attempt, (False, True))), 1)
        row = inbox.thread(self.s, worker.sid, did)
        self.assertEqual(row["revision"], 3)
        self.assertIn(row["phase"], ("decided", "discussing"))
        if row["phase"] == "discussing":
            inbox.answer(self.s, did, 3, "2")
        self.assertEqual(len(self.s.rows("SELECT * FROM decision_outcomes")), 1)
        self.assertEqual(worker.assignment()["revision"], 2)

    def test_cli_preserves_literal_input_and_rejects_ambiguous_or_unsafe_data(self):
        did = self.tools["request_decision"](**DECISION)["id"]
        for text in ("  ", "token=abc123", "x" * 2001):
            with self.assertRaises(ValueError):
                inbox.ask(self.s, did, 1, text)
            with self.assertRaises(ValueError):
                inbox.answer(self.s, did, 1, text=text)
        with self.assertRaises(ValueError):
            inbox.answer(self.s, did, 1, "1", text="B")
        with self.assertRaises(ValueError):
            inbox.answer(self.s, did, True, "1")

        def run(*args):
            output = io.StringIO()
            with (
                patch("sys.argv", ["ork", "--home", str(self.home), *args]),
                redirect_stdout(output),
                patch("ork.hc.deliver", side_effect=OSError),
            ):
                cli.main()
            return json.loads(output.getvalue())

        self.assertEqual(run("ask", did, "1", "--", "--opsi 1?")["delivery"], "pending")
        self.assertEqual(
            self.tools["decision_thread"](decision_id=did)["messages"][0]["body"], "--opsi 1?"
        )
        self.assertEqual(
            run("answer", did, "2", "--text=--opsi kedua")["custom_answer"], "--opsi kedua"
        )
