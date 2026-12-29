import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork.worktrees import prepare, verify_changes


def git(repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.check_output(
        [
            "git",
            "-c",
            f"core.hooksPath={os.devnull}",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.test",
            *args,
        ],
        cwd=repo,
        env=env,
        text=True,
    ).rstrip("\n")


class WorktreeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name).resolve()
        self.root = self.temp / "source"
        self.dest = self.temp / "worker one"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "src").mkdir()
        (self.root / "src/a.txt").write_text("original\n")
        (self.root / "b.txt").write_text("second\n")
        (self.root / ".gitignore").write_text("ignored/\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "base")
        self.base = git(self.root, "rev-parse", "HEAD")
        self.paths = ["src/a.txt", "new file.txt"]

    def checkout(self):
        return prepare(self.root, self.base, self.paths, self.dest)

    def verify(self):
        return verify_changes(self.dest, self.base, self.paths)

    def test_two_independent_detached_worktrees_preserve_original(self):
        index = (self.root / ".git/index").read_bytes()
        first = self.checkout()
        second = prepare(self.root, self.base, self.paths, self.temp / "two")
        self.assertEqual(first, self.dest)
        for tree in (first, second):
            self.assertEqual(git(tree, "rev-parse", "HEAD"), self.base)
            self.assertEqual(git(tree, "branch", "--show-current"), "")
        self.assertEqual(self.verify(), {"ok": True, "changed_files": [], "violations": []})
        (first / "src/a.txt").write_text("first")
        git(first, "add", "src/a.txt")
        (first / "src/a.txt").write_text("original\n")
        (first / "new file.txt").write_text("untracked")
        (second / "src/a.txt").unlink()
        self.assertEqual(
            self.verify(),
            {
                "ok": True,
                "changed_files": ["new file.txt", "src/a.txt"],
                "violations": [],
            },
        )
        self.assertEqual(
            verify_changes(second, self.base, self.paths),
            {
                "ok": True,
                "changed_files": ["src/a.txt"],
                "violations": [],
            },
        )
        self.assertEqual((self.root / "src/a.txt").read_text(), "original\n")
        self.assertFalse((self.root / "new file.txt").exists())
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(self.root, "branch", "--show-current"), "main")
        self.assertEqual((self.root / ".git/index").read_bytes(), index)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_rejects_dirty_original_in_each_state(self):
        other = self.root / "other"
        other.write_text("untracked")
        with self.assertRaises(ValueError):
            self.checkout()
        other.unlink()
        (self.root / "src/a.txt").write_text("modified")
        with self.assertRaises(ValueError):
            self.checkout()
        git(self.root, "add", "src/a.txt")
        with self.assertRaises(ValueError):
            self.checkout()
        self.assertFalse(self.dest.exists())

    def test_rejects_invalid_or_stale_base(self):
        git(self.root, "commit", "--allow-empty", "-qm", "advance")
        for sha in (self.base, self.base[:8], "HEAD", "HEAD~1", "--help", None):
            with self.subTest(sha=sha), self.assertRaises(ValueError):
                prepare(self.root, sha, self.paths, self.dest)
        self.assertFalse(self.dest.exists())

    def test_requires_repository_root_and_absent_external_destination(self):
        for root in (self.root / "src", self.temp, self.root / ".." / "source"):
            with self.subTest(root=root), self.assertRaises(ValueError):
                prepare(root, self.base, self.paths, self.dest)
            with self.assertRaises(ValueError):
                verify_changes(root, self.base, self.paths)
        occupied = self.temp / "occupied"
        occupied.write_text("keep")
        self.dest.mkdir()
        for target in (self.dest, occupied, self.root / "nested", self.temp / ".." / "escape"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                prepare(self.root, self.base, self.paths, target)
        self.assertEqual(occupied.read_text(), "keep")
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_requires_exact_paths(self):
        for paths in (
            [],
            None,
            "b.txt",
            [None],
            [""],
            ["."],
            [".."],
            ["../b.txt"],
            ["src/../b.txt"],
            ["src//file"],
            ["src/./a.txt"],
            ["src/"],
            ["/tmp/file"],
            ["C:\\file"],
            [".git/config"],
            ["a/.GIT/x"],
            ["src/*"],
            ["a?"],
            ["[ab]"],
            [":(exclude)b.txt"],
            ["a\0b"],
        ):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                prepare(self.root, self.base, paths, self.dest)
            with self.assertRaises(ValueError):
                verify_changes(self.root, self.base, paths)
        for name in ("src", "b.txt/sub"):
            with self.assertRaises(ValueError):
                prepare(self.root, self.base, [name], self.dest)
        self.assertFalse(self.dest.exists())

    def test_rejects_linked_roots_destinations_and_tracked_links(self):
        alias = self.temp / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            prepare(alias, self.base, self.paths, self.dest)
        with self.assertRaises(ValueError):
            prepare(self.root, self.base, self.paths, alias / "nested")
        dangling = self.temp / "dangling"
        dangling.symlink_to(self.dest)
        with self.assertRaises(ValueError):
            prepare(self.root, self.base, self.paths, dangling)
        (self.root / "link").symlink_to("src", target_is_directory=True)
        git(self.root, "add", "link")
        git(self.root, "commit", "-qm", "link")
        self.base = git(self.root, "rev-parse", "HEAD")
        for name in ("link", "link/a.txt", "b.txt"):
            with self.assertRaises(ValueError):
                prepare(self.root, self.base, [name], self.dest)
        self.assertFalse(self.dest.exists())

    def test_reports_both_rename_ends_and_outside_files(self):
        tree = self.checkout()
        git(tree, "mv", "b.txt", "new file.txt")
        (tree / "src/a.txt").rename(tree / "src/moved.txt")
        (tree / "ignored").mkdir()
        (tree / "ignored/artifact").write_text("ignored")
        (tree / "name\nwith tab\t").write_text("untracked")
        self.assertEqual(
            self.verify(),
            {
                "ok": False,
                "changed_files": [
                    "b.txt",
                    "ignored/artifact",
                    "name\nwith tab\t",
                    "new file.txt",
                    "src/a.txt",
                    "src/moved.txt",
                ],
                "violations": ["b.txt", "ignored/artifact", "name\nwith tab\t", "src/moved.txt"],
            },
        )

    def test_outside_tracked_edits_and_deletes(self):
        tree = self.checkout()
        (tree / "b.txt").write_text("outside")
        (tree / ".gitignore").unlink()
        git(tree, "add", ".gitignore")
        self.assertEqual(
            self.verify(),
            {
                "ok": False,
                "changed_files": [".gitignore", "b.txt"],
                "violations": [".gitignore", "b.txt"],
            },
        )

    def test_symlink_in_worktree_or_only_in_index_is_a_violation(self):
        tree = self.checkout()
        link = tree / "new file.txt"
        link.symlink_to(self.root / "b.txt")
        self.assertEqual(self.verify()["violations"], ["new file.txt"])
        git(tree, "add", "new file.txt")
        link.unlink()
        link.write_text("regular again")
        self.assertEqual(self.verify()["violations"], ["new file.txt"])
        (tree / "src/a.txt").unlink()
        (tree / "src").rmdir()
        (tree / "src").symlink_to(self.root / "src", target_is_directory=True)
        self.assertIn("src/a.txt", self.verify()["violations"])
        self.assertEqual((self.root / "b.txt").read_text(), "second\n")

    def test_rejects_changed_or_reattached_head(self):
        tree = self.checkout()
        git(tree, "switch", "-q", "-c", "attached")
        self.assertFalse(self.verify()["ok"])
        git(tree, "switch", "-q", "--detach")
        (tree / "src/a.txt").write_text("committed")
        git(tree, "commit", "-qam", "moved HEAD")
        result = self.verify()
        self.assertFalse(result["ok"])
        self.assertEqual(result["changed_files"], ["src/a.txt"])
        self.assertIn("HEAD changed or attached", result["violations"])
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), self.base)

    def test_inherited_git_environment_does_not_redirect_checks(self):
        with patch.dict(
            os.environ,
            GIT_DIR=str(self.root / ".git"),
            GIT_WORK_TREE=str(self.root),
            GIT_INDEX_FILE=str(self.root / ".git/index"),
        ):
            tree = self.checkout()
            (tree / "b.txt").write_text("outside")
            self.assertEqual(self.verify()["violations"], ["b.txt"])
