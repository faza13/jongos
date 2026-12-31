"""Playwright MCP launcher contracts. These tests never open a personal Chrome profile."""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ork import browser_mcp as pw
from ork import hc


class BrowserMCP(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "folder with spaces"
        self.enterContext(patch.object(pw, "ROOT", root / "installed"))
        self.enterContext(patch.object(pw, "MAC_CHROME", root / "chrome"))
        self.store = SimpleNamespace(home=root / "ork")
        self.config = {
            "installed": True,
            "version": pw.VERSION,
            "node": sys.executable,
            "profile": "",
        }

    def servers(self, sid):
        with patch.object(hc, "BROWSERS", self.config):
            args = hc.flags(self.store, {"id": sid})
        self.assertEqual(args[:3], ["--no-daemon", "--disable", "multi_agent"])
        self.assertEqual(args[3::2], ["-c"] * 3)
        return tomllib.loads("\n".join(args[4::2]))["mcp_servers"]

    def test_two_workers_keep_separate_output_and_isolated_browser_state(self):
        for sid in ("a123", "a456"):
            servers = self.servers(sid)
            self.assertEqual(set(servers), {"ork", "ork_browser", "ork_chrome"})
            self.assertEqual(servers["ork"]["args"][-2:], ["mcp", sid])
            for name in ("ork_browser", "ork_chrome"):
                server = servers[name]
                self.assertEqual(server["command"], sys.executable)
                args = server["args"]
                self.assertEqual(Path(args[0]), pw.ROOT / pw.VERSION / pw.ENTRY)
                out = Path(args[args.index("--output-dir") + 1])
                self.assertEqual(out, self.store.home / "playwright" / sid / name)
                self.assertNotIn("--user-data-dir", args)
                self.assertNotIn("--storage-state", args)
                self.assertNotIn("--cdp-endpoint", args)
                self.assertEqual(args[args.index("--browser") + 1], "chrome")
                self.assertEqual("--isolated" in args, name == "ork_browser")
                self.assertEqual("--headless" in args, name == "ork_browser")
                self.assertEqual("--extension" in args, name == "ork_chrome")
                self.assertNotIn("--profile-dir-name", args)
            args = servers["ork_chrome"]["args"]
            self.assertEqual(args[args.index("--session-name") + 1], "Ork " + sid)
        with self.assertRaises(ValueError):
            self.servers("../other")

    def test_profile_applies_only_to_extension_and_marks_old_sessions_for_refresh(self):
        original = pw.runtime(self.config)
        self.config["profile"] = "Profile 1"
        self.assertNotEqual(original, pw.runtime(self.config))
        servers = self.servers("a123")
        self.assertNotIn("--profile-dir-name", servers["ork_browser"]["args"])
        args = servers["ork_chrome"]["args"]
        self.assertEqual(args[args.index("--profile-dir-name") + 1], "Profile 1")

    def simulate_install(self, profile=None, *, versions=None):
        def pnpm_install(args, *, cwd, **kwargs):
            self.assertEqual(args[:2], ["/bin/pnpm", "install"])
            self.assertIn("--frozen-lockfile", args)
            self.assertIn("--ignore-scripts", args)
            self.assertIn("--config.engine-strict=true", args)
            self.assertIn("--ignore-workspace", args)
            manifest = json.loads((cwd / "package.json").read_text())
            self.assertEqual(manifest["dependencies"]["@playwright/mcp"], pw.VERSION)
            lock = (cwd / "pnpm-lock.yaml").read_text()
            self.assertEqual(lock, (pw.PACKAGE / "pnpm-lock.yaml").read_text())
            self.assertIn(f"@playwright/mcp@{pw.VERSION}", lock)
            self.assertIn("integrity: sha512-", lock)
            (cwd / pw.ENTRY).parent.mkdir(parents=True)
            (cwd / pw.ENTRY).touch()

        commands = {"node": sys.executable, "pnpm": "/bin/pnpm"}
        with (
            patch.object(pw.shutil, "which", side_effect=commands.get),
            patch.object(pw.subprocess, "run", side_effect=pnpm_install) as pnpm,
            patch.object(
                pw.subprocess,
                "check_output",
                return_value="Version " + pw.VERSION,
                side_effect=versions,
            ),
        ):
            pw.install(profile)
            return pnpm.call_count

    def test_missing_pnpm_stops_before_writing_even_with_npm_available(self):
        commands = {"node": sys.executable, "npm": "/bin/npm"}
        with (
            patch.object(pw.shutil, "which", side_effect=commands.get),
            self.assertRaisesRegex(ValueError, "pnpm"),
        ):
            pw.install()
        self.assertFalse(pw.ROOT.exists())

    def test_migrate_npm_once_and_reinstall_when_lockfile_changes(self):
        self.simulate_install("Profile 1")
        dest = pw.ROOT / pw.VERSION
        lock = dest / "pnpm-lock.yaml"
        lock.rename(dest / "package-lock.json")
        self.assertEqual(self.simulate_install(), 1)
        self.assertFalse((dest / "package-lock.json").exists())
        self.assertEqual(pw.diagnostics()["profile"], "Profile 1")
        self.assertEqual(self.simulate_install(), 0)
        lock.write_text("stale")
        self.assertEqual(self.simulate_install(), 1)
        self.assertEqual(lock.read_bytes(), (pw.PACKAGE / lock.name).read_bytes())

    def test_install_is_optional_repeatable_and_preserves_profile(self):
        self.assertEqual(pw.runtime(pw.diagnostics()), "worker-tools-v9")
        self.assertEqual(self.simulate_install("Profile 1"), 1)
        settings = pw.ROOT / pw.VERSION / pw.SETTINGS
        settings.write_text(json.dumps({"node": "/removed/node", "profile": "Profile 1"}))
        self.assertFalse(pw.diagnostics()["installed"])
        self.assertEqual(self.simulate_install(), 0)
        self.assertEqual(pw.diagnostics(), {**self.config, "profile": "Profile 1"})
        self.assertEqual(self.simulate_install(""), 0)
        self.assertEqual(pw.diagnostics(), self.config)

    def test_first_install_creates_private_data_home_before_pnpm(self):
        previous = os.umask(0o022)
        try:
            self.assertEqual(self.simulate_install(), 1)
        finally:
            os.umask(previous)
        self.assertEqual(pw.ROOT.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(pw.ROOT.stat().st_mode & 0o777, 0o700)
        self.assertEqual((pw.ROOT / pw.VERSION / pw.SETTINGS).stat().st_mode & 0o777, 0o600)

    def test_shared_data_home_is_rejected_before_writing_package_files(self):
        pw.ROOT.parent.mkdir()
        pw.ROOT.parent.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "0700"):
            self.simulate_install()
        self.assertFalse(pw.ROOT.exists())
        self.assertEqual(pw.ROOT.parent.stat().st_mode & 0o777, 0o755)

    def test_reinstall_rebuilds_incomplete_tree_and_keeps_profile(self):
        self.simulate_install("Profile 2")
        dest = pw.ROOT / pw.VERSION
        (dest / pw.ENTRY).unlink()
        self.assertFalse(pw.diagnostics()["installed"])
        self.assertEqual(self.simulate_install(), 1)
        self.assertEqual(pw.diagnostics(), {**self.config, "profile": "Profile 2"})
        self.assertEqual(self.simulate_install(), 0)

    def test_broken_dependency_is_repaired_even_when_entry_exists(self):
        self.simulate_install("Profile 2")
        versions = [subprocess.CalledProcessError(1, "node"), "Version " + pw.VERSION]
        self.assertEqual(self.simulate_install("Profile 3", versions=versions), 1)
        self.assertEqual(pw.diagnostics()["profile"], "Profile 3")

    def test_failed_repair_preserves_old_tree_and_profile(self):
        self.simulate_install("Profile 1")
        dest = pw.ROOT / pw.VERSION
        (dest / pw.ENTRY).unlink()
        before = (dest / pw.SETTINGS).read_bytes()
        with (
            patch.object(pw.shutil, "which", return_value=sys.executable),
            patch.object(
                pw.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "pnpm")
            ),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            pw.install("Profile 2")
        self.assertEqual((dest / pw.SETTINGS).read_bytes(), before)
        self.assertTrue((dest / "package.json").is_file())
        self.assertFalse((dest / pw.ENTRY).exists())

    def test_mac_chrome_opens_the_consent_page_without_reading_the_profile(self):
        self.simulate_install("Profile 2")
        pw.MAC_CHROME.touch(mode=0o700)
        with patch.object(sys, "platform", "darwin"):
            self.config = pw.diagnostics()
        servers = self.servers("a123")
        self.assertNotIn("--executable-path", servers["ork_browser"]["args"])
        args = servers["ork_chrome"]["args"]
        self.assertEqual(args[args.index("--executable-path") + 1], str(pw.MAC_CHROME))
        self.assertIn("--extension", args)
        self.assertIn("Profile 2", args)
        self.assertNotIn("--cdp-endpoint", args)

    def test_failed_install_does_not_publish_a_broken_runtime(self):
        with (
            patch.object(pw.shutil, "which", return_value=sys.executable),
            patch.object(
                pw.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "pnpm")
            ),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            pw.install()
        self.assertFalse((pw.ROOT / pw.VERSION).exists())
        self.assertFalse(pw.diagnostics()["installed"])

    def test_invalid_profile_or_damaged_install_is_visible_and_does_not_break_ork(self):
        for profile in ("/tmp", "..", "../other", "--extension", "a\\b"):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                self.simulate_install(profile)
        self.simulate_install()
        (pw.ROOT / pw.VERSION / pw.ENTRY).unlink()
        config = pw.diagnostics()
        self.assertIn("error", config)
        self.assertEqual(pw.flags(self.store.home, {"id": "a1"}, config), [])
