import subprocess
from unittest.mock import patch

from ork import hc
from tests.test_store import Base


class Delivery(Base):
    def setUp(self):
        super().setUp()
        self.a = self.s.reserve(self.task()["id"], 1)
        self.sid = self.a["id"]
        self.s.sql("UPDATE sessions SET registered=1,terminal='t99' WHERE id=?", (self.sid,))
        self.s.event(self.a["task_id"], "follow_up", "d1", self.sid)

    def state(self):
        return self.s.one("SELECT state FROM deliveries")["state"]

    def terminal(self, state):
        return {"status": {"state": state}, "turn": 1, "address": "t99", "records": {}}

    def test_done_to_idle(self):
        with (
            patch("ork.hc.active", side_effect=[self.terminal("done"), self.terminal("idle")]),
            patch("ork.hc.subprocess.run") as run,
            patch("ork.hc.call", return_value={"started": True}) as call,
        ):
            self.assertTrue(hc.deliver(self.s, self.sid))
            self.assertFalse(hc.deliver(self.s, self.sid))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(self.state(), "sent")

    def test_refuse_busy_or_unknown(self):
        for state in ("working", "blocked", "unknown"):
            with (
                patch("ork.hc.active", return_value=self.terminal(state)),
                patch("ork.hc.call") as call,
            ):
                self.assertFalse(hc.deliver(self.s, self.sid))
                call.assert_not_called()
        self.assertEqual(self.state(), "pending")

    def test_indeterminate_no_duplicate(self):
        with (
            patch("ork.hc.active", return_value=self.terminal("idle")),
            patch("ork.hc.call", side_effect=subprocess.TimeoutExpired("hc", 80)) as call,
        ):
            with self.assertRaises(subprocess.TimeoutExpired):
                hc.deliver(self.s, self.sid)
            self.assertEqual(self.state(), "uncertain")
            self.assertFalse(hc.deliver(self.s, self.sid))
            self.assertEqual(call.call_count, 1)

    def test_rebind_pending_coordinator(self):
        self.s.event(None, "idea", "foo", "lead")
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.api, "a")
            with self.assertRaises(ValueError):
                hc.start(self.s, self.api, "b")
            hc.retire(self.s, lead)
            other = hc.start(self.s, self.api, "c")
            self.assertEqual(
                len(self.s.rows("SELECT * FROM deliveries WHERE target=?", other["id"])), 1
            )
