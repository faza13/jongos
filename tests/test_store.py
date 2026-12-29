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
