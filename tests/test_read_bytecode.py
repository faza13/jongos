"""A read worker must leave the checkout suitable for review, even under python -I."""

import os
import shutil
import subprocess
import sys
from unittest.mock import patch

from ork import hc, jobs
from tests.test_store import Base


class ReadBytecode(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.home.parent / "plain"
        self.folder.mkdir()
        self.s.register("plain", self.folder, no_git=True)

    def reserve(self, project):
        t = self.task(project, project=project)
        a = self.s.reserve(t["id"], t["revision"])
        jobs.Agent(self.s, a["id"]).ack(a["brief_rev"])
        return a

    def review(self, a):
        report = "r-" + a["id"]
        jobs.Agent(self.s, a["id"]).submit_report(
            report, "PASS", "OK", a["base_sha"], [], [{"name": "test", "result": "PASS"}], [], []
        )
        return jobs.review(self.s, a["task_id"], report, "OK")["state"]

    def test_isolated_cli_imports_in_plain_read_checkout(self):
        shutil.copytree(
            hc.ROOT / "ork", self.folder / "ork", ignore=shutil.ignore_patterns("__pycache__")
        )
        cli = self.folder / "bin/ork.py"
        cli.parent.mkdir()
        shutil.copyfile(hc.ROOT / "bin/ork.py", cli)
        a = self.reserve("plain")
        child_home = self.home.parent / "cli"
        subprocess.run(
            [sys.executable, "-I", cli, "--home", child_home, "explorer", "--json"],
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            cwd=self.folder,
            capture_output=True,
            check=True,
        )
        self.assertFalse((self.folder / "ork/__pycache__").exists())
        self.assertEqual(self.review(a), "done")

    def test_worker_python_and_child_imports_keep_git_and_folder_reviewable(self):
        for project, root in (("plain", self.folder), ("api", self.api)):
            (root / "example.py").write_text("value = 42\n")
            a = self.reserve(project)
            for provider, resume in (
                ("codex", None),
                ("codex", "thread"),
                ("claude", None),
                ("agy", None),
            ):
                with (
                    self.subTest(project=project, provider=provider, resume=resume),
                    patch.object(hc, "CODEX", sys.executable),
                    patch.object(hc.providers, "executable", return_value=sys.executable),
                ):
                    # Substitute a Python process for the provider and run a second interpreter.
                    options = [
                        "-c",
                        (
                            "import example, subprocess, sys\n"
                            "subprocess.check_call([sys.executable, '-c', 'import example'])"
                        ),
                    ]
                    args = hc.launch_args(
                        self.s, a, options, "test", provider=provider, resume=resume
                    )
                    subprocess.run(
                        args[args.index("--") + 1 :],
                        cwd=root,
                        env={"PATH": os.defpath},
                        check=True,
                    )
                    self.assertFalse((root / "__pycache__").exists())
            self.assertEqual(self.review(a), "done")

    def test_versioned_claude_still_requires_the_same_executable(self):
        data = {
            "argv": ["/usr/bin/env", "PYTHONDONTWRITEBYTECODE=1", "/cli/claude"],
            "foreground": {"name": "2.1.352", "argv": ["/cli/claude"]},
        }
        self.assertTrue(hc.foreground_matches("claude", data))
        data["argv"][-1] = "/other/claude"
        self.assertFalse(hc.foreground_matches("claude", data))
        data["argv"] = ["/usr/bin/env", "OTHER=1", "/cli/claude"]
        self.assertFalse(hc.foreground_matches("claude", data))

    def test_bytecode_changes_are_not_exempt_from_review(self):
        for project, root in (("plain", self.folder), ("api", self.api)):
            with self.subTest(project=project):
                cache = root / "__pycache__"
                cache.mkdir()
                file = cache / "existing.cpython-312.pyc"
                file.write_bytes(b"original")
                if project == "api":
                    # Keep the fixture visible even when a global Git ignore excludes bytecode.
                    subprocess.run(["git", "add", "-f", str(file)], cwd=root, check=True)
                a = self.reserve(project)
                file.write_bytes(b"replacement")
                with self.assertRaisesRegex(ValueError, "Checkout baca berubah"):
                    self.review(a)

    def test_no_read_environment_for_writes_or_coordinator(self):
        t = self.task(mode="write", paths=["states.json"])
        writer = self.s.reserve(t["id"], t["revision"])
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        for a in (writer, lead):
            args = hc.launch_args(self.s, a, [], "test")
            self.assertEqual(args[args.index("--") + 1], hc.CODEX)
            self.assertNotIn("PYTHONDONTWRITEBYTECODE=1", args)
