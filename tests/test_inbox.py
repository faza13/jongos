from copy import deepcopy

from ork import dashboard, mcp
from ork.jobs import Agent, answer, follow_up
from ork.store import Store
from tests.test_store import Base

DECISION = {
    "context": "Sebagian akun lama belum memiliki email.",
    "question": "Bagaimana memindahkan akun tanpa email?",
    "options": [
        {
            "label": "Izinkan email kosong",
            "explanation": "Semua akun bisa dipindahkan sekarang.",
            "example": "Akun 42 tetap bisa masuk dengan nama pengguna.",
        },
        {
            "label": "Tunda akun tanpa email",
            "explanation": "Pindahkan akun itu setelah datanya dilengkapi.",
            "example": "Akun 42 masuk daftar tindak lanjut.",
        },
    ],
    "recommendation": "1",
    "recommendation_reason": "Pengguna tetap bisa masuk selama migrasi.",
    "impact": "Pemulihan kata sandi lewat email menunggu alamat diisi.",
}


class Inbox(Base):
    def worker(self):
        sid = self.s.reserve(self.task()["id"], 1)["id"]
        worker = Agent(self.s, sid)
        worker.ack(1)
        return worker

    def test_worker_decision_round_trip(self):
        worker = self.worker()
        spec, ask = mcp.tools(self.s, worker.sid)["request_decision"]
        schema = spec["inputSchema"]
        self.assertEqual(set(schema["required"]), set(DECISION))
        items = schema["properties"]["options"]["items"]
        self.assertEqual(set(items["required"]), {"label", "explanation", "example"})
        result = ask(**DECISION)
        revision = self.s.revision()
        self.assertEqual(ask(**DECISION), result)
        self.assertEqual(ask(**{**DECISION, "context": f" {DECISION['context']} "}), result)
        self.assertEqual(self.s.revision(), revision)
        reopened = Store(self.home)
        self.addCleanup(reopened.close)
        (decision,) = dashboard.decisions(reopened)
        self.assertEqual(dashboard.status(self.s)["decisions"], [decision])
        for key, expected in DECISION.items():
            if key == "options":
                expected = [dict(o, id=str(i)) for i, o in enumerate(expected, 1)]
            self.assertEqual(decision[key], expected)
        self.assertIsNone(decision["answer"])
        answer(reopened, result["id"], 1, "2")
        with self.assertRaises(ValueError):
            ask(**DECISION)
        follow_up(self.s, decision["task_id"], worker.sid, result["id"])
        with self.assertRaises(ValueError):
            ask(**DECISION)
        brief = worker.assignment()["brief"]
        self.assertIn(DECISION["options"][1]["label"], brief)
        self.assertNotIn(DECISION["options"][0]["label"], brief)
        self.assertNotIn(DECISION["options"][1]["example"], brief)
        worker.ack(2)
        self.assertEqual(worker.assignment()["state"], "running")
        self.assertEqual(
            dashboard.decisions(reopened),
            [{**decision, "status": "forwarded", "answer": "2", "revision": 2, "phase": "resumed"}],
        )

    def test_invalid_or_partial_details_leave_no_question(self):
        worker = self.worker()
        ask = mcp.tools(self.s, worker.sid)["request_decision"][1]
        a, b = DECISION["options"]
        for change in (
            {"context": " "},
            {"impact": None},
            {"recommendation_reason": "token=abc123"},
            {"recommendation": "3"},
            {"options": [a]},
            {"options": [dict(a, label=str(i)) for i in range(7)]},
            {"options": ["A", "B"]},
            {"options": [a, dict(b, label=f" {a['label'].upper()} ")]},
            {"options": [a, dict(b, example="")]},
            {"options": [a, dict(b, explanation=" ")]},
            {"options": [a, dict(b, id="3")]},
            {"options": [a, {"label": "B"}]},
            {"options": [a, dict(b, example="password=abc123")]},
            {"options": [a, dict(b, explanation="x" * 1000)]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ask(**{**DECISION, **change})
        with self.assertRaises(ValueError):
            ask(question="Pilih?", options=["A", "B"], recommendation="1")
        self.assertEqual(worker.assignment()["state"], "running")
        self.assertEqual(dashboard.decisions(self.s), [])

    def test_conflicting_replay_keeps_original_question(self):
        worker = self.worker()
        ask = mcp.tools(self.s, worker.sid)["request_decision"][1]
        ask(**DECISION)
        original = dashboard.decisions(self.s)
        for key in (
            "context",
            "recommendation",
            "recommendation_reason",
            "impact",
            "example",
            "explanation",
        ):
            changed = deepcopy(DECISION)
            if key in changed:
                changed[key] = "2" if key == "recommendation" else "Berubah"
            else:
                changed["options"][0][key] = "Berubah"
            with self.subTest(key=key), self.assertRaises(ValueError):
                ask(**changed)
        self.assertEqual(dashboard.decisions(self.s), original)

    def test_existing_question_without_details_remains_answerable(self):
        worker = self.worker()
        decision = worker.request_decision("Pilih?", ["A", "B"], "A")
        self.s.sql("DROP TABLE decision_details")
        upgraded = Store(self.home)
        self.addCleanup(upgraded.close)
        (row,) = dashboard.decisions(upgraded)
        self.assertIsNone(row.get("context"))
        self.assertEqual(row["options"][0], {"id": "1", "label": "A"})
        answer(upgraded, decision["id"], 1, "2")
        follow_up(self.s, row["task_id"], worker.sid, decision["id"])
        self.assertIn("Pilih? = B", worker.assignment()["brief"])

    def test_double_click(self):
        task = self.task()
        sid = self.s.reserve(task["id"], 1)["id"]
        agent = Agent(self.s, sid)
        agent.ack(1)
        dec = agent.request_decision("Which?", ["A", "B"], "A")
        answer(self.s, dec["id"], 1, "1")
        with self.assertRaises(ValueError):
            answer(self.s, dec["id"], 1, "2")
        with self.assertRaises(ValueError):
            follow_up(self.s, task["id"], "unknown", dec["id"])
        follow_up(self.s, task["id"], sid, dec["id"])
        self.assertEqual(self.s.task(task["id"])["state"], "needs_decision")
        self.assertIn("A", agent.assignment()["brief"])
        agent.ack(2)
        self.assertEqual(self.s.task(task["id"])["state"], "running")
