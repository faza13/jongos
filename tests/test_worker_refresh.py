import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, inbox, jobs, mcp, worker_refresh
from tests.test_store import Base


class WorkerRefresh(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home)))
        self.tid = self.task(mode="write", paths=["states.json"])["id"]
        a = self.s.reserve(self.tid, 1)
        self.sid = a["id"]
        self.old = self.terminal("t1", a["root"], 10)
        self.old["labels"]["ork.runtime"] = "worker-tools-v6"
        self.old["turn"] = 1
        self.terminals = [self.old]
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (self.sid,))
        hc.attach(self.s, a, self.old)
        self.agent = jobs.Agent(self.s, self.sid)
        self.agent.ack(1)
        self.file = Path(a["root"]) / "states.json"
        self.file.write_text('["draft"]')
        self.agent.progress("uji", "Periksa draf")
        self.agent.submit_report(
            "r1",
            "PASS",
            "Siap",
            a["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            ["states.json"],
        )
        self.original = self.s.binding(self.sid)
        self.task_before = self.s.task(self.tid)
        self.thread = "12345678-1234-1234-1234-123456789abc"
        self.log = self.home / "sessions" / f"rollout-date-{self.thread}.jsonl"
        self.log.parent.mkdir()
        meta = {"id": self.thread, "source": "cli", "cwd": a["root"]}
        self.log.write_text(json.dumps({"type": "session_meta", "payload": meta}) + "\n")
        self.logs = self.enterContext(patch("ork.tracker._logs", return_value={self.sid: self.log}))
        self.flags = self.enterContext(patch("ork.hc.flags", return_value=[]))
        self.enterContext(patch("ork.hc._name_tab"))
        self.enterContext(patch("ork.hc.call", side_effect=self.core))
        self.calls = []
        self.lose_reply = False
        self.fail_start = False
        self.target = self.worker()["refresh_target"]

    def terminal(self, address, root, pid):
        return {
            "address": address,
            "name": "ork-" + self.sid,
            "cwd": root,
            "pid": pid,
            "created_ms": pid + 10,
            "foreground": {"name": "codex", "pid": pid, "cwd": root},
            "labels": {
                "ork": self.s.instance,
                "ork.session": self.sid,
                "ork.access": "full",
                "ork.runtime": hc.RUNTIME,
            },
            "state": "live",
            "turn": 0,
            "status": {"app": "codex", "state": "idle"},
        }

    def core(self, cmd, *args):
        self.calls.append(cmd)
        if cmd == "ls":
            key, val = args[-1].split("=", 1)
            # Core only returns summary fields here.
            return [
                {"address": d["address"], "name": d["name"]}
                for d in self.terminals
                if d["labels"].get(key) == val
            ]
        if cmd == "run":
            if self.fail_start:
                raise ValueError("Core unavailable")
            argv = list(args[args.index("--") + 1 :])
            self.assertEqual(argv[-2:], ["resume", self.thread])
            self.assertEqual(args[args.index("--cwd") + 1], self.original["root"])
            d = self.terminal("t2", self.original["root"], 20)
            d.update(
                argv=argv,
                labels=dict(
                    args[i + 1].split("=", 1) for i, x in enumerate(args) if x == "--label"
                ),
            )
            self.terminals.append(d)
            if self.lose_reply:
                raise subprocess.TimeoutExpired("hc", 80)
            return d
        if cmd == "send":
            self.assertEqual(args[:3], ("--if", "idle", "t2"))
            self.assertIn("assignment", args[-1])
            self.assertIn("pstack_read", args[-1])
            self.assertEqual(self.s.binding(self.sid)["terminal"], "t2")
            self.assertFalse(self.s.binding(self.sid)["registered"])
            with patch.dict(os.environ, HC_TERMINAL_ID="t2"):
                mcp.authorize(self.s, self.sid)
            self.terminals[-1]["turn"] = 1
            return {"started": True}
        d = next(item for item in self.terminals if item["address"] == args[0])
        if cmd == "get":
            return d
        if cmd == "kill":
            self.assertEqual(args[0], "t1")
            self.assertTrue(hc.pending_refresh(self.s, self.sid))
            d.update(state="finished", foreground=None, status=None)
            return {}
        self.assertEqual(cmd, "label")
        self.assertEqual(d["state"], "finished")
        for item in args[1:]:
            k, v = item.split("=", 1)
            d["labels"][k] = v
        return {}

    def worker(self):
        return dashboard.status(self.s, True)["workers"][0]

    def refresh(self, target=None):
        return worker_refresh.refresh(self.s, self.sid, target or self.target)

    def test_pending_clarification_waits_for_the_upgraded_worker_in_the_same_checkout(self):
        self.s.sql("UPDATE tasks SET state='running' WHERE id=?", (self.tid,))
        did = self.agent.request_decision("Pilihan?", ["A", "B"], "1")["id"]
        question = inbox.ask(self.s, did, 1, "Apa bedanya?")
        self.assertFalse(hc.deliver(self.s, self.sid))
        self.assertNotIn("send", self.calls)
        self.assertEqual(self.refresh(self.worker()["refresh_target"])["action"], "refreshed")
        self.assertEqual(self.s.task(self.tid)["state"], "needs_decision")
        self.assertEqual(self.agent.assignment()["inbox_decision_id"], did)
        self.assertEqual(self.s.binding(self.sid)["root"], self.original["root"])
        self.assertEqual(self.file.read_text(), '["draft"]')
        with (
            patch("ork.hc.active", return_value=self.terminals[-1]),
            patch("ork.hc.call", return_value={"started": True}) as send,
        ):
            self.assertTrue(hc.deliver(self.s, self.sid))
            self.assertEqual(send.call_args.args[-2], "t2")
            self.assertIn("reply_decision", send.call_args.args[-1])
        inbox.reply(self.s, self.sid, did, question["revision"], "A lebih singkat.")
        self.assertEqual(inbox.thread(self.s, self.sid, did)["phase"], "discussing")
        self.assertEqual(self.agent.assignment()["revision"], 1)

    def preserved(self):
        self.assertEqual(self.s.task(self.tid), self.task_before)
        self.assertEqual(self.file.read_text(), '["draft"]')
        self.assertEqual(
            self.s.one("SELECT id FROM reports WHERE attempt_id=?", self.sid)["id"], "r1"
        )
        self.assertEqual(self.s.one("SELECT count(*) n FROM sessions")["n"], 1)
        for k, v in self.original.items():
            if k not in ("pid", "created_ms", "terminal"):
                self.assertEqual(self.s.binding(self.sid)[k], v)

    def test_refresh_keeps_saved_effort_in_the_same_codex_home(self):
        (self.home / "models_cache.json").write_text(
            '{"models":[{"slug":"alpha","visibility":"list",'
            '"supported_reasoning_levels":[{"effort":"medium"}]}]}'
        )
        self.s.sql(
            "UPDATE agent_launches SET model='alpha',effort='medium' WHERE session_id=?",
            (self.sid,),
        )
        (self.home / "config.toml").write_text('model_reasoning_effort = "high"\n')
        self.assertEqual(self.refresh()["action"], "refreshed")
        argv = self.terminals[-1]["argv"]
        self.assertIn(f"CODEX_HOME={self.home}", argv)
        self.assertEqual(argv[argv.index("--profile") + 1], "ork-effort-medium")
        self.preserved()

    def test_source_drift_does_not_stop_worker(self):
        with (
            patch.dict(hc.LOADED_BUILDS, worker="old"),
            self.assertRaisesRegex(ValueError, "Sumber Ork"),
        ):
            self.refresh()
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys", "label", "run"}))
        self.assertFalse(hc.pending_refresh(self.s, self.sid))
        self.preserved()

    def test_resume_preserves_review_checkout_conversation_and_attempt(self):
        self.s.sql("INSERT INTO model_launches VALUES(?,?)", (self.sid, "my-model"))
        (self.home / "models_cache.json").write_text(
            json.dumps({"models": [{"slug": "my-model", "visibility": "list"}]})
        )
        self.assertEqual(self.refresh()["action"], "refreshed")
        self.assertIn("my-model", self.terminals[-1]["argv"])
        self.assertEqual(self.calls.count("kill"), 1)
        self.assertEqual(self.calls.count("send"), 1)
        self.assertTrue(self.worker()["runtime_current"])
        self.assertNotIn("refresh_target", self.worker())
        self.assertEqual(hc.recover(self.s, True)[0]["action"], "keep")
        self.assertFalse(hc.retire(self.s, self.original))
        with self.assertRaises(ValueError):
            self.refresh()
        self.assertEqual(self.calls.count("run"), 1)
        self.preserved()

    def test_missing_reasoning_does_not_end_worker(self):
        self.s.sql(
            "UPDATE agent_launches SET model='alpha',effort='ultra' WHERE session_id=?", (self.sid,)
        )
        (self.home / "models_cache.json").write_text(
            json.dumps(
                {
                    "models": [
                        {
                            "slug": "alpha",
                            "visibility": "list",
                            "supported_reasoning_levels": [{"effort": "low"}],
                        }
                    ]
                }
            )
        )
        with self.assertRaisesRegex(ValueError, "Reasoning"):
            self.refresh()
        self.assertNotIn("kill", self.calls)
        self.preserved()

    def test_stale_busy_unregistered_or_foreign_sessions_are_preserved(self):
        for changes in (
            {"turn": 0},
            {"turn": 2},
            {"pid": 55},
            {"records": ["waiting"]},
            {"status": {"app": "codex", "state": "working"}},
            {"status": {"app": "codex", "state": "blocked"}},
        ):
            with (
                self.subTest(changes=changes),
                patch.dict(self.old, changes),
                self.assertRaises(ValueError),
            ):
                self.refresh()
        for flags in ("registered=0", "ack=0"):
            self.s.sql("UPDATE sessions SET " + flags)
            self.assertNotIn("refresh_target", self.worker())
            with self.assertRaises(ValueError):
                self.refresh()
            self.s.sql("UPDATE sessions SET registered=1, ack=1")
        self.s.event(self.tid, "pending", "Pesan", self.sid)
        self.assertNotIn("refresh_target", self.worker())
        with self.assertRaises(ValueError):
            self.refresh()
        self.assertNotIn("kill", self.calls)
        self.preserved()

    def test_ambiguous_terminal_or_invalid_log_and_changed_turn_before_kill(self):
        self.logs.return_value = {}
        with self.assertRaises(ValueError):
            self.refresh()
        self.logs.return_value = {self.sid: self.log, "foreign": self.log}
        with self.assertRaises(ValueError):
            self.refresh()
        self.logs.return_value = {self.sid: self.log}
        self.terminals.append(self.terminal("t99", self.original["root"], 25))
        with self.assertRaises(ValueError):
            self.refresh()
        self.terminals.pop()
        self.flags.side_effect = lambda *args: self.old.update(turn=2) or []
        with self.assertRaises(ValueError):
            self.refresh()
        self.old["turn"] = 1
        self.log.write_text("{}")
        with self.assertRaises(ValueError):
            self.refresh()
        self.assertNotIn("kill", self.calls)
        self.assertIsNone(hc.pending_refresh(self.s, self.sid))
        self.preserved()

    def test_preflight_failure_and_interrupted_live_worker_change(self):
        self.flags.side_effect = ValueError("configuration")
        with self.assertRaises(ValueError):
            self.refresh()
        self.flags.side_effect = None
        with (
            patch(
                "ork.worker_refresh.hc.call",
                side_effect=lambda cmd, *args: self.core(cmd, *args) if cmd != "kill" else {},
            ),
            self.assertRaises(ValueError),
        ):
            self.refresh()
        self.assertIsNone(hc.pending_refresh(self.s, self.sid))
        p = worker_refresh._prepare(self.s, self.original, self.target)
        self.s.sql(
            "INSERT INTO metadata VALUES(?,?)",
            ("worker_refresh:" + self.sid, json.dumps(p, sort_keys=True)),
        )
        self.old["turn"] = 2
        with self.assertRaises(ValueError):
            self.refresh(p["token"])
        self.assertIsNone(hc.pending_refresh(self.s, self.sid))
        self.assertNotIn("kill", self.calls)
        self.preserved()

    def test_retry_after_launch_failure_keeps_slot_and_never_kills_twice(self):
        self.fail_start = True
        with self.assertRaises(ValueError):
            self.refresh()
        pending = self.worker()
        self.assertTrue(pending["refresh_pending"])
        self.assertFalse(pending["verified"])
        self.assertEqual(hc.recover(self.s, True)[0]["action"], "refresh_pending")
        with self.assertRaises(ValueError):
            hc.release(self.s, self.sid)
        with self.assertRaises(ValueError):
            self.refresh()
        self.preserved()
        self.fail_start = False
        self.assertEqual(self.refresh(pending["refresh_target"])["action"], "refreshed")
        self.assertEqual(self.calls.count("kill"), 1)
        self.preserved()

    def test_lost_response_reuses_verified_replacement_only(self):
        self.lose_reply = True
        with self.assertRaises(subprocess.TimeoutExpired):
            self.refresh()
        target = self.worker()["refresh_target"]
        with (
            patch.dict(self.terminals[-1]["labels"], {"ork.refresh": "wrong"}),
            self.assertRaises(ValueError),
        ):
            self.refresh(target)
        self.assertEqual(self.refresh(target)["action"], "refreshed")
        self.assertEqual(self.calls.count("run"), 1)
        self.assertEqual(self.calls.count("kill"), 1)
        self.preserved()

    def test_missing_mcp_confirmation_does_not_imply_success_or_retry_send(self):
        def uncertain(command, *args):
            if command == "send":
                raise subprocess.TimeoutExpired("hc", 80)
            return self.core(command, *args)

        with (
            patch("ork.hc.call", side_effect=uncertain) as core,
            patch("ork.worker_refresh.time.monotonic", side_effect=[0, 0, 10]),
        ):
            result = self.refresh()
        self.assertEqual(result["action"], "resumed")
        self.assertIsNone(result["runtime_current"])
        self.assertEqual(sum(c.args[0] == "send" for c in core.call_args_list), 1)
        self.assertTrue(self.worker()["awaiting_registration"])
        self.assertNotIn("refresh_target", self.worker())
        self.assertEqual(self.s.task(self.tid), self.task_before)

    def test_release_with_same_turn_cannot_target_new_terminal(self):
        jobs.review(self.s, self.tid, "r1", "Diperiksa")
        w = self.worker()
        self.refresh(w["refresh_target"])
        self.assertEqual(w["release_turn"], self.worker()["release_turn"])
        for old_target in (None, w["release_target"]):
            with self.assertRaises(ValueError):
                hc.release(self.s, self.sid, expected_turn=1, expected_target=old_target)
        self.assertEqual(self.calls.count("kill"), 1)
