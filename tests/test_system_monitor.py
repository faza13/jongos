import ctypes
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import mock_open, patch

from ork.system_monitor import cpu_percent, cpu_ticks, disk_info


class HostMeasurements(unittest.TestCase):
    @patch("sys.platform", "darwin")
    def test_mach_counts_all_busy_states_and_releases_port_even_on_error(self):
        def statistics(host, flavor, ticks, count):
            self.assertEqual((host, flavor), (10, 3))
            ticks[:] = (18, 7, 70, 5)
            return 0

        with (
            patch("ctypes.CDLL") as load,
            patch.object(ctypes.c_uint, "in_dll", return_value=42),
        ):
            lib = load.return_value
            lib.mach_host_self.return_value = 10
            lib.host_statistics.side_effect = statistics
            self.assertEqual(cpu_ticks(), (30, 100))
            lib.mach_port_deallocate.assert_called_once_with(42, 10)
            lib.host_statistics.side_effect = None
            lib.host_statistics.return_value = 1
            self.assertIsNone(cpu_ticks())
            self.assertEqual(lib.mach_port_deallocate.call_count, 2)
            load.side_effect = OSError
            self.assertIsNone(cpu_ticks())

    @patch("sys.platform", "linux")
    def test_aggregate_ignores_guest_and_per_core_rows(self):
        data = b"cpu  17 5 6 55 15 1 1 0 3 2\ncpu0 10 10 10 10\n"
        with patch.object(Path, "open", mock_open(read_data=data)):
            self.assertEqual(cpu_ticks(), (30, 100))

    @patch("sys.platform", "linux")
    def test_missing_or_invalid_proc_data(self):
        for data in (b"", b"cpu 1 1", b"cpu 1 2 x 4", b"cpu -1 2 3 4", b"cpu0 1 2 3 4"):
            with patch.object(Path, "open", mock_open(read_data=data)):
                self.assertIsNone(cpu_ticks())
        with patch.object(Path, "open", side_effect=PermissionError):
            self.assertIsNone(cpu_ticks())

    @patch("sys.platform", "unsupported")
    def test_unsupported_platform(self):
        self.assertIsNone(cpu_ticks())

    def test_cpu_percent_uses_elapsed_ticks(self):
        self.assertEqual(cpu_percent([30, 100], (39, 110)), 90.0)
        self.assertEqual(cpu_percent((30, 100), (30, 110)), 0.0)
        self.assertEqual(cpu_percent((30, 100), (40, 110)), 100.0)
        self.assertEqual(cpu_percent((30, 100), (31, 103)), 33.3)

    def test_missing_unchanged_reset_and_corrupt_counters(self):
        for sample in (None, (30, 100), (29, 120), (45, 110), (10, 30), (10, "x"), [1]):
            self.assertIsNone(cpu_percent((30, 100), sample))
        self.assertIsNone(cpu_percent(None, (30, 100)))

    @patch("shutil.disk_usage")
    def test_available_space_at_ork_home_excludes_reserved_capacity(self, usage):
        path = Path("/example/ork")
        usage.return_value = SimpleNamespace(total=1000, used=800, free=80)
        self.assertEqual(
            disk_info(path), {"total_bytes": 1000, "free_bytes": 80, "used_percent": 92.0}
        )
        usage.assert_called_once_with(path)
        usage.return_value = SimpleNamespace(total=0, free=0)
        self.assertIsNone(disk_info(path))
        usage.side_effect = OSError
        self.assertIsNone(disk_info(path))
