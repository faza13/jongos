from ork.jobs import Agent, answer, follow_up
from tests.test_store import Base


class Inbox(Base):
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
