import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from ork import cli, hc, limits, monitor
from ork.store import Store
from tests.test_store import Base


class MonitorMaintenance(Base):
    def setUp(self):
        super().setUp()
        worker = self.s.reserve(self.task()["id"], 1)
        self.ended = {
            "address": "t2",
            "pid": 42,
            "created_ms": 1234,
            "cwd": worker["root"],
            "labels": {"ork": self.s.instance, "ork.session": worker["id"]},
            "state": "finished",
        }
        hc.attach(self.s, worker, self.ended)
        self.s.change(worker["task_id"], "done", "Selesai")
        self.enterContext(patch("ork.notifications.poll"))
        self.enterContext(patch("ork.system_monitor.cpu_ticks", return_value=None))
        self.enterContext(patch("ork.system_monitor.disk_info", return_value=None))
        self.core = self.enterContext(patch("ork.hc.call"))
        self.drain = self.enterContext(patch("ork.scheduler.drain"))

    def read(self, reap=False):
        return cli.handle(self.s, Namespace(cmd="monitor", reap_finished=reap))["limits"]

    def test_control_poll_reaps_once_and_reports_updated_capacity(self):
        with patch.dict(os.environ, HC_TERMINAL_ID=""):
            before = self.read()
            self.assertEqual(before["active_workers"], 1)
            self.core.assert_not_called()
            self.drain.assert_not_called()
            self.core.side_effect = [{"terminals": [self.ended]}, self.ended]
            after = self.read(reap=True)
            self.assertEqual(after["active_workers"], 0)
            self.assertEqual(after["available_workers"], before["available_workers"] + 1)
            self.assertEqual(self.read(reap=True), after)
            self.drain.assert_called_once_with(self.s)

    def test_agent_may_read_monitor_but_cannot_reap(self):
        with patch.dict(os.environ, HC_TERMINAL_ID="t2"):
            with self.assertRaisesRegex(ValueError, "terminal kontrol"):
                self.read(reap=True)
            self.assertEqual(self.read()["active_workers"], 1)
        self.core.assert_not_called()
        self.drain.assert_not_called()


class Monitor(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.s = Store(root / "data")
        self.addCleanup(self.s.close)
        self.clock = self.enterContext(patch("ork.monitor.time.time", return_value=1000))
        self.enterContext(patch("ork.monitor.time.sleep"))
        self.disk = self.enterContext(patch("ork.system_monitor.disk_info", return_value=None))
        self.ticks = self.enterContext(patch("ork.system_monitor.cpu_ticks", return_value=None))

    def sample(self, ticks, seconds=10):
        self.clock.return_value += seconds
        self.ticks.side_effect = None
        self.ticks.return_value = ticks
        return monitor.sample(self.s)

    def test_host_alerts_without_task_events_or_watcher_feedback(self):
        revision = self.s.revision()
        marker = self.s.notify / "revision"
        baseline = marker.stat().st_mtime_ns
        self.disk.return_value = {"used_percent": 90.0, "free_bytes": 10, "total_bytes": 100}
        self.ticks.side_effect = [(0, 0), (99, 100)]
        first = monitor.sample(self.s)
        self.assertEqual(first["alerts"], ["disk"])
        self.disk.assert_called_with(self.s.home)
        self.assertEqual(self.sample((193, 200))["alerts"], ["disk"])
        hot = self.sample((283, 300))
        self.assertEqual(hot["alerts"], ["disk", "cpu"])
        self.assertEqual(hot["cpu_high_seconds"], 20)
        self.assertEqual(self.sample((290, 315), 0.1)["alerts"], ["disk", "cpu"])
        self.disk.return_value["used_percent"] = 89.9
        self.assertEqual(self.sample((303, 400))["alerts"], [])
        self.assertEqual(self.s.revision(), revision)
        self.assertEqual(marker.stat().st_mtime_ns, baseline)

    def test_gaps_unavailable_data_and_threshold_changes(self):
        first = self.sample(None)
        self.assertIsNone(first["cpu_percent"])
        self.assertIsNone(first["disk"])
        self.assertEqual(first["alerts"], [])
        self.sample((10, 20))
        self.assertEqual(self.sample((105, 120))["alerts"], [])
        self.assertEqual(self.sample((200, 220), 50)["alerts"], [])
        self.sample((295, 320))
        limits.configure(self.s, {"cpu_percent": 75, "disk_percent": 80})
        self.disk.return_value = {"used_percent": 82.0}
        self.assertEqual(self.sample((390, 420))["alerts"], ["disk"])
        self.sample((470, 520))
        self.assertEqual(self.sample((550, 620))["alerts"], ["disk", "cpu"])
        self.assertEqual(self.sample(None)["alerts"], ["disk"])

    def test_short_reading_after_failed_probe_does_not_count_as_sustained_load(self):
        self.sample(None)
        self.clock.return_value += 20
        self.ticks.side_effect = [(100, 200), (200, 300)]
        result = monitor.sample(self.s)
        self.assertEqual(result["cpu_percent"], 100)
        self.assertEqual(result["cpu_high_seconds"], 0)
        self.assertEqual(result["alerts"], [])
