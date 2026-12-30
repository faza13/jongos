"""Crash boundaries use a real Store and a disposable project in a child process."""

import fcntl
import subprocess
import sys
import unittest
from pathlib import Path

from ork import jobs
from tests import test_changes

_CRASH = """
import argparse, os, sys, shutil
from pathlib import Path
from ork import changes
from ork.store import Store

home, task, point, action, token = sys.argv[1:6]
store = Store(home)
parser = argparse.ArgumentParser()
changes.add_commands(parser.add_subparsers())
replace, link = os.replace, os.link

def move(src, dst, **args):
    replace(src, dst, **args)
    if point == "move" and Path(dst).name == "0.old":
        os._exit(73)

def install(src, dst, **args):
    link(src, dst, **args)
    if Path(src).suffix == point:
        os._exit(73)

if point == "chmod":
    os.umask(0o077)
    chmod = Path.chmod
    def interrupt(path, *args, **kwargs):
        if path.name == "1.new":
            os._exit(73)
        chmod(path, *args, **kwargs)
    Path.chmod = interrupt
if point == "committed":
    shutil.rmtree = lambda *args, **kwargs: os._exit(73)
os.replace, os.link = move, install
changes.handle(store, parser.parse_args(["diff", task, *sys.argv[6:], action, token]))
"""


class Interrupted(unittest.TestCase):
    def setUp(self):
        self.d = test_changes.Diff()
        self.addCleanup(self.d.doCleanups)
        self.d.setUp()
        self.diff = self.d.diff

    def crash(self, point, action, token, *extra):
        child = subprocess.run(
            [
                sys.executable, "-B", "-c", _CRASH, str(self.d.home), self.d.tid,
                point, action, token, *extra,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(child.returncode, 73, child.stderr)

    def interrupt_preparation(self):
        paths = ("states.json", "z/new")
        self.d.start("notes", *paths)
        (self.d.checkout / paths[0]).unlink()
        (self.d.checkout / "z").mkdir()
        added = self.d.checkout / paths[1]
        added.write_text("hasil")
        added.chmod(0o755)
        self.d.report(*paths)
        jobs.review(self.d.s, self.d.tid, self.d.tid, "Lulus")
        self.crash("chmod", "--apply", self.diff()["fingerprint"])
        return self.diff("--rollback")

    def test_crash_before_chmod_keeps_source_untouched(self):
        preview = self.interrupt_preparation()
        self.assertTrue(preview["can_restore"], preview["violations"])
        backup = Path(preview["backup"])
        self.assertEqual((backup / "1.new").stat().st_mode & 0o777, 0o600)
        self.assertFalse((backup / "0.old").exists())
        self.assertFalse((self.d.root / "z").exists())
        self.assertEqual((self.d.root / "states.json").read_text(), "awal\n")
        self.assertEqual(preview["files"], [])
        result = self.diff("--restore", preview["fingerprint"])
        self.assertEqual(result["decision"], "recovered")
        self.assertEqual(result, self.diff("--restore", preview["fingerprint"]))
        self.assertFalse(backup.exists())
        self.assertTrue(self.diff()["can_apply"])

    def test_preparation_rejects_changed_bytes_links_source_and_unknown_files(self):
        preview = self.interrupt_preparation()
        backup = Path(preview["backup"])
        stage = backup / "1.new"
        source = self.d.root / "states.json"
        other = self.d.root / "local"

        def blocked():
            self.assertFalse(self.diff("--rollback")["can_restore"])
            with self.assertRaises(ValueError):
                self.diff("--restore", preview["fingerprint"])
            self.assertTrue(stage.exists())

        stage.write_text("lokal")
        blocked()
        stage.write_text("hasil")
        stage.chmod(0o700)
        blocked()
        stage.chmod(0o600)
        other.hardlink_to(stage)
        blocked()
        other.unlink()
        source.write_text("suntingan")
        blocked()
        self.assertEqual(source.read_text(), "suntingan")
        source.write_text("awal\n")
        (backup / "2.new").write_text("asing")
        blocked()
        (backup / "2.new").unlink()
        self.assertTrue(self.diff("--rollback")["can_restore"])

    def test_legacy_journal_restores_earlier_file_after_interrupted_chmod(self):
        preview = self.interrupt_preparation()
        backup = Path(preview["backup"])
        source = self.d.root / "states.json"
        # Earlier publishers probed first and moved each source before staging the next.
        (backup / "probe").hardlink_to(backup / "paths.json")
        source.rename(backup / "0.old")
        self.d.s.sql(
            "UPDATE metadata SET value=json_remove(value, '$.version') "
            "WHERE key='diff-pending:notes'"
        )
        preview = self.diff("--rollback")
        self.assertTrue(preview["can_restore"], preview["violations"])
        self.assertEqual([entry["path"] for entry in preview["files"]], ["states.json"])
        result = self.diff("--restore", preview["fingerprint"])
        self.assertEqual(result["decision"], "recovered")
        self.assertEqual(source.read_text(), "awal\n")
        self.assertFalse(backup.exists())

    def test_after_probe_rejects_creation_mode_even_before_install(self):
        preview = self.interrupt_preparation()
        backup = Path(preview["backup"])
        (backup / "probe").hardlink_to(backup / "paths.json")
        self.assertFalse(self.diff("--rollback")["can_restore"])
        (backup / "1.new").chmod(0o755)
        self.assertTrue(self.diff("--rollback")["can_restore"])

    def test_apply_crash_then_recovery_crash(self):
        token = self.d.reviewed("notes")
        path = self.d.root / "states.json"
        self.crash("move", "--apply", token)
        self.assertFalse(path.exists())
        self.assertTrue(self.d.s.rows("SELECT path FROM checkpoints"))
        pending = self.diff("--preview")
        self.assertEqual(pending["interrupted"], "apply")
        self.assertFalse(pending["can_apply"] or pending["can_reject"])
        self.assertIn("--rollback", pending["violations"][0])
        preview = self.diff("--rollback")
        self.assertEqual(preview["interrupted"], "apply")
        self.assertTrue(preview["can_restore"])
        self.crash(".old", "--restore", preview["fingerprint"])
        retry = self.diff("--rollback")["fingerprint"]
        self.assertEqual(self.diff("--restore", retry)["decision"], "recovered")
        self.assertEqual(self.diff("--restore", retry)["decision"], "recovered")
        self.assertEqual(path.read_text(), "awal\n")
        self.assertFalse(list(self.d.root.glob(".ork-diff-*")))
        self.diff("--apply", token)

    def test_restore_crash_retains_applied_checkpoint(self):
        self.diff("--apply", self.d.reviewed("api"))
        self.crash(".new", "--restore", self.diff("--rollback")["fingerprint"])
        preview = self.diff("--rollback")
        self.assertEqual(preview["interrupted"], "restore")
        self.diff("--restore", preview["fingerprint"])
        self.assertEqual((self.d.root / "states.json").read_text(), "hasil\n")
        self.assertEqual(self.diff()["decision"], "applied")
        self.diff("--restore", self.diff("--rollback")["fingerprint"])
        self.assertEqual(self.diff()["decision"], "restored")

    def test_local_edit_blocks_recovery(self):
        self.crash("move", "--apply", self.d.reviewed("notes"))
        preview = self.diff("--rollback")
        path = self.d.root / "states.json"
        path.write_text("lokal")
        self.assertFalse(self.diff("--rollback")["can_restore"])
        with self.assertRaises(ValueError):
            self.diff("--restore", preview["fingerprint"])
        self.assertEqual(path.read_text(), "lokal")
        self.assertEqual(next(self.d.root.glob(".ork-diff-*/0.old")).read_text(), "awal\n")

    def test_recover_each_boundary_for_git_and_folder(self):
        for alias in ("api", "notes"):
            token = self.d.reviewed(alias)
            path = self.d.root / "states.json"
            original = path.read_bytes()
            for action in ("--apply", "--restore"):
                if action == "--restore":
                    token = self.diff("--rollback")["fingerprint"]
                for point in ("move", ".new", "committed"):
                    with self.subTest(project=alias, action=action, point=point):
                        self.crash(point, action, token)
                        preview = self.diff("--rollback")
                        self.assertTrue(preview["can_restore"])
                        self.assertEqual(preview["committed"], point == "committed")
                        if preview["committed"]:
                            self.assertEqual(preview["files"], [])
                        result = self.diff("--restore", preview["fingerprint"])
                        self.assertEqual(result, self.diff("--restore", preview["fingerprint"]))
                        applied = (action == "--apply") == preview["committed"]
                        self.assertEqual(path.read_bytes(), b"hasil\n" if applied else original)
                        self.assertFalse(list(self.d.root.glob(".ork-diff-*")))
                        self.assertEqual(bool(self.d.s.rows("SELECT * FROM checkpoints")), applied)
                decision = "applied" if action == "--apply" else "restored"
                self.assertEqual(self.diff()["decision"], decision)

    def test_group_recovery_checks_backup_and_all_paths(self):
        pair = self.d.review_pair("notes", ("states.json", "added"))
        self.crash(".new", "--apply", self.diff("--group")["fingerprint"], "--group")
        self.d.tid = pair[-1]["id"]
        other = self.d.notes / "added"
        other.write_text("pekerjaan lain")
        self.assertFalse(self.diff("--rollback")["can_restore"])
        other.unlink()
        old = next(self.d.notes.glob(".ork-diff-*/0.old"))
        old.write_text("suntingan")
        self.assertFalse(self.diff("--rollback")["can_restore"])
        old.write_text("awal\n")
        preview = self.diff("--rollback")
        self.assertTrue(preview["can_restore"])
        self.assertEqual(len(preview["task_ids"]), 2)
        self.diff("--restore", preview["fingerprint"])
        self.assertEqual((self.d.notes / "states.json").read_text(), "awal\n")

    def test_held_project_lock_blocks_publication(self):
        token = self.d.reviewed("notes")
        with (self.d.home / "diff-notes.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ValueError, "sedang diproses"):
                self.diff("--apply", token)
            self.assertFalse(self.d.s.rows("SELECT path FROM checkpoints"))
