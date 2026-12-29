import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ork import cli, jobs, notifications, scheduler
from ork.store import Store
from tests.test_store import Base


class Desktop(Base):
    def setUp(self):
        super().setUp()
        self.native = self.enterContext(patch.object(notifications, "_native"))
        self.enterContext(patch.object(notifications, "_build"))
        self.enterContext(patch.object(notifications.sys, "platform", "darwin"))
        self.enterContext(patch.object(Path, "home", return_value=self.home.parent))
        launcher = self.home.parent / ".local/bin/ork"
        launcher.parent.mkdir(parents=True)
        launcher.touch()

    def command(self, action, token=None):
        return notifications.handle(self.s, SimpleNamespace(action=action, token=token))

    def cli(self, *args):
        output = StringIO()
        with (
            patch.object(sys, "argv", ["ork", "--home", str(self.home), *args]),
            redirect_stdout(output),
        ):
            cli.main()
        return json.loads(output.getvalue())

    def enable(self):
        self.assertTrue(self.command("enable")["enabled"])
        self.native.assert_called_with(self.s, "enable")
        self.native.reset_mock()

    def batch(self):
        self.native.assert_called_once()
        self.assertEqual(self.native.call_args.args[1], "send")
        return json.loads(self.native.call_args.args[2])

    def event(self, state, key="api"):
        tid = self.task(key)["id"]
        with self.s.tx():
            self.s.change(tid, state, "internal details")
        return tid

    def decision(self, key):
        tid = self.task(key)["id"]
        agent = jobs.Agent(self.s, self.s.reserve(tid, 1)["id"])
        agent.ack(1)
        choice = agent.request_decision("private question", ["yes", "no"], "no")
        return tid, choice

    def test_opt_in_no_history_or_replay_on_restart(self):
        self.event("done")
        notifications.poll(self.s)
        self.native.assert_not_called()
        self.enable()
        done = self.event("done", "second")
        failed = self.event("failed", "third")
        blocked = self.event("blocked", "fourth")
        ask, _ = self.decision("fifth")
        self.event("cancelled", "sixth")
        revision = self.s.revision()
        marker = self.s.notify / "revision"
        baseline = marker.stat().st_mtime_ns
        notifications.poll(self.s)
        another = Store(self.home)
        self.addCleanup(another.close)
        notifications.poll(another)
        self.assertEqual(self.s.revision(), revision)
        self.assertEqual(marker.stat().st_mtime_ns, baseline)
        items = self.batch()
        self.assertEqual(
            [i["body"] for i in items], [f"api · {t}" for t in (done, failed, blocked, ask)]
        )
        self.assertEqual(
            [i["title"] for i in items],
            [
                "Ork · Tugas selesai",
                "Ork · Tugas gagal",
                "Ork · Tugas terhambat",
                "Ork · Perlu keputusan",
            ],
        )
        self.assertNotIn("private question", str(items))
        self.assertNotIn("internal details", str(items))
        self.assertNotIn("Read states", str(items))

    def test_review_failed_checks_and_queue_errors_but_not_answered_questions(self):
        self.enable()
        tid = self.task()["id"]
        session = self.s.reserve(tid, 1)
        agent = jobs.Agent(self.s, session["id"])
        agent.ack(1)
        agent.submit_report(
            "report",
            "ISSUES",
            "Pemeriksaan gagal",
            session["base_sha"],
            [],
            [{"name": "unit", "result": "FAIL"}, {"name": "format", "result": "PASS"}],
            [],
            [],
        )
        second = self.task("second")
        stale = self.task("stale")
        with self.s.tx():
            for task in (second, stale):
                scheduler.enqueue(self.s, task["id"], task["revision"], 50)
        for task in (second, stale):
            scheduler._failed(self.s, self.s.task(task["id"]), "Kendala")
        scheduler.schedule(self.s, stale["id"], self.s.task(stale["id"])["revision"], pause=True)
        _, choice = self.decision("third")
        jobs.answer(self.s, choice["id"], 1, "1")
        notifications.poll(self.s)
        self.assertEqual(
            [i["title"] for i in self.batch()],
            ["Ork · Pemeriksaan tugas gagal", "Ork · Kendala peluncuran tugas"],
        )

    def test_concurrent_claim(self):
        self.enable()
        self.event("blocked")
        self.event("blocked")

        def sample(_):
            other = Store(self.home)
            try:
                notifications.poll(other)
            finally:
                other.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(sample, range(4)))
        self.assertEqual(len(self.batch()), 1)

    def test_cli_host_privacy_and_click_outside_dashboard_page_through_ack(self):
        self.assertTrue(self.cli("notifications", "enable")["enabled"])
        self.native.reset_mock()
        tid = self.event("done")
        with self.s.tx():
            for i in range(250):
                self.task(f"later-{i}")
        with patch("ork.system_monitor.cpu_ticks", return_value=None):
            reading = self.cli("monitor")
        self.assertTrue({"disk", "cpu_percent", "alerts", "limits"} <= reading.keys())
        self.assertFalse({"tasks", "notifications", "notification_target"} & reading.keys())
        self.assertNotIn(tid, str(reading))
        token = self.batch()[0]["token"]
        self.assertNotIn(token, str(reading))

        def ids(snapshot):
            return {task["id"] for task in snapshot["tasks"]}

        normal = self.cli("dashboard", "--json")
        self.assertTrue(normal["notifications"]["enabled"])
        self.assertEqual(len(ids(normal)), 250)
        self.assertNotIn(tid, ids(normal))
        with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            click = self.cli("notifications", "open", token)
        clicked = self.cli("dashboard", "--json", "--detail", "old")
        self.assertEqual(clicked["notification_target"], click)
        self.assertEqual(ids(clicked), ids(normal) | {tid})
        self.assertTrue(self.cli("notifications", "ack", click["token"])["acknowledged"])
        selected = self.cli("dashboard", "--json", "--detail", tid)
        self.assertIsNone(selected["notification_target"])
        self.assertEqual(ids(selected), ids(clicked))
        self.assertFalse(self.cli("notifications", "disable")["enabled"])

    def test_click_lookup_uses_home_and_only_navigates_stale_ack_cannot_clear_newer_click(self):
        self.enable()
        one = self.event("done")
        two, choice = self.decision("second")
        notifications.poll(self.s)
        a, b = self.batch()
        with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            other = Store(self.home.parent / "other")
            self.addCleanup(other.close)
            with self.assertRaises(ValueError):
                notifications._open(other, a["token"])
            with self.assertRaises(ValueError):
                self.command("open", "invalid")
            run.assert_not_called()
            first = self.command("open", a["token"])
            self.assertEqual(first["task_id"], one)
            self.assertEqual(
                run.call_args.args[0], ["herdr-app", "do", "layout.show", "--id", "ork-codex"]
            )
            second = self.command("open", b["token"])
            self.assertEqual(second["task_id"], two)
            self.assertEqual(notifications.target(self.s), second)
            self.assertFalse(self.command("ack", first["token"])["acknowledged"])
            self.assertEqual(notifications.target(self.s), second)
            self.assertTrue(self.command("ack", second["token"])["acknowledged"])
            self.assertIsNone(notifications.target(self.s))
            self.assertEqual(
                self.s.one("SELECT status FROM decisions WHERE id=?", choice["id"])["status"],
                "open",
            )
            self.command("disable")
            self.enable()
            with self.assertRaises(ValueError):
                self.command("open", a["token"])

    def test_failed_delivery_preserves_monitor_and_will_not_repeat(self):
        self.enable()
        self.event("failed")
        self.native.side_effect = subprocess.TimeoutExpired("open", 10)
        notifications.poll(self.s)
        notifications.poll(self.s)
        self.assertEqual(self.native.call_count, 1)
        self.assertTrue(self.command("status")["last_error"])
        self.native.side_effect = None
        self.event("done", "fixed")
        notifications.poll(self.s)
        self.assertIsNone(self.command("status")["last_error"])

    def test_denied_permission_and_unsupported_platform_leave_feature_disabled(self):
        self.native.side_effect = ValueError("izin")
        with self.assertRaisesRegex(ValueError, "izin"):
            self.command("enable")
        self.assertFalse(self.command("status")["enabled"])
        with (
            patch.object(notifications.sys, "platform", "linux"),
            self.assertRaisesRegex(ValueError, "macOS"),
        ):
            self.command("enable")
        self.assertFalse(self.command("status")["enabled"])
