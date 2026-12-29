from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, mcp
from ork.operations import approve_scope
from ork.store import Store
from tests.test_store import Base


class RepairQueue(Base):
    def setUp(self):
        super().setUp()
        with patch("ork.hc.launch", side_effect=lambda _s, a: a):
            self.lead = hc.start(self.s, self.home, "")
        self.actions = mcp.tools(self.s, self.lead["id"])
        self.task_id = self.task("legacy", mode="write")["id"]

    def test_replay_points_to_original_request_instead_of_a_new_slice(self):
        with self.assertRaisesRegex(ValueError, self.task_id + ".*dispatch.*revision 1"):
            self.task("legacy", mode="write", paths=["states.json"])
        self.assertEqual(self.task("legacy", mode="write")["id"], self.task_id)
        self.assertFalse(self.s.rows("select * from grants"))

    def test_unscoped_write_can_resume_only_once_under_its_existing_id(self):
        task = dashboard.status(self.s)["tasks"][0]
        self.assertEqual(task["approval"], "needs_scope")
        run = self.actions["dispatch"][1]
        with self.assertRaisesRegex(ValueError, "paths"):
            run(task_id=self.task_id, revision=1)
        with patch("ork.hc.launch", side_effect=lambda _s, a: a) as launch:
            res = run(task_id=self.task_id, revision=1, paths=["states.json"])
            with self.assertRaises(ValueError):
                run(task_id=self.task_id, revision=1, paths=["states.json"])
            launch.assert_called_once()
        self.assertEqual(res["task_id"], self.task_id)
        agent = mcp.tools(self.s, res["attempt_id"])
        self.assertNotIn("dispatch", agent)
        self.assertEqual(agent["assignment"][1]()["paths"], ["states.json"])
        self.assertEqual(len(self.s.rows("select * from tasks")), 1)
        row = dashboard.status(self.s)["tasks"][0]
        self.assertEqual(row["approval"], "automatic")
        self.assertNotEqual(Path(row["checkout"]), self.api)
        self.assertEqual(len(self.s.rows("select * from events where kind='auto_grant'")), 1)

    def test_invalid_repair_cannot_change_a_task(self):
        read = self.task("read")["id"]
        blocked = self.task("dep", mode="write", depends_on=[read])["id"]
        for tid, rev, paths in [
            (read, 1, ["states.json"]),
            (blocked, 1, ["states.json"]),
            (self.task_id, 2, ["states.json"]),
            (self.task_id, 1, []),
            (self.task_id, 1, ["../out"]),
            (self.task_id, 1, [".git/config"]),
        ]:
            with self.subTest(tid=tid, paths=paths), self.assertRaises(ValueError):
                hc.dispatch(self.s, tid, rev, paths=paths)
        self.assertFalse(self.s.rows("select * from grants"))
        self.assertEqual(self.s.task(self.task_id)["state"], "queued")
        self.assertEqual(list((self.home / "checkouts").glob("*")), [])

    def test_repair_does_not_expand_existing_manual_or_automatic_grants(self):
        approved = approve_scope(
            self.s, self.task_id, 1, self.s.project_base("api"), ["states.json"]
        )
        auto = self.task("new", mode="write", paths=["states.json"])["id"]
        for tid in (auto, self.task_id):
            with self.assertRaises(ValueError):
                hc.dispatch(self.s, tid, 1, paths=["other.txt"])
        self.assertEqual(approved, self.s.one("select * from grants where task_id=?", self.task_id))

    def test_race_for_same_task_starts_one_process(self):
        def run(_):
            s = Store(self.home)
            try:
                return hc.dispatch(s, self.task_id, 1, paths=["states.json"])
            except ValueError:
                return None
            finally:
                s.close()

        with (
            patch("ork.hc.launch", side_effect=lambda _s, a: a) as launch,
            ThreadPoolExecutor(2) as pool,
        ):
            self.assertEqual(sum(bool(x) for x in pool.map(run, range(2))), 1)
            launch.assert_called_once()
        self.assertEqual(len(self.s.rows("select * from grants")), 1)
        self.assertEqual(len(list((self.home / "checkouts").iterdir())), 1)
