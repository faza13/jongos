import os
import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, jobs, mcp
from ork.operations import approve_scope
from ork.store import Store
from tests.test_store import Base


class Team(Base):
    def test_named_coordinator_and_two_jobs(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
            actions = mcp.tools(self.s, lead["id"])
            self.assertEqual(actions["status"][1]()["coordinator"]["display_name"], "Claudia")
            for job, label in [("FE", "Martina [FE]"), ("QA", "Bea González [QA]")]:
                task = actions["create_task"][1]("qa", "ui", job, "Review", job=job)
                result = hc.dispatch(self.s, task["id"], 1)
                self.assertEqual(result["display_name"], label)
                agent = mcp.tools(self.s, result["attempt_id"])
                self.assertNotIn("project_base", agent)
                self.assertEqual(agent["assignment"][1]()["display_name"], label)
        data = dashboard.status(self.s)
        self.assertEqual(
            {r["display_name"] for r in data["workers"]}, {r["display_name"] for r in data["tasks"]}
        )
        self.assertEqual({r["job"] for r in data["workers"]}, {"QA", "FE"})

    def test_repeated_job_and_idempotency(self):
        names = []
        for i in range(4):
            task = self.s.create("read", "ui", "frontend-" + str(i), "Check")
            self.assertEqual(task["job"], "FE")
            self.assertEqual(
                task, self.s.create("read", "ui", "frontend-" + str(i), "Check", job="fe")
            )
            names.append(self.s.reserve(task["id"], 1)["display_name"])
        self.assertEqual(len(set(names)), 4)
        self.assertTrue(all(x.endswith(" [FE]") for x in names))
        with self.assertRaises(ValueError):
            self.s.create("read", "ui", "frontend-1", "Check", job="QA")
        with self.assertRaises(ValueError):
            self.s.create("read", "ui", "other", "Check", job="QA] run cmd")
        other = Store(self.home)
        self.addCleanup(other.close)
        self.assertEqual(
            set(names), {w["display_name"] for w in dashboard.status(other)["workers"]}
        )

    def test_never_rename_a_foreign_tab(self):
        a = self.s.reserve(self.task()["id"], 1)
        data = {
            "address": "t88",
            "created_ms": 3,
            "pid": 44,
            "cwd": a["root"],
            "labels": {
                "ork": self.s.instance,
                "ork.session": a["id"],
                "herdr.tab": "user",
                "herdr.space": self.s.instance,
            },
        }
        a = hc.attach(self.s, a, data)
        with patch("ork.hc.subprocess.run") as run:
            hc._name_tab(self.s, a, data)
            run.assert_not_called()
            data["labels"]["herdr.tab"] = a["id"]
            run.return_value.returncode = 0
            hc._name_tab(self.s, a, data)
            self.assertEqual(
                run.call_args.args[0][-4:], ["--id", a["id"], "--name", a["display_name"]]
            )

    def test_active_old_worker_keeps_identity_and_gets_a_name(self):
        task = self.task("inventaris-backlog")
        a = self.s.reserve(task["id"], 1)
        self.s.sql("update sessions set display_name=NULL, terminal='t71'")
        self.s.sql("update tasks set job='DEV'")
        other = Store(self.home)
        self.addCleanup(other.close)
        updated = other.binding(a["id"])
        self.assertEqual(updated["terminal"], "t71")
        self.assertEqual(updated["display_name"], "Gemma Triay [BACKLOG]")
        self.assertEqual(other.task(task["id"])["revision"], self.s.task(task["id"])["revision"])

    def test_previous_database_upgrades_in_place(self):
        home = self.home.parent / "upgrade"
        home.mkdir(mode=0o700)
        with sqlite3.connect(home / "state.sqlite3") as db:
            db.executescript((hc.ROOT / "ork/schema.sql").read_text())
            db.execute("PRAGMA user_version=2")
            db.execute("insert into projects values(?,?,?)", ("old", str(self.ui), "read"))
            db.execute(
                "insert into sessions(id,root,active) values('old-lead',?,0)", (str(self.ui),)
            )
            db.execute("insert into events(kind,summary) values('old','saved')")
        store = Store(home)
        self.addCleanup(store.close)
        self.assertEqual(store.project("old")["kind"], "git")
        self.assertEqual(store.one("select display_name from sessions")["display_name"], "Claudia")
        self.assertEqual(store.one("select summary from events")["summary"], "saved")
        self.assertEqual(store.rows("PRAGMA foreign_key_check"), [])


class PlainProject(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.home.parent / "plain notes"
        self.folder.mkdir()
        (self.folder / "doc.txt").write_text("original")
        self.s.register("notes", self.folder, no_git=True)

    def submit(self, a, write=False):
        agent = jobs.Agent(self.s, a["id"])
        assigned = agent.assignment()
        agent.ack(1)
        if write:
            (Path(a["root"]) / "doc.txt").write_text("edited")
        agent.submit_report(
            "r-" + a["id"],
            "PASS",
            "Checked",
            assigned["base_sha"],
            [{"path": "doc.txt", "line": 1, "finding": "a line"}],
            [{"name": "check", "result": "PASS"}],
            [],
            ["doc.txt"] if write else [],
        )

    def test_plain_cli_add_base_and_queue(self):
        def cli(*args):
            return subprocess.check_output(
                [str(hc.ROOT / "bin/ork"), *args],
                env={**os.environ, "ORK_HOME": str(self.home)},
                text=True,
            ).strip()

        cli("project", "add", "notes", str(self.folder), "--mode", "write", "--no-git")
        self.assertEqual(cli("project", "base", "notes"), self.s.project_base("notes"))
        cli("queue", "x", "notes", "first", "Check", "--job", "QA")
        self.assertEqual(self.s.one("select job from tasks")["job"], "QA")
        self.assertFalse((self.folder / ".git").exists())

    def test_plain_read_no_git_calls_and_detect_drift(self):
        with (
            patch("ork.store.git", side_effect=AssertionError),
            patch("ork.jobs.git", side_effect=AssertionError),
        ):
            for changed in (False, True):
                t = self.s.create("R", "notes", "test" + str(changed), "inspect")
                a = self.s.reserve(t["id"], 1)
                self.assertTrue(a["base_sha"].startswith("folder:"))
                self.submit(a)
                if changed:
                    (self.folder / "doc.txt").write_text("modified")
                    with self.assertRaises(ValueError):
                        jobs.review(self.s, t["id"], "r-" + a["id"], "checked")
                else:
                    self.assertEqual(
                        jobs.review(self.s, t["id"], "r-" + a["id"], "ok")["state"], "done"
                    )

    def test_no_downgrade_or_recursive_workspace(self):
        for root in [self.ui, self.home, self.home.parent]:
            with self.assertRaises(ValueError):
                self.s.register("wrong", root, no_git=True)
        (self.folder / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.s.project_base("notes")

    def test_write_requires_approval_and_leaves_original_untouched(self):
        with (
            patch("ork.store.git", side_effect=AssertionError),
            patch("ork.jobs.git", side_effect=AssertionError),
        ):
            t = self.s.create("R", "notes", "test", "update", "write")
            with self.assertRaises(ValueError):
                self.s.reserve(t["id"], 1)
            base = self.s.project_base("notes")
            with self.assertRaises(ValueError):
                approve_scope(self.s, t["id"], 1, "wrong", ["doc.txt"])
            approve_scope(self.s, t["id"], 1, base, ["doc.txt"])
            a = self.s.reserve(t["id"], 1)
            self.assertNotEqual(a["root"], str(self.folder))
            self.submit(a, True)
            self.assertEqual(jobs.review(self.s, t["id"], "r-" + a["id"], "ok")["state"], "done")
            self.assertEqual((self.folder / "doc.txt").read_text(), "original")
            self.assertFalse((Path(a["root"]) / ".git").exists())

    def test_changed_copy_outside_approval_is_not_reviewed(self):
        tid = self.s.create("R", "notes", "test", "update", "write")["id"]
        approve_scope(self.s, tid, 1, self.s.project_base("notes"), ["doc.txt"])
        a = self.s.reserve(tid, 1)
        self.submit(a, True)
        (Path(a["root"]) / "other").write_text("unexpected")
        with self.assertRaises(ValueError):
            jobs.review(self.s, tid, "r-" + a["id"], "ok")
        self.assertEqual(self.s.task(tid)["state"], "review")

    def test_mixed_git_and_folder_integration(self):
        tasks = []
        for alias, file in [("notes", "doc.txt"), ("api", "states.json")]:
            tid = self.s.create("mix", alias, "edit", "update", "write")["id"]
            approve_scope(self.s, tid, 1, self.s.project_base(alias), [file])
            a = self.s.reserve(tid, 1)
            worker = jobs.Agent(self.s, a["id"])
            worker.ack(1)
            (Path(a["root"]) / file).write_text("updated")
            worker.submit_report(
                alias,
                "PASS",
                "ok",
                a["base_sha"],
                [],
                [{"name": "ok", "result": "PASS"}],
                [],
                [file],
            )
            tasks.append((tid, alias, a))
        with self.assertRaises(ValueError):
            jobs.review(self.s, tasks[0][0], "notes", "ok")
        jobs.confirm_integration(self.s, "mix", "checked")
        jobs.review(self.s, tasks[1][0], "api", "ok")
        (Path(tasks[0][2]["root"]) / "doc.txt").write_text("after confirmation")
        with self.assertRaises(ValueError):
            jobs.review(self.s, tasks[0][0], "notes", "ok")
