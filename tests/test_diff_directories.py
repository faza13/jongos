"""Interrupt directory publication and restore cleanup in disposable projects."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from ork import diff_publish, jobs
from tests import test_changes

_CRASH = """
import argparse, os, shutil, sys
from pathlib import Path
from ork import changes
from ork.store import Store

home, task, root, point, token = sys.argv[1:]
store = Store(home)
parser = argparse.ArgumentParser()
changes.add_commands(parser.add_subparsers())
root = Path(root)
action = "--apply"
if point == "mkdir":
    mkdir = os.mkdir
    def interrupt(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        if Path(path).name in {"nested", "pending.dir"}:
            os._exit(73)
    os.mkdir = interrupt
elif point in ("manifest", "planned"):
    replace = os.replace
    def interrupt(src, dst, **kwargs):
        if src == "created.tmp" and (root / "nested").exists():
            if point == "planned":
                replace(src, dst, **kwargs)
            os._exit(73)
        replace(src, dst, **kwargs)
    os.replace = interrupt
elif point == "published":
    def trace(frame, event, arg):
        if event == "line" and frame.f_globals.get("__name__") == "ork.diff_publish":
            if (root / "nested/sub").is_dir():
                os._exit(73)
        return trace
    sys.settrace(trace)
else:
    action = "--restore"
    cleanup = shutil.rmtree
    def interrupt(path, *args, **kwargs):
        if point == "after_cleanup":
            cleanup(path, *args, **kwargs)
        os._exit(73)
    shutil.rmtree = interrupt
changes.handle(store, parser.parse_args(["diff", task, action, token]))
"""


class DirectoryRecovery(unittest.TestCase):
    def setUp(self):
        self.d = test_changes.Diff()
        self.addCleanup(self.d.doCleanups)
        self.d.setUp()
        self.diff = self.d.diff

    def reviewed(self, alias):
        path = "nested/sub/new"
        self.d.start(alias, path)
        self.nested = self.d.root / "nested"
        added = self.d.checkout / path
        added.parent.mkdir(parents=True)
        added.write_text("hasil")
        self.d.report(path)
        jobs.review(self.d.s, self.d.tid, self.d.tid, "Lulus")
        return self.diff()["fingerprint"]

    def crash(self, point, alias="notes"):
        token = self.reviewed(alias)
        if point in ("before_cleanup", "after_cleanup"):
            self.diff("--apply", token)
            token = self.diff("--rollback")["fingerprint"]
        child = subprocess.run(
            [
                sys.executable, "-B", "-c", _CRASH, str(self.d.home), self.d.tid,
                str(self.d.root), point, token,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(child.returncode, 73, child.stderr)
        self.preview = self.diff("--rollback")
        self.assertTrue(self.preview["can_restore"], self.preview["violations"])
        self.backup = Path(self.preview["backup"])

    def recover(self):
        result = self.diff("--restore", self.preview["fingerprint"])
        self.assertEqual(result["decision"], "recovered")
        self.assertFalse(self.backup.exists())

    def test_crash_after_mkdir_leaves_source_untouched(self):
        self.crash("mkdir")
        self.assertFalse(self.nested.exists())
        slot = self.backup / "pending.dir"
        self.assertTrue(slot.is_dir())
        local = slot / "lokal"
        local.write_text("simpan")
        self.assertFalse(self.diff("--rollback")["can_restore"])
        with self.assertRaises(ValueError):
            self.diff("--restore", self.preview["fingerprint"])
        self.assertEqual(local.read_text(), "simpan")
        local.unlink()
        self.nested.mkdir()
        self.recover()
        self.assertTrue(self.nested.is_dir())

    def test_legacy_mkdir_without_identity_is_reported_and_preserved(self):
        self.crash("mkdir")
        # Older publishers created the directory in the source before recording it.
        (self.backup / "pending.dir").rename(self.nested)
        self.d.s.sql(
            "UPDATE metadata SET value=json_remove(value, '$.version', '$.missing_dirs') "
            "WHERE key='diff-pending:notes'"
        )
        self.preview = self.diff("--rollback")
        self.assertTrue(self.preview["can_restore"])
        self.assertEqual(self.preview.get("unverified_directories"), ["nested"])
        self.recover()
        self.assertTrue(self.nested.is_dir())

    def test_crash_after_publishing_nested_directory(self):
        self.crash("published", "api")
        self.assertEqual(list((self.nested / "sub").iterdir()), [])
        self.recover()
        self.assertFalse(self.nested.exists())

    def test_committed_restore_with_and_without_backup(self):
        for point, alias in (("before_cleanup", "api"), ("after_cleanup", "notes")):
            with self.subTest(point=point):
                self.crash(point, alias)
                self.assertEqual(self.backup.exists(), point == "before_cleanup")
                self.assertTrue(self.preview["committed"])
                self.assertTrue((self.nested / "sub").is_dir())
                self.recover()
                self.assertFalse(self.nested.exists())
                self.assertEqual(self.diff()["decision"], "restored")

    def test_replacement_and_local_content_survive(self):
        self.crash("after_cleanup")
        sub = self.nested / "sub"
        sub.rename(self.d.root / "moved")
        sub.mkdir()
        self.recover()
        self.assertTrue(sub.is_dir())
        self.crash("published", "api")
        local = self.nested / "sub/lokal"
        local.write_text("simpan")
        self.recover()
        self.assertEqual(local.read_text(), "simpan")

    def test_interrupted_manifest_rejects_foreign_content_but_accepts_prefix(self):
        self.crash("manifest")
        temp = self.backup / "created.tmp"
        data = temp.read_bytes()
        temp.write_text("lokal")
        self.assertFalse(self.diff("--rollback")["can_restore"])
        temp.write_bytes(data[:-4])
        unlink = Path.unlink

        def interrupt(path):
            unlink(path)
            if path == temp:
                raise OSError("cleanup")

        with patch.object(Path, "unlink", interrupt), self.assertRaisesRegex(OSError, "cleanup"):
            self.diff("--restore", self.preview["fingerprint"])
        self.preview = self.diff("--rollback")
        self.assertTrue(self.preview["can_restore"], self.preview["violations"])
        self.recover()
        self.assertFalse(self.nested.exists())

    def test_crash_before_rename_preserves_new_directory(self):
        self.crash("planned")
        sub = self.nested / "sub"
        self.assertFalse(sub.exists())
        sub.mkdir()
        journal = self.backup / "created.json"
        original = journal.read_bytes()
        journal.write_text(json.dumps([["../outside", 1, 2]]))
        self.assertFalse(self.diff("--rollback")["can_restore"])
        journal.write_bytes(original)
        self.recover()
        self.assertTrue(sub.is_dir())

    def test_competing_mkdir_is_not_replaced(self):
        token = self.reviewed("notes")
        rename = diff_publish._rename_directory

        def race(backup_fd, parent, part):
            self.nested.mkdir()
            self.identity = self.nested.stat()
            rename(backup_fd, parent, part)

        with patch.object(diff_publish, "_rename_directory", race), self.assertRaises(ValueError):
            self.diff("--apply", token)
        self.assertTrue(os.path.samestat(self.identity, self.nested.stat()))
        self.assertEqual(list(self.nested.iterdir()), [])

    def test_undo_keeps_journal_if_empty_directory_cleanup_fails(self):
        token = self.reviewed("notes")
        rmdir = os.rmdir
        link = os.link

        def fail_install(src, dst, **kwargs):
            if dst == "new":
                raise OSError("install")
            link(src, dst, **kwargs)

        def fail_cleanup(path, **kwargs):
            if path == "sub":
                raise PermissionError("cleanup")
            rmdir(path, **kwargs)

        with patch("os.link", fail_install), patch("os.rmdir", fail_cleanup):
            with self.assertRaisesRegex(ValueError, "Pemulihan belum lengkap"):
                self.diff("--apply", token)
        self.preview = self.diff("--rollback")
        self.backup = Path(self.preview["backup"])
        self.recover()
        self.assertFalse(self.nested.exists())
