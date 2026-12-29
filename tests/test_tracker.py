import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork import hc, tracker
from ork.store import Store
from tests.test_usage import event


class Tracker(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(root / "codex")))
        self.logs = root / "codex/sessions"
        self.logs.mkdir(parents=True)
        self.s = Store(root / "ork")
        self.addCleanup(self.s.close)
        self.project = root / "project"
        self.project.mkdir()
        self.s.register("project", self.project, no_git=True)
        self.enterContext(patch("ork.tracker.shutil.which", return_value="/mock/lsof"))
        self.enterContext(patch("ork.tracker.subprocess.run", side_effect=self.run_probe))
        self.terminals = {}
        self.files = {}
        self.batches = []

    def run_probe(self, args, **kw):
        self.assertLessEqual(kw["timeout"], 2)
        self.assertTrue(kw["check"])
        if args[0] == "ps":
            return subprocess.CompletedProcess(args, 0, stdout="")
        if args[0] == "/mock/lsof":
            self.assertEqual(args[1:3], ["-nP", "-p"])
            self.assertEqual(args[4:], ["-Fn"])
            self.batches.append(args[3])
            result = "".join(
                f"p{pid}\n" + "".join(f"n{f}\n" for f in paths) for pid, paths in self.files.items()
            )
        else:
            self.assertEqual(args[:2], [hc.HC, "get"])
            result = json.dumps(self.terminals[args[2]]).encode()
        return subprocess.CompletedProcess(args, 0, stdout=result)

    def attach(self, pid, worker=False, previous_log=None):
        if worker:
            task = self.s.create("r", "project", str(pid), "Check")
            a = self.s.reserve(task["id"], 1)
        else:
            with patch("ork.hc.launch", side_effect=lambda _, session: session):
                a = hc.start(self.s, self.project, "")
        address = f"t{pid}"
        d = {
            "address": address,
            "labels": {"ork": self.s.instance, "ork.session": a["id"]},
            "pid": pid,
            "created_ms": pid,
            "cwd": a["root"],
            "foreground": {"name": "codex", "pid": pid, "cwd": a["root"]},
            "status": {"app": "codex"},
            "state": "live",
        }
        self.terminals[address] = d
        hc.attach(self.s, a, d)
        thread = f"12345678-1234-1234-1234-{pid:012d}"
        log = previous_log or self.logs / f"rollout-date-{thread}.jsonl"
        if not previous_log:
            meta = {"source": "cli", "id": thread, "cwd": a["root"], "brief": "private"}
            log.write_text(json.dumps({"type": "session_meta", "payload": meta}) + "\n")
        self.files[pid] = [log]
        return log

    def test_verified_threads_only_and_no_duplicate_sampling_or_disclosure(self):
        lead = self.attach(11)
        worker = self.attach(12, worker=True)
        self.attach(13, worker=True)
        self.terminals["t13"]["foreground"]["name"] = "other"
        with lead.open("a") as out:
            out.write(event({"total_tokens": 100, "input_tokens": 85, "cached_input_tokens": 70}))
        with worker.open("a") as out:
            out.write(event({"total_tokens": 5}) + event({"total_tokens": 8}))
        (self.logs / "rollout-foreign.jsonl").write_text(
            event({"total_tokens": 99999}, {"primary": {"used_percent": 77}})
        )
        revision = self.s.revision()
        data = tracker.snapshot(self.s)
        self.assertEqual(data["active_tokens"], 108)
        self.assertEqual(data["total_tokens"], 108)
        self.assertEqual((data["active"], data["measured"]), (3, 2))
        self.assertEqual(data["sessions"][0]["cached_input_tokens"], 70)
        self.assertIsNone(data["sessions"][2]["total_tokens"])
        self.assertEqual(data["quota"]["primary"]["used_percent"], 77)
        self.assertEqual(self.batches, ["11,12"])
        self.assertEqual(tracker.snapshot(self.s), data)
        self.assertEqual(self.s.revision(), revision)
        rows = self.s.rows("SELECT * FROM usage_totals")
        self.assertEqual(len(rows), 2)
        for secret in ("private", "99999", "used_percent", str(self.project)):
            self.assertNotIn(secret, json.dumps(rows))
        for secret in ("private", "99999", str(self.project)):
            self.assertNotIn(secret, json.dumps(data))

    def test_resuming_claudia_updates_one_total_and_survives_retirement(self):
        path = self.attach(11)
        with path.open("a") as out:
            out.write(event({"total_tokens": 100}))
        self.assertEqual(tracker.snapshot(self.s)["total_tokens"], 100)
        hc.retire(self.s, self.s.lead())
        self.attach(12, previous_log=path)
        with path.open("a") as out:
            out.write(event({"total_tokens": 123}))
        self.assertEqual(tracker.snapshot(self.s)["total_tokens"], 123)
        with path.open("a") as out:
            out.write(event({"total_tokens": 99}))
        self.assertEqual(tracker.snapshot(self.s)["total_tokens"], 123)
        hc.retire(self.s, self.s.lead())
        data = tracker.snapshot(self.s)
        self.assertEqual(data["total_tokens"], 123)
        self.assertIsNone(data["active_tokens"])
        self.assertEqual(data["sessions"], [])

    def test_active_long_lived_thread_has_newer_quota_than_recent_directories(self):
        path = self.attach(11)
        older = self.logs / "2020/01/01" / path.name
        older.parent.mkdir(parents=True)
        path.rename(older)
        self.files[11] = [older]
        with older.open("a") as out:
            out.write(event({"total_tokens": 0}))
            out.write(event(None, {"primary": {"used_percent": 8}}, "2026-12-29T11:30:00Z"))
        (self.logs / "rollout-foreign.jsonl").write_text(
            event({"total_tokens": 99}, {"primary": {"used_percent": 5}})
        )
        data = tracker.snapshot(self.s)
        self.assertEqual(data["quota"]["primary"]["used_percent"], 8)
        self.assertEqual(data["total_tokens"], 0)
        self.assertEqual(data["active_tokens"], 0)
        self.assertEqual(data["measured"], 1)

    def test_missing_ambiguous_wrong_header_and_symlink_are_not_counted(self):
        path = self.attach(11)
        header = path.read_text()
        path.write_text(header + event({"total_tokens": 900}))
        link = self.logs / "rollout-link.jsonl"
        link.symlink_to(path)
        for files in ([], [link], [path, link], [path.parent.parent / path.name]):
            self.files[11] = files
            self.assertIsNone(tracker.snapshot(self.s)["total_tokens"])
        self.files[11] = [path]
        for change in ({"cwd": "/other"}, {"source": "exec"}, {"id": "invalid"}):
            meta = json.loads(header)
            meta["payload"].update(change)
            path.write_text(json.dumps(meta) + "\n" + event({"total_tokens": 900}))
            self.assertIsNone(tracker.snapshot(self.s)["total_tokens"])
        path.write_text("[]\n")
        self.assertIsNone(tracker.snapshot(self.s)["total_tokens"])

    def test_unavailable_probe_and_quota_do_not_imply_zero(self):
        self.attach(11)
        with patch("ork.tracker.subprocess.run", side_effect=subprocess.TimeoutExpired("hc", 0.5)):
            data = tracker.snapshot(self.s)
        self.assertIsNone(data["quota"])
        self.assertIsNone(data["total_tokens"])
        self.assertEqual(data["measured"], 0)
        with patch("ork.tracker.shutil.which", return_value=None):
            self.assertEqual(tracker.snapshot(self.s), data)

    def test_same_thread_claimed_by_two_live_sessions_is_ambiguous(self):
        log = self.attach(11)
        self.attach(12, worker=True, previous_log=log)
        with log.open("a") as out:
            out.write(event({"total_tokens": 50}))
        data = tracker.snapshot(self.s)
        self.assertEqual(data["measured"], 0)
        self.assertIsNone(data["total_tokens"])

    def test_all_32_slots_and_coordinator_are_sampled(self):
        from ork import limits

        limits.configure(self.s, {"max_workers": 32})
        for i in range(33):
            log = self.attach(100 + i, worker=bool(i))
            with log.open("a") as out:
                out.write(event({"total_tokens": i + 1}))
        data = tracker.snapshot(self.s)
        self.assertEqual((data["measured"], data["active"]), (33, 33))
        self.assertEqual(data["total_tokens"], sum(range(1, 34)))
        self.assertEqual(len({a["display_name"] for a in data["sessions"]}), 33)
        self.assertEqual(len(self.batches), 1)
        self.assertEqual(limits.current(self.s)["available_workers"], 0)
        extra = self.s.create("r", "project", "extra", "Check")
        with self.assertRaisesRegex(ValueError, "32/32"):
            self.s.reserve(extra["id"], 1)

    def test_process_metrics_only_for_verified_unique_worker_pid(self):
        self.attach(14, worker=True)
        self.attach(15, worker=True)
        self.terminals["t15"]["foreground"]["pid"] = 999

        def probe(args, **kw):
            if args[0] == "ps":
                self.assertEqual(args[2], "14")
                return subprocess.CompletedProcess(
                    args, 0, stdout=" 14 1-02:03:04 120.3 4096 /bin/codex\n"
                )
            return self.run_probe(args, **kw)

        with patch("ork.tracker.subprocess.run", side_effect=probe):
            one, two = tracker.snapshot(self.s)["sessions"]
        self.assertEqual(one["duration_seconds"], 93784)
        self.assertEqual(one["cpu_percent"], 120.3)
        self.assertEqual(one["rss_bytes"], 4194304)
        self.assertEqual(one["task_count"], 1)
        self.assertIsNone(one["cost"])
        self.assertIsNone(two["cpu_percent"])
        self.assertIsNone(two["rss_bytes"])
        self.assertIsNone(two["duration_seconds"])
        self.assertEqual(two["task_count"], 1)

    def test_token_budgets_cover_known_unknown_and_released_workers(self):
        from ork import budgets

        leader = self.attach(11)
        worker = self.attach(12, worker=True)
        sid = self.s.one("SELECT id FROM sessions WHERE terminal='t12'")["id"]
        self.attach(13, worker=True)
        for path, count in ((leader, 9999), (worker, 80)):
            with path.open("a") as f:
                f.write(event({"total_tokens": count}))
        for scope, key in (("project", "project"), ("worker", sid), ("request", "r")):
            budgets.set_limit(self.s, scope, key, 100)

        def read():
            return {b["scope"]: b for b in tracker.snapshot(self.s)["budgets"]}

        first = read()
        self.assertEqual(first, read())
        for name, b in first.items():
            self.assertEqual((b["state"], b["tokens"]), ("warning", 80))
            self.assertEqual(b["unmeasured"], 0 if name == "worker" else 1)
        self.files.pop(12)
        self.assertEqual(read()["worker"]["unmeasured"], 1)
        self.assertEqual(read()["request"]["tokens"], 80)
        self.files[12] = [worker]
        with worker.open("a") as f:
            f.write(event({"total_tokens": 111}))
        self.assertEqual(read()["worker"]["state"], "reached")
        self.s.sql("UPDATE sessions SET active=0 WHERE id=?", (sid,))
        self.assertEqual(read()["project"]["tokens"], 111)
        self.assertEqual(read()["worker"]["unmeasured"], 0)
        budgets.remove(self.s, "project", "project")
        self.assertNotIn("project", read())

    def test_released_worker_keeps_last_missing_sample_warning(self):
        from ork import budgets

        log = self.attach(15, worker=True)
        with log.open("a") as f:
            f.write(event({"total_tokens": 22}))
        budgets.set_limit(self.s, "request", "r", 100)
        self.assertEqual(tracker.snapshot(self.s)["budgets"][0]["unmeasured"], 0)
        self.files.clear()
        tracker.snapshot(self.s)
        self.s.sql("UPDATE sessions SET active=0")
        b = tracker.snapshot(self.s)["budgets"][0]
        self.assertEqual((b["tokens"], b["unmeasured"]), (22, 1))

    def test_budget_unknown_and_zero_are_distinct(self):
        from ork import budgets

        budgets.set_limit(self.s, "request", "r", 500)
        self.assertIsNone(tracker.snapshot(self.s)["budgets"][0]["tokens"])
        log = self.attach(14, worker=True)
        self.assertEqual(tracker.snapshot(self.s)["budgets"][0]["unmeasured"], 1)
        with log.open("a") as f:
            f.write(event({"total_tokens": 0}))
        b = tracker.snapshot(self.s)["budgets"][0]
        self.assertEqual((b["tokens"], b["state"], b["unmeasured"]), (0, "ok", 0))
        with self.assertRaises(ValueError):
            budgets.set_limit(self.s, "worker", "wrong", 42)
        with self.assertRaises(ValueError):
            budgets.set_limit(self.s, "request", "r", 0)
