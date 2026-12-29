from unittest.mock import patch

from ork.store import Store
from tests.test_store import Base


class Registry(Base):
    def test_active_projects_sorted_after_reopen(self):
        expected = [
            {"alias": "api", "root": str(self.api), "kind": "git"},
            {"alias": "ui", "root": str(self.ui), "kind": "git"},
        ]
        self.assertEqual(self.s.projects(), expected)
        self.assertEqual(self.s.project("api"), expected[0])
        revision = self.s.revision()
        self.assertEqual(self.s.remove_project("api"), expected[0])
        self.assertEqual(self.s.revision(), revision + 1)

        other = Store(self.home)
        self.addCleanup(other.close)
        self.assertEqual(other.sql("PRAGMA user_version").fetchone()[0], 4)
        self.assertEqual(other.projects(), expected[1:])
        with self.assertRaisesRegex(ValueError, "tidak terdaftar"):
            other.project("api")
        self.assertEqual(other.remove_project("api"), expected[0])
        self.assertEqual(other.revision(), revision + 1)
        self.assertEqual(other.register("api", self.api), expected[0])
        self.assertEqual(self.s.projects(), expected)
        self.assertEqual(self.s.register("api", self.api), expected[0])
        self.assertEqual(self.s.revision(), revision + 2)

    def test_removal_preserves_history_and_files_but_blocks_work(self):
        path = self.api / "states.json"
        contents = path.read_bytes()
        for state in ("done", "failed", "cancelled"):
            task = self.task(state)
            with self.s.tx():
                self.s.change(task["id"], state, state)
        history = self.s.rows("SELECT * FROM tasks ORDER BY id")
        self.s.remove_project("api")
        self.assertEqual(self.s.rows("SELECT * FROM tasks ORDER BY id"), history)
        self.assertEqual(self.s.rows("PRAGMA foreign_key_check"), [])
        self.assertEqual(path.read_bytes(), contents)
        for key, mode in (("done", "read"), ("new", "read"), ("write", "write")):
            with self.assertRaisesRegex(ValueError, "tidak terdaftar"):
                self.task(key, mode=mode)
        with patch("ork.store.git") as git:
            with self.assertRaisesRegex(ValueError, "tidak terdaftar"):
                self.s.reserve(task["id"], task["revision"])
            git.assert_not_called()
        self.s.register("api", self.api)
        self.assertEqual(self.task("done")["state"], "done")
        self.assertEqual(self.task("write", mode="write")["mode"], "write")

    def test_unfinished_tasks_block_removal_only_for_their_project(self):
        task = self.task()
        self.s.remove_project("ui")
        for state in ("queued", "starting", "running", "needs_decision", "blocked", "review"):
            with self.subTest(state=state):
                with self.s.tx():
                    self.s.change(task["id"], state, state)
                revision = self.s.revision()
                with self.assertRaisesRegex(ValueError, "belum selesai"):
                    self.s.remove_project("api")
                self.assertEqual(self.s.revision(), revision)
                self.assertEqual(self.s.project("api")["root"], str(self.api))

    def test_active_session_in_separate_checkout_blocks_removal(self):
        task = self.task(mode="write")
        with self.s.tx():
            self.s.change(task["id"], "done", "Selesai")
            self.s.sql(
                "INSERT INTO sessions(id,task_id,root) VALUES('worker',?,?)",
                (task["id"], str(self.home / "checkout")),
            )
        with self.assertRaisesRegex(ValueError, "sesi"):
            self.s.remove_project("api")
        self.s.remove_project("ui")
        self.s.sql("UPDATE sessions SET active=0 WHERE id='worker'")
        self.s.remove_project("api")
        self.assertEqual(self.s.projects(), [])

    def test_active_session_at_project_root(self):
        self.s.sql("INSERT INTO sessions(id,root) VALUES('lead',?)", (str(self.ui),))
        with self.assertRaisesRegex(ValueError, "sesi"):
            self.s.remove_project("ui")
        self.s.remove_project("api")

    def test_removed_alias_keeps_root_and_kind(self):
        self.s.remove_project("ui")
        link = self.ui.parent / "link"
        link.symlink_to(self.ui)
        for alias, root, no_git in (
            ("ui", self.api, False),
            ("ui", self.ui, True),
            ("ui", link, False),
            ("other", self.ui, False),
        ):
            with self.subTest(alias=alias, root=root, no_git=no_git), self.assertRaises(ValueError):
                self.s.register(alias, root, no_git=no_git)
        with self.assertRaises(ValueError):
            self.s.project("ui")
        self.s.register("ui", self.ui)
        task = self.task(project="ui", mode="write", paths=["states.json"])
        self.assertEqual(task["approval"], "automatic")

    def test_parent_of_multiple_repos_is_not_registered(self):
        before = self.s.projects()
        with self.assertRaisesRegex(ValueError, r"folder utama repo Git.*\.git"):
            self.s.register("all", self.api.parent)
        self.assertEqual(self.s.projects(), before)

    def test_inside_repo_points_to_exact_root(self):
        nested = self.api / "folder"
        nested.mkdir()
        with self.assertRaises(ValueError) as raised:
            self.s.register("child", nested)
        self.assertIn(str(self.api), str(raised.exception))
        self.assertNotIn("child", [row["alias"] for row in self.s.projects()])

    def test_git_failure_with_marker_does_not_expose_stderr(self):
        import subprocess

        error = subprocess.CalledProcessError(128, ["git"], stderr=b"sensitive details")
        with patch("ork.store.git", side_effect=error), self.assertRaises(ValueError) as raised:
            self.s.register("extra", self.ui)
        self.assertIn("git rev-parse --show-toplevel", str(raised.exception))
        self.assertNotIn("sensitive", str(raised.exception))
