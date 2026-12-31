import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ork.store import Store
from tests.fixtures import make_pair


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "data"
        self.api, self.ui = make_pair(Path(temp.name).resolve() / "repos")
        self.s = Store(self.home)
        self.addCleanup(self.s.close)
        self.s.register("api", self.api)
        self.s.register("ui", self.ui)

    def task(self, key="api", **kw):
        return self.s.create("R1", kw.pop("project", "api"), key, "Read states", **kw)


class Storage(Base):
    def test_project_inspect_cli_previews_without_writing(self):
        def inspect(path):
            launcher = Path(__file__).resolve().parents[1] / "bin/ork.py"
            args = [sys.executable, "-I", launcher, "--home", self.home, "project", "inspect"]
            return json.loads(subprocess.check_output([*args, "--", path]))

        before = self.s.revision()
        sub = self.api / "src"
        sub.mkdir()
        self.assertEqual(inspect(sub), {"parent": str(self.api)})
        preview = inspect(self.api)
        self.assertEqual(preview["root"], str(self.api))
        self.assertEqual(preview["kind"], "git")
        self.assertTrue(preview["branch"])
        with self.assertRaisesRegex(ValueError, "subfolder"):
            self.s.register("sub", sub)
        plain = self.home.parent / "--Catatan QA"
        plain.mkdir()
        self.assertEqual(
            inspect(plain),
            {
                "alias": "Catatan-QA",
                "root": str(plain),
                "kind": "folder",
            },
        )
        self.assertEqual(self.s.revision(), before)
        self.assertEqual(len(self.s.projects()), 2)
        self.assertFalse((plain / ".git").exists())
        subprocess.run(["git", "init", "-q", str(plain)], check=True)
        with self.assertRaisesRegex(ValueError, "repo Git"):
            self.s.register("catatan", plain, no_git=True)

    def test_project_preview_rejects_unsafe_paths_and_remembers_removed_alias(self):
        plain = self.home.parent / "catatan"
        plain.mkdir()
        link = self.home.parent / "link"
        link.symlink_to(plain)
        for path in (link, self.home, self.home.parent, self.api / "states.json"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.s.inspect_project(path)
        self.s.register("notes", plain, no_git=True)
        self.s.remove_project("notes")
        self.assertEqual(self.s.inspect_project(plain)["alias"], "notes")
        self.assertNotIn("notes", [p["alias"] for p in self.s.projects()])
        bare = self.home.parent / "bare.git"
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        with self.assertRaisesRegex(ValueError, "folder kerja"):
            self.s.inspect_project(bare)
        (plain / ".git").write_text("broken")
        with self.assertRaisesRegex(ValueError, "Git gagal"):
            self.s.inspect_project(plain)

    def test_request_replay(self):
        task = self.task()
        self.assertEqual(self.task(), task)
        with self.assertRaises(ValueError):
            self.s.create("R1", "api", "api", "different")

    def test_concurrent_reserve(self):
        tid = self.task()["id"]

        def reserve(_):
            s = Store(self.home)
            try:
                return s.reserve(tid, 1)["id"]
            except ValueError:
                return None
            finally:
                s.close()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(i) for i in pool.map(reserve, range(2))), 1)

    def test_fifth_slot(self):
        for i in range(4):
            self.s.reserve(self.task(str(i))["id"], 1)
        with self.assertRaises(ValueError):
            self.s.reserve(self.task("extra")["id"], 1)
        self.assertEqual(self.task("extra")["state"], "queued")

    def test_symlink_escape(self):
        link = self.api.parent / "link"
        link.symlink_to(self.api)
        with self.assertRaises(ValueError):
            self.s.register("bad", link)

    def test_dependencies(self):
        t = self.task()
        child = self.task("child", depends_on=[t["id"]])
        with self.assertRaises(ValueError):
            self.s.reserve(child["id"], 1)
        with self.assertRaises(ValueError):
            self.task("future", depends_on=["missing"])

    def test_reopen_and_version(self):
        task = self.task()
        new = Store(self.home)
        self.addCleanup(new.close)
        self.assertEqual(new.task(task["id"]), task)
        self.assertEqual(new.instance, self.s.instance)
        self.assertEqual(new.sql("PRAGMA user_version").fetchone()[0], 4)
        self.assertEqual(new.sql("PRAGMA quick_check").fetchone()[0], "ok")
        self.assertEqual((self.home / "state.sqlite3").stat().st_mode & 0o777, 0o600)

    def test_failed_grant_rolls_back_task_and_can_be_retried(self):
        import sqlite3

        before = self.s.revision()
        self.s.sql("""CREATE TEMP TRIGGER fail_grant BEFORE INSERT ON events
                      WHEN NEW.kind='auto_grant' BEGIN SELECT RAISE(ABORT, 'stop'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.task(mode="write", paths=["states.json"])
        self.assertEqual(self.s.revision(), before)
        self.assertEqual(self.s.rows("SELECT * FROM tasks"), [])
        self.assertEqual(self.s.rows("SELECT * FROM grants"), [])
        self.s.sql("DROP TRIGGER fail_grant")
        granted = self.task(mode="write", paths=["states.json"])
        self.assertTrue(Path(granted["checkout"]).is_dir())
        self.assertEqual(self.task(mode="write", paths=["states.json"])["id"], granted["id"])

    def test_failed_reservation_leaves_no_slot_or_notification(self):
        import sqlite3

        task = self.task()
        revision = (self.home / "notify/revision").read_bytes()
        self.s.sql("""CREATE TEMP TRIGGER fail_start BEFORE INSERT ON events
                      WHEN NEW.kind='starting' BEGIN SELECT RAISE(ABORT, 'stop'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.s.reserve(task["id"], task["revision"])
        self.assertEqual(self.s.task(task["id"]), task)
        self.assertEqual(self.s.rows("SELECT * FROM sessions"), [])
        self.assertEqual((self.home / "notify/revision").read_bytes(), revision)
        self.s.sql("DROP TRIGGER fail_start")
        attempt = self.s.reserve(task["id"], task["revision"])
        self.assertEqual(self.s.task(task["id"])["attempt_id"], attempt["id"])
