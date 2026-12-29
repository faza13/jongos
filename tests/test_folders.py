import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork.folders import prepare, snapshot, verify_changes


class FolderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name).resolve()
        self.root = self.temp / "source"
        self.dest = self.temp / "worker one"
        (self.root / "src").mkdir(parents=True)
        (self.root / "empty").mkdir()
        (self.root / "src/a.txt").write_text("original")
        (self.root / "tool").write_bytes(b"\x00\xff")
        (self.root / "tool").chmod(0o751)
        (self.root / ".gitignore").write_text("ignored/\n")
        self.paths = ["src/a.txt", "new/file name", "tool", ".gitignore"]
        self.base = snapshot(self.root)

    def prepare(self):
        return prepare(self.root, self.base, self.paths, self.dest)

    def verify(self):
        return verify_changes(self.root, self.dest, self.base, self.paths)

    def test_exact_independent_copy_without_git(self):
        self.assertRegex(self.base, r"^folder:[0-9a-f]{64}$")
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected command")):
            self.assertIsNone(self.prepare())
            self.assertEqual(snapshot(self.dest), self.base)
            self.assertEqual(self.verify(), {"ok": True, "changed_files": []})
        self.assertTrue((self.dest / "empty").is_dir())
        self.assertEqual((self.dest / "tool").read_bytes(), b"\x00\xff")
        self.assertEqual(stat.S_IMODE((self.dest / "tool").stat().st_mode), 0o751)
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertFalse(path.samefile(self.dest / path.relative_to(self.root)))
        self.assertEqual(list(self.temp.rglob(".git")), [])

    def test_no_unapproved_directory_or_mode_change(self):
        self.prepare()
        (self.dest / "unused").mkdir()
        self.assertFalse(self.verify()["ok"])
        (self.dest / "unused").rmdir()
        (self.dest / "src").chmod((self.dest / "src").stat().st_mode ^ 0o010)
        self.assertFalse(self.verify()["ok"])

    def test_add_modify_chmod_delete(self):
        self.prepare()
        (self.dest / "new").mkdir()
        (self.dest / "new/file name").touch()
        (self.dest / "src/a.txt").write_text("modified")
        (self.dest / "tool").chmod(0o750)
        (self.dest / ".gitignore").unlink()
        self.assertEqual(self.verify(), {"ok": True, "changed_files": sorted(self.paths)})
        self.assertEqual(snapshot(self.root), self.base)

    def test_reports_all_rename_ends_ignored_and_unapproved_changes(self):
        self.paths = ["src/a.txt"]
        self.prepare()
        (self.dest / "ignored").mkdir()
        (self.dest / "src/a.txt").rename(self.dest / "ignored/out")
        (self.dest / "tool").chmod(0o755)
        (self.dest / ".gitignore").write_text("edited")
        self.assertEqual(
            self.verify(),
            {"ok": False, "changed_files": [".gitignore", "ignored/out", "src/a.txt", "tool"]},
        )

    def test_content_fingerprint_ignores_timestamps(self):
        path = self.root / "src/a.txt"
        os.utime(path, (1, 1))
        self.assertEqual(snapshot(self.root), self.base)
        path.write_text("modified")
        os.utime(path, (1, 1))
        self.assertNotEqual(snapshot(self.root), self.base)

    def test_source_drift_even_on_approved_file_with_identical_checkout_edit(self):
        self.prepare()
        for folder in (self.root, self.dest):
            (folder / "tool").chmod(0o750)
        with self.assertRaises(ValueError):
            self.verify()
        other = self.temp / "other"
        with self.assertRaises(ValueError):
            prepare(self.root, self.base, self.paths, other)
        self.assertFalse(other.exists())

    def test_source_drift_during_copy_discards_only_the_new_checkout(self):
        copy = shutil.copy2

        def copy_then_change(src, dest, **kwargs):
            copy(src, dest, **kwargs)
            if src.name == "tool":
                src.write_bytes(b"edited during copy")

        with (
            patch("ork.folders.shutil.copy2", side_effect=copy_then_change),
            self.assertRaises(ValueError),
        ):
            self.prepare()
        self.assertFalse(self.dest.exists())
        self.assertEqual((self.root / "tool").read_bytes(), b"edited during copy")

    def test_missing_or_invalid_base(self):
        self.prepare()
        other = self.temp / "other"
        for base in (None, "", "0" * 40, "folder:", "folder:" + "0" * 64):
            with self.subTest(base=base), self.assertRaises(ValueError):
                prepare(self.root, base, self.paths, other)
            with self.assertRaises(ValueError):
                verify_changes(self.root, self.dest, base, self.paths)
        self.assertFalse(other.exists())

    def test_only_exact_relative_file_paths(self):
        self.prepare()
        other = self.temp / "other"
        invalid = [
            None,
            "",
            " ",
            ".",
            "..",
            "../file",
            "src/../file",
            "src//file",
            "src/./file",
            "src/",
            "/file",
            "C:\\file",
            ".git",
            "a/.Git/config",
            "src/*",
            "a?",
            "[ab]",
            ":(exclude)tool",
            "a\x00b",
            "a\nb",
            "src",
            "tool/child",
        ]
        for paths in (None, [], "tool", *([name] for name in invalid)):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                prepare(self.root, self.base, paths, other)
            with self.assertRaises(ValueError):
                verify_changes(self.root, self.dest, self.base, paths)
        self.assertFalse(other.exists())

    def test_absent_disjoint_destination_and_checkout(self):
        occupied = self.temp / "occupied"
        occupied.write_text("keep")
        self.dest.mkdir()
        for dest in (self.dest, occupied, self.root, self.root / "src/new", self.dest / "../other"):
            with self.subTest(dest=dest), self.assertRaises(ValueError):
                prepare(self.root, self.base, self.paths, dest)
        for tree in (self.root, self.root / "src", self.temp, occupied, self.temp / "missing"):
            with self.subTest(tree=tree), self.assertRaises(ValueError):
                verify_changes(self.root, tree, self.base, self.paths)
        self.assertEqual(occupied.read_text(), "keep")
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertEqual(snapshot(self.root), self.base)

    def test_no_linked_roots_or_parent_components(self):
        self.prepare()
        alias = self.temp / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        dangling = self.temp / "dangling"
        dangling.symlink_to("missing")
        for path in (alias, alias / "src", dangling):
            with self.subTest(path=path), self.assertRaises(ValueError):
                snapshot(path)
            with self.assertRaises(ValueError):
                prepare(self.root, self.base, self.paths, path / "new")
        with self.assertRaises(ValueError):
            prepare(self.root, self.base, self.paths, dangling)
        alias.unlink()
        alias.symlink_to(self.dest, target_is_directory=True)
        with self.assertRaises(ValueError):
            verify_changes(self.root, alias, self.base, self.paths)
        self.assertFalse((self.temp / "missing").exists())
        self.assertEqual(snapshot(self.root), self.base)

    def test_checks_all_destination_parts_before_creating_missing_parents(self):
        for name in (".git", ".GIT/objects", "child/.git/config"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                prepare(self.root, self.base, self.paths, self.dest / name)
        self.assertFalse(self.dest.exists())

    def test_snapshot_hashes_link_itself_and_writes_reject_it(self):
        target = self.temp / "outside"
        target.mkdir()
        link = self.root / "link"
        link.symlink_to(target, target_is_directory=True)
        self.base = snapshot(self.root)
        (target / "external").write_text("outside")
        self.assertEqual(snapshot(self.root), self.base)
        with self.assertRaises(ValueError):
            self.prepare()
        link.unlink()
        link.symlink_to("missing")
        self.assertNotEqual(snapshot(self.root), self.base)
        self.base = snapshot(self.root)
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.dest.exists())

    def test_skips_nested_git_metadata_but_counts_project_files(self):
        metadata = self.root / "src/.git"
        metadata.mkdir()
        before = snapshot(self.root)
        (metadata / "config").write_text("ignored")
        self.assertEqual(snapshot(self.root), before)
        (self.root / "src/a.txt").write_text("project edit")
        self.assertNotEqual(snapshot(self.root), before)
        self.base = snapshot(self.root)
        with self.assertRaises(ValueError):
            self.prepare()
        with self.assertRaises(ValueError):
            snapshot(metadata)
        (metadata / "config").unlink()
        metadata.rmdir()
        metadata.write_text("gitdir: elsewhere")
        self.base = snapshot(self.root)
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.dest.exists())

    def test_checkout_rejects_links_and_git_even_outside_approval(self):
        self.prepare()
        link = self.dest / "extra"
        link.symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.verify()
        link.unlink()
        link.hardlink_to(self.root / "tool")
        with self.assertRaises(ValueError):
            self.verify()
        link.unlink()
        (self.dest / "src/.git").mkdir()
        with self.assertRaises(ValueError):
            self.verify()

    def test_rejects_special_files_without_opening_them(self):
        self.prepare()
        os.mkfifo(self.dest / "pipe")
        with self.assertRaises(ValueError):
            self.verify()
        os.mkfifo(self.root / "pipe")
        self.base = snapshot(self.root)
        with self.assertRaises(ValueError):
            prepare(self.root, self.base, self.paths, self.temp / "other")
