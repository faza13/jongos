from unittest.mock import patch

from ork import hc, jobs, mcp
from tests.test_store import Base


class Messages(Base):
    def setUp(self):
        super().setUp()
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            self.lead = hc.start(self.s, self.home, "")["id"]
        self.fe = self.start("R", "ui", "FE")
        self.be = self.start("R", "api", "BE")
        self.other = self.start("other", "api", "BE")

    def start(self, request, project, job):
        task = self.s.create(request, project, job, "Check")
        a = self.s.reserve(task["id"], 1)
        jobs.Agent(self.s, a["id"]).ack(1)
        return a

    def call(self, actor, tool, **kw):
        sid = actor if isinstance(actor, str) else actor["id"]
        return mcp.tools(self.s, sid)[tool][1](**kw)

    def ask(self, **overrides):
        args = {"task_id": self.be["task_id"], "message_id": "query", "message": "Kolom status?"}
        return self.call(self.fe, "send_message", **{**args, **overrides})

    def test_conversation_and_coordinator(self):
        assignment = self.call(self.fe, "assignment")
        self.assertEqual([p["task_id"] for p in assignment["peers"]], [self.be["task_id"]])
        first = self.ask()
        self.assertEqual(self.ask(), first)
        with self.assertRaises(ValueError):
            self.ask(message="Pesan lain")
        self.assertEqual(self.call(self.fe, "assignment"), assignment)
        self.s.sql("UPDATE sessions SET registered=1,terminal='t7' WHERE id=?", (self.be["id"],))
        d = {"address": "t7", "status": {"state": "working"}, "turn": 1}
        with (
            patch("ork.hc.active", return_value=d),
            patch("ork.hc.call", return_value={"started": True}) as send,
        ):
            self.assertTrue(hc.deliver(self.s, self.be["id"]))
            self.assertIn("messages", send.call_args.args[-1])
            self.assertNotIn("Kolom", send.call_args.args[-1])
        messages = self.call(self.be, "messages", request_id="R")
        self.assertEqual([m["message"] for m in messages], ["Kolom status?"])
        self.assertEqual(
            self.s.one("SELECT state FROM deliveries WHERE target=?", self.be["id"])["state"],
            "acked",
        )
        for actor, text in [(self.be, "status"), (self.lead, "Pakai kontrak yang tercatat")]:
            self.call(
                actor,
                "send_message",
                task_id=self.fe["task_id"],
                message_id="reply",
                message=text,
                reply_to=first["event_id"],
            )
        replies = self.call(self.fe, "messages", request_id="R", after=first["event_id"])
        self.assertEqual([r["message"] for r in replies], ["status", "Pakai kontrak yang tercatat"])
        self.assertEqual(self.call(self.lead, "messages", request_id="R"), messages + replies)
        self.assertEqual(self.s.binding(self.fe["id"])["brief_rev"], 1)
        self.assertFalse(self.s.rows("SELECT * FROM grants"))

    def test_no_cross_request_or_decision_override(self):
        question = self.ask()
        with self.assertRaises(ValueError):
            self.call(self.other, "messages", request_id="R")
        for target in (self.other, self.fe):
            with self.assertRaises(ValueError):
                self.ask(task_id=target["task_id"], message_id="new")
        with self.assertRaises(ValueError):
            self.call(
                self.lead,
                "send_message",
                task_id=self.other["task_id"],
                message_id="foreign",
                message="X",
                reply_to=question["event_id"],
            )
        with self.assertRaises(ValueError):
            self.ask(message="token=abc123", message_id="unsafe")
        self.call(
            self.be,
            "request_decision",
            context="API dan UI memakai kode status berbeda.",
            question="Pilih kode status?",
            options=[
                {"label": "A", "explanation": "Ikuti API.", "example": "UI membaca A."},
                {"label": "B", "explanation": "Ikuti UI.", "example": "API mengirim B."},
            ],
            recommendation="1",
            recommendation_reason="Klien lama sudah membaca A.",
            impact="UI perlu menyesuaikan kode status.",
        )
        with self.assertRaises(ValueError):
            self.ask(message_id="answer", message="B")
        self.assertEqual(self.s.one("SELECT status FROM decisions")["status"], "open")
        self.assertEqual(self.s.task(self.be["task_id"])["state"], "needs_decision")

    def test_reply_to_coordinator_is_delivered_to_lead_only(self):
        sent = self.call(
            self.lead,
            "send_message",
            task_id=self.fe["task_id"],
            message_id="context",
            message="Ada rujukan?",
        )
        reply = {
            "task_id": "Claudia",
            "reply_to": sent["event_id"],
            "message_id": "reference",
            "message": "spec.md",
        }
        with self.assertRaises(ValueError):
            self.call(self.be, "send_message", **reply)
        event = self.call(self.fe, "send_message", **reply)
        self.assertEqual(self.call(self.fe, "send_message", **reply), event)
        self.assertEqual(self.call(self.be, "messages", request_id="R"), [])
        self.assertEqual(self.call(self.lead, "messages", request_id="R")[-1]["target_task"], None)
        question, answer = self.call(
            self.lead, "timeline", request_id="R", after=sent["event_id"] - 1
        )
        self.assertEqual(
            (question["task_id"], question["target_task"], question["worker"]),
            (None, self.fe["task_id"], "Claudia"),
        )
        self.assertEqual(
            (answer["task_id"], answer["target_task"], answer["reply_to"]),
            (self.fe["task_id"], None, sent["event_id"]),
        )
        self.assertEqual(
            self.s.rows("SELECT target FROM deliveries WHERE event_id=?", event["event_id"]),
            [{"target": self.lead}],
        )

    def test_investigation_gap_reaches_claudia_without_prior_message(self):
        worker = jobs.Agent(self.s, self.fe["id"])
        gap = "Belum ada bukti tahap mana yang gagal"
        with self.assertRaisesRegex(ValueError, "reply_to"):
            self.call(self.fe, "send_message", task_id="Claudia", message_id="gap", message=gap)
        worker.progress("investigasi", gap)
        worker.submit_report("gap", "BLOCKED", gap, self.fe["base_sha"], [], [], [gap], [])
        report = self.call(self.lead, "report", task_id=self.fe["task_id"])
        self.assertEqual(report["gaps"], [gap])
        events = self.call(self.lead, "next_events", timeout_s=0)
        self.assertIn("blocked", [e["kind"] for e in events])
        self.assertFalse(self.s.rows("SELECT * FROM messages"))
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))
        prompt = hc.role_prompt("worker")
        self.assertIn("Tanpa pesan awal dari Claudia", prompt)
        self.assertIn("reply_to=event_id", prompt)
