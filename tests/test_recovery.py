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
