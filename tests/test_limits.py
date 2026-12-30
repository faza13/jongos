import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, limits
from ork.store import Store
from tests.test_store import Base


class WorkerLimits(Base):
    def test_default_and_new_limit_across_open_connections(self):
        peer = Store(self.home)
        self.addCleanup(peer.close)
        self.assertEqual(limits.current(peer)["max_workers"], 4)
        with patch("ork.hc.launch", side_effect=lambda _, a: a):
            hc.start(self.s, self.home, "")
        limits.configure(self.s, {"max_workers": 10})
        names = [peer.reserve(self.task(str(i))["id"], 1)["display_name"] for i in range(10)]
        self.assertEqual(len(set(names)), 10)
        self.assertEqual(dashboard.status(self.s)["limits"]["active_workers"], 10)
        self.assertEqual(limits.current(peer)["available_workers"], 0)
        with self.assertRaisesRegex(ValueError, "10/10"):
            peer.reserve(self.task("extra")["id"], 1)

    def test_lowering_preserves_active_and_queued_work_and_blocks_legacy_insert(self):
        a, b, c = [self.task(key)["id"] for key in ("a", "b", "c")]
        first, second = [self.s.reserve(key, 1) for key in (a, b)]
        saved = limits.configure(self.s, {"max_workers": 1})
        self.assertEqual((saved["active_workers"], saved["available_workers"]), (2, 0))
        self.assertEqual(first, self.s.binding(first["id"]))
        self.assertEqual(second, self.s.binding(second["id"]))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "penuh"):
            self.s.sql("INSERT INTO sessions(id,task_id,root) VALUES('legacy',?,'root')", (c,))
        with self.assertRaisesRegex(ValueError, "2/1"):
            self.s.reserve(c, 1)
        self.assertEqual(self.s.task(c)["state"], "queued")
        for active in (first, second):
            hc.retire(self.s, active)
        self.assertEqual(self.s.reserve(c, 1)["task_id"], c)

    def test_concurrent_dispatch_only_one_slot(self):
        limits.configure(self.s, {"max_workers": 1})
        tasks = [self.task(str(i))["id"] for i in range(3)]

        def attempt(task):
            s = Store(self.home)
            try:
                return s.reserve(task, 1)["id"]
            except ValueError as error:
                self.assertIn("penuh", str(error))
                return None
            finally:
                s.close()

        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(attempt, tasks)), 1)

    def test_invalid_or_stale_settings_are_atomic(self):
        initial = limits.current(self.s)
        for key, value in (
            ("max_workers", 0),
            ("max_workers", 33),
            ("cpu_percent", True),
            ("disk_percent", 101),
            ("cpu_percent", -1),
            ("cpu_percent", 3.5),
            ("auto_release", 1),
            ("auto_release", "on"),
        ):
            with self.assertRaises(ValueError):
                limits.configure(self.s, {"max_workers": 2, key: value})
            self.assertEqual(limits.current(self.s), initial)
        configured = limits.configure(self.s, {"disk_percent": 96}, expected_version=0)
        with self.assertRaisesRegex(ValueError, "berubah"):
            limits.configure(self.s, {"max_workers": 2}, expected_version=0)
        self.assertEqual(limits.current(self.s), configured)
        self.assertEqual(configured["version"], 1)
        self.assertEqual(configured["disk_percent"], 96)

    def test_cli_persistence_and_per_home_settings(self):
        script = Path(__file__).resolve().parents[1] / "bin/ork.py"

        def cli(*args, terminal=""):
            return subprocess.run(
                [sys.executable, "-IB", script, "--home", self.home, "limits", *args],
                check=False,
                capture_output=True,
                text=True,
                env=dict(os.environ, HC_TERMINAL_ID=terminal),
            )

        result = cli("--max-workers", "6", "--disk-percent", "92", "--cpu-percent", "88")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(cli().stdout), limits.current(self.s))
        other = Store(self.home.parent / "other")
        self.addCleanup(other.close)
        self.assertEqual(limits.current(other)["max_workers"], 4)
        self.assertEqual(limits.current(self.s)["max_workers"], 6)
        self.assertIs(limits.current(self.s)["auto_release"], False)
        saved = json.loads(cli("--auto-release", "on").stdout)
        self.assertIs(saved["auto_release"], True)
        self.assertIs(dashboard.status(self.s)["limits"]["auto_release"], True)
        self.assertIs(limits.current(other)["auto_release"], False)
        self.assertNotEqual(cli("--auto-release", "yes").returncode, 0)
        self.assertNotEqual(cli("--auto-release", "off", "--expected-version", "0").returncode, 0)
        self.assertEqual(json.loads(cli("--auto-release", "on").stdout), saved)
        self.assertNotEqual(cli("--max-workers", "0").returncode, 0)
        self.s.reserve(self.task()["id"], 1)
        self.s.sql("UPDATE sessions SET terminal='t5'")
        self.assertNotEqual(cli("--max-workers", "7", terminal="t5").returncode, 0)
        self.assertNotEqual(cli("--auto-release", "off", terminal="t5").returncode, 0)
        self.assertIs(limits.current(self.s)["auto_release"], True)
        self.assertIs(json.loads(cli("--auto-release", "off").stdout)["auto_release"], False)
        self.assertEqual(json.loads(cli(terminal="t5").stdout)["max_workers"], 6)
