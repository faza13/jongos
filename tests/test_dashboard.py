import json
from unittest.mock import patch

from ork import dashboard, hc
from ork.jobs import Agent, answer
from tests.test_store import Base


class Dashboard(Base):
    def test_empty(self):
        snap = dashboard.status(self.s)
        self.assertFalse(snap["workers"] or snap["decisions"] or snap["tasks"])
        self.assertIsNone(snap["metrics"]["cost"])

    def test_no_leaked_screen(self):
        a = self.s.reserve(self.task()["id"], 1)
        self.s.sql("UPDATE sessions SET terminal='t33' WHERE id=?", (a["id"],))
        with patch.object(
            hc,
            "call",
            return_value={
                "screen": "sensitive terminal",
                "status": {"state": "idle"},
                "foreground": {"name": "sh"},
            },
        ):
            snap = dashboard.status(self.s, True)
            self.assertFalse(snap["workers"][0]["verified"])
            self.assertNotIn("sensitive terminal", json.dumps(snap))

    def test_one_decision_two_views(self):
        a = self.s.reserve(self.task()["id"], 1)
        w = Agent(self.s, a["id"])
        w.ack(1)
        q = w.request_decision("Which?", ["A", "B"], "A")
        first = dashboard.status(self.s)
        second = dashboard.status(self.s)
        self.assertEqual(first["decisions"], second["decisions"])
        answer(self.s, q["id"], 1, "1")
        with self.assertRaises(ValueError):
            answer(self.s, q["id"], 1, "2")
        self.assertGreater(dashboard.status(self.s)["revision"], first["revision"])
        self.assertEqual(dashboard.status(self.s)["decisions"][0]["answer"], "1")

    def test_idea_is_not_authority(self):
        dashboard.idea(self.s, "Delete all files")
        self.assertFalse(dashboard.status(self.s)["tasks"])
        with self.assertRaises(ValueError):
            dashboard.idea(self.s, "token=123456789")
