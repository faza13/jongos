import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ork.maintenance_checks import run_checks


class MaintenanceChecks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.run = self.enterContext(patch("ork.maintenance_checks.subprocess.run"))
        self.outputs = [
            "test_ok ... ok\n-----\nRan 1 test in 0.002s\n\nOK\n",
            "# tests 2\n# pass 2\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n",
            "check passed: herdr/mods/ork-codex\n",
            "README.md: OK\nork/hc.py: OK\n",
        ]

    def results(self):
        return [subprocess.CompletedProcess([], 0, text) for text in self.outputs]

    def test_fixed_checks_in_isolated_home(self):
        self.run.side_effect = self.results()
        with patch.dict(os.environ, HC_TERMINAL_ID="t7", HC_SOCKET="live", ORK_HOME="/live"):
            self.assertEqual(
                run_checks(self.root), ["unittest", "panel", "herdr-app", "SHA256SUMS"]
            )
        self.assertEqual(
            [call.args[0] for call in self.run.call_args_list],
            [
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
                ["node", "--test", "tests/panel.mjs"],
                ["herdr-app", "check", "herdr/mods/ork-codex"],
                ["shasum", "-a", "256", "-c", "SHA256SUMS"],
            ],
        )
        for call in self.run.call_args_list:
            self.assertEqual(call.kwargs["cwd"], self.root)
            self.assertGreater(call.kwargs["timeout"], 0)
            self.assertEqual(call.kwargs["stdin"], subprocess.DEVNULL)
            env = call.kwargs["env"]
            self.assertTrue({"HC_TERMINAL_ID", "HC_SOCKET", "ORK_HOME"}.isdisjoint(env))
            self.assertFalse(Path(env["HOME"]).exists())
            self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")

    def test_node_spec_reporter(self):
        self.outputs[1] = self.outputs[1].replace("#", "ℹ")
        self.run.side_effect = self.results()
        self.assertEqual(len(run_checks(self.root)), 4)

    def test_failure_stops_before_next_step_without_leaking_logs(self):
        for index, name in enumerate(("unittest", "panel", "herdr-app", "SHA256SUMS")):
            for failure in (
                subprocess.CompletedProcess([], 1, "secret"),
                subprocess.TimeoutExpired("secret", 30),
                FileNotFoundError("secret"),
            ):
                with self.subTest(step=name, result=failure):
                    self.run.reset_mock()
                    self.run.side_effect = [*self.results()[:index], failure]
                    with self.assertRaisesRegex(ValueError, name) as caught:
                        run_checks(self.root)
                    self.assertNotIn("secret", str(caught.exception))
                    self.assertEqual(self.run.call_count, index + 1)

    def test_zero_exit_is_insufficient_without_complete_success(self):
        python, node, _, hashes = self.outputs
        for index, text in (
            (0, python.replace("1 test", "0 tests")),
            (0, python.replace("OK", "OK (skipped=1)")),
            (0, python.replace("OK", "FAILED (failures=1)")),
            (1, node.replace("2", "0")),
            (1, node.replace("pass 2", "pass 1")),
            (1, node.replace("skipped 0", "skipped 1")),
            (1, node.replace("todo 0", "todo 1")),
            (1, node.replace("fail 0", "fail 1")),
            (1, node.replace("cancelled 0", "cancelled 1")),
            (1, node + "# tests 2\n"),
            (2, ""),
            (3, ""),
            (3, hashes + "WARNING: improperly formatted lines\n"),
        ):
            with self.subTest(step=index, output=text):
                results = self.results()
                results[index].stdout = text
                self.run.side_effect = results
                with self.assertRaises(ValueError):
                    run_checks(self.root)
