import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from ork import cli, hc, maintenance, mcp
from ork.store import Store


def manifest(root):
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.relative_to(root)}\n"
            for file in sorted(root.rglob("*"))
            if file.is_file() and file.name != "SHA256SUMS"
        )
    )


class Maintenance(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(Path, "home", return_value=home))
        self.s = Store(home / ".local/share/ork")
        self.addCleanup(self.s.close)
        self.source = home / "source"
        self.enterContext(patch.object(hc, "ROOT", self.source))
        for name in ("install.py", "docs/riwayat-pengembangan.md", "bin/ork.py"):
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("original")
        manifest(self.source)
        command = shlex.join([sys.executable, "-I", str(self.source / "bin/ork.py")])
        self.launcher = home / ".local/bin/ork"
        self.launcher.parent.mkdir()
        self.launcher.write_text(f'exec {command} "$@"\n')
        digest = hashlib.sha256(self.launcher.read_bytes()).hexdigest()
        (self.s.home / "installation.json").write_text(json.dumps({str(self.launcher): digest}))
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.s.home, "")
        self.sid = lead["id"]
        self.terminal = {
            "labels": {"ork": self.s.instance, "ork.session": self.sid},
            "address": "t1",
            "cwd": lead["root"],
            "pid": 4,
            "created_ms": 12,
            "state": "live",
            "status": {"app": "codex", "state": "working"},
            "foreground": {"name": "codex", "pid": 4, "cwd": lead["root"]},
        }
        hc.attach(self.s, lead, self.terminal)
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (self.sid,))
        self.enterContext(patch.dict(os.environ, HC_TERMINAL_ID="t1"))
        self.core = self.enterContext(patch("ork.hc.call", return_value=self.terminal))
        self.tools = mcp.tools(self.s, self.sid)
        self.tool = self.tools["ork_maintenance"][1]

    def control(self, action):
        with patch.dict(os.environ, HC_TERMINAL_ID=""):
            return cli.handle(self.s, Namespace(cmd="maintenance", action=action))

    def test_operator_grant_is_local_revocable_and_visible_without_restarting(self):
        self.assertFalse(self.control("status")["enabled"])
        with self.assertRaises(ValueError):
            self.tool("prepare")
        with self.assertRaisesRegex(ValueError, "terminal kontrol"):
            cli.handle(self.s, Namespace(cmd="maintenance", action="enable"))
        self.assertTrue(self.control("enable")["enabled"])
        self.assertTrue(self.tools["status"][1]()["maintenance"]["enabled"])
        with patch("ork.hc.terminals", return_value=[self.terminal]):
            state = cli.handle(self.s, Namespace(cmd="maintenance", action="diagnose"))
            self.assertEqual(state["sessions"][0]["action"], "keep")
            self.assertEqual(self.tool("repair")["retired"], [])
        self.assertEqual({c.args[0] for c in self.core.call_args_list}, {"get"})
        with patch.dict(os.environ, HC_TERMINAL_ID="t2"), self.assertRaises(ValueError):
            self.tool("prepare")
        with patch.dict(self.terminal, pid=99), self.assertRaises(ValueError):
            self.tool("install")
        with self.assertRaises(ValueError):
            self.tool("enable")
        self.control("disable")
        with self.assertRaises(ValueError):
            self.tool("repair")
        self.launcher.write_text("different")
        with self.assertRaises(ValueError):
            self.control("enable")

    def test_invalid_registry_disables_permission_without_breaking_mcp_status(self):
        self.control("enable")
        (self.s.home / "installation.json").write_text("{")
        self.assertFalse(self.tools["status"][1]()["maintenance"]["enabled"])
        with self.assertRaises(ValueError):
            self.tool("prepare")

    def test_incomplete_draft_is_recoverable_and_cannot_change_installer(self):
        root = self.prepare()
        root.rename(root.with_suffix(".old"))
        second = Path(self.tool("prepare")["checkout"])
        self.assertNotEqual(second, root)
        (second / "install.py").write_text("replacement")
        manifest(second)
        with self.assertRaisesRegex(ValueError, "operator"):
            self.tool("install")

    def prepare(self):
        self.control("enable")
        draft = self.tool("prepare")
        self.assertEqual(draft, self.tool("prepare"))
        checkout = Path(draft["checkout"])
        for name in ("bin/ork.py", "docs/riwayat-pengembangan.md"):
            (checkout / name).write_text("revision")
        manifest(checkout)
        return checkout

    def test_tests_run_on_exact_separate_package_and_only_once_per_install(self):
        checkout = self.prepare()
        (checkout / "local.txt").write_text("unlisted")

        def check(root):
            self.assertNotIn(root, [self.source, checkout])
            self.assertEqual((root / "bin/ork.py").read_text(), "revision")
            self.assertEqual((self.source / "bin/ork.py").read_text(), "original")
            self.assertFalse((root / "local.txt").exists())
            return ["unittest", "panel", "herdr-app", "SHA256SUMS"]

        with (
            patch("ork.maintenance.run_checks", side_effect=check),
            patch("ork.maintenance.subprocess.run") as install,
        ):
            self.assertTrue(self.tool("install")["installed"])
            install.assert_called_once()
            self.assertEqual(install.call_args.kwargs["cwd"], self.source)
            self.assertEqual((self.source / "bin/ork.py").read_text(), "revision")
            self.assertFalse((self.source / "local.txt").exists())
            with self.assertRaises(ValueError):
                self.tool("install")

    def test_guarded_on_failure_drift_and_revocation(self):
        checkout = self.prepare()

        def drift(_):
            (checkout / "bin/ork.py").write_text("untested")
            manifest(checkout)

        for error in (ValueError("failed"), drift, lambda _: self.control("disable")):
            with (
                patch("ork.maintenance.run_checks", side_effect=error),
                patch("ork.maintenance.subprocess.run") as install,
            ):
                with self.assertRaises(ValueError):
                    self.tool("install")
                install.assert_not_called()
                self.assertEqual((self.source / "bin/ork.py").read_text(), "original")

    def test_rejects_traversal_unverified_changes_and_symlinks(self):
        root = self.prepare()
        (root / "bin/ork.py").write_text("unverified")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            self.tool("install")
        (root / "bin/ork.py").unlink()
        (root / "bin/ork.py").symlink_to(self.source / "bin/ork.py")
        with self.assertRaisesRegex(ValueError, "tautan"):
            self.tool("install")
        (root / "SHA256SUMS").write_text("0" * 64 + "  ../secret\n")
        with self.assertRaisesRegex(ValueError, "Jalur"):
            self.tool("install")

    def test_failed_installer_restores_source(self):
        self.prepare()
        before = maintenance._package(self.source)
        with (
            patch("ork.maintenance.run_checks", return_value=["passed"]),
            patch(
                "ork.maintenance.subprocess.run",
                side_effect=subprocess.CalledProcessError(1, "installer"),
            ),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            self.tool("install")
        self.assertEqual(maintenance._package(self.source), before)
