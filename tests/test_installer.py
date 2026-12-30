import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install


class Installer(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "home"
        self.enterContext(patch.object(install, "target", self.home / "herdr"))
        self.enterContext(
            patch.multiple(
                install,
                src=root / "source",
                launcher=self.home / "bin/ork",
                record=self.home / "data/installation.json",
            )
        )
        self.run = self.enterContext(patch("install.subprocess.run"))
        self.enterContext(patch("builtins.print"))
        install.target.mkdir(parents=True)
        (install.target / "AGENTS.md").touch()
        self.mod = install.src / "herdr/mods/ork-codex/main.js"
        self.mod.parent.mkdir(parents=True)
        self.mod.write_text("first")
        self.dest = install.target / "mods/ork-codex/main.js"

    def snapshot(self):
        return {
            path: (path.read_bytes(), path.stat().st_mode)
            for path in self.home.rglob("*")
            if path.is_file()
        }

    def manifest(self):
        path = install.src / "SHA256SUMS"
        path.write_text(f"{install.digest(self.mod.read_bytes())}  herdr/mods/ork-codex/main.js\n")
        return install.digest(path.read_bytes())

    def test_registry_failure_restores_contents_modes_and_removes_new_files_and_temps(self):
        install.install()
        self.dest.chmod(0o640)
        before = self.snapshot()
        self.mod.write_text("second")
        self.mod.with_name("extra.svg").write_text("new")
        replace = os.replace

        def fail_registry(src, dst):
            if dst == install.record:
                self.assertEqual(self.dest.read_text(), "second")
                raise OSError("registry")
            replace(src, dst)

        with patch("install.os.replace", side_effect=fail_registry), self.assertRaises(OSError):
            install.install()
        self.assertEqual(self.snapshot(), before)

    def test_manual_edits_before_or_during_install_are_preserved(self):
        install.install()
        self.mod.write_text("second")
        registry = install.record.read_bytes()

        def drift(cmd, **kwargs):
            if cmd[-1] == "doctor":
                self.dest.write_text("manual")

        self.run.side_effect = drift
        for _ in range(2):
            with self.assertRaisesRegex(SystemExit, "dipertahankan"):
                install.install()
            self.assertEqual(self.dest.read_text(), "manual")
            self.assertEqual(install.record.read_bytes(), registry)

    def test_verified_install_requires_exact_herdr_assets_and_checked_manifest(self):
        expected = self.manifest()
        install.install(verified_package=expected)
        record = json.loads(install.record.read_text())
        self.assertEqual(record[str(self.dest)], install.digest(b"first"))
        before = self.snapshot()
        self.run.reset_mock()
        extra = self.mod.with_name("other.js")
        extra.write_text("unlisted")
        with self.assertRaisesRegex(SystemExit, "Herdr"):
            install.install(verified_package=expected)
        extra.unlink()
        self.mod.write_text("untested")
        with self.assertRaisesRegex(SystemExit, "Herdr"):
            install.install(verified_package=expected)
        self.manifest()
        with self.assertRaisesRegex(SystemExit, "SHA256SUMS"):
            install.install(verified_package=expected)
        self.run.assert_not_called()
        self.assertEqual(self.snapshot(), before)
