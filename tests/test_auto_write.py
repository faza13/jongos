import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, jobs, mcp
from ork.operations import approve_scope
from ork.store import Store, git
from tests.test_store import Base


class AutoWrite(Base):
    def setUp(self):
        super().setUp()
        self.notes = self.home.parent / "notes"
        self.notes.mkdir()
        (self.notes / "file.txt").write_text("initial")
        self.s.register("notes", self.notes, no_git=True)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            self.lead = hc.start(self.s, self.home, "")
        self.actions = mcp.tools(self.s, self.lead["id"])
        self.create = self.actions["create_task"][1]

    def test_mcp_creates_automatic_grant_for_both_kinds_then_worker_reviews(self):
        for alias, file in [("ui", "states.json"), ("notes", "file.txt")]:
            root = Path(self.s.project(alias)["root"])
            original = (root / file).read_bytes()
            self.assertNotIn("mode", self.s.project(alias))
            t = self.create(alias, alias, "docs", "Update file", mode="write", paths=[file])
            self.assertEqual(t["approval"], "automatic")
            self.assertEqual(t["base_sha"], self.s.project_base(alias))
            self.assertEqual(t["paths"], [file])
            checkout = Path(t["checkout"])
            self.assertNotEqual(root, checkout)
            if alias == "ui":
                self.assertEqual(git(checkout, "rev-parse", "--abbrev-ref", "HEAD"), "HEAD")
            with patch("ork.hc.launch", side_effect=lambda s, a: a):
                session = self.actions["dispatch"][1](task_id=t["id"], revision=t["revision"])
            worker = mcp.tools(self.s, session["attempt_id"])
            self.assertNotIn("create_task", worker)
            assignment = worker["assignment"][1]()
            self.assertEqual(assignment["paths"], [file])
            worker["ack"][1](1)
            (checkout / file).write_text("updated\n")
            worker["submit_report"][1](
                alias,
                "PASS",
                "tested",
                t["base_sha"],
                [{"path": file, "line": 1, "finding": "updated"}],
                [{"name": "check content", "result": "PASS"}],
                [],
                [file],
            )
            jobs.review(self.s, t["id"], alias, "checked")
            self.assertEqual((root / file).read_bytes(), original)
            item = next(task for task in dashboard.status(self.s)["tasks"] if task["id"] == t["id"])
            self.assertEqual(
                (item["approval"], item["paths"], item["state"]), ("automatic", [file], "done")
            )
        self.assertFalse((self.notes / ".git").exists())

    def test_mcp_requires_exact_paths_and_rejects_permission_on_reads(self):
        for value in (
            None,
            [],
            "file.txt",
            [None],
            ["../escape"],
            [".git/config"],
            ["*"],
            ["/tmp/a"],
            ["."],
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.create("invalid", "notes", "docs", "update", mode="write", paths=value)
        for alias in ["ui", "notes"]:
            with self.assertRaises(ValueError):
                self.create("read", alias, "read", "review", paths=["file.txt"])
        self.assertEqual(self.s.rows("select * from tasks"), [])
        self.assertEqual(self.s.rows("select * from grants"), [])
        self.assertEqual(list((self.home / "checkouts").glob("*")), [])

    def test_implementation_review_defaults_are_atomic_and_stable(self):
        from ork import limits, reviews

        def create(key, job="DEV", **options):
            return self.create(
                "R", "notes", key, "Edit", "write", job=job, paths=[key + ".py"], **options
            )

        task = create("first")
        self.assertTrue(task["code_review_enabled"])
        self.assertTrue(reviews.status(self.s, task["id"])["enabled"])
        self.assertFalse(create("off", code_review=False)["code_review_enabled"])
        self.assertFalse(create("docs", "DOCS")["code_review_enabled"])
        limits.configure(self.s, {"max_workers": 1})
        self.assertFalse(create("low")["code_review_enabled"])
        limits.configure(self.s, {"max_workers": 2})
        self.assertFalse(create("pair")["code_review_enabled"])
        limits.configure(self.s, {"auto_release": True})
        self.assertTrue(create("reuse", "FE")["code_review_enabled"])
        self.assertEqual(create("first"), task)
        self.assertTrue(create("forced", code_review=True)["code_review_enabled"])
        with self.assertRaises(ValueError):
            create("first", code_review=False)
        with self.assertRaises(ValueError):
            self.create("R", "notes", "read", "Read", code_review=True)
        with self.assertRaises(ValueError):
            create("bad", code_review=1)

    def test_no_checkout_for_read(self):
        t = self.create("R", "ui", "test", "check")
        self.assertEqual(t["mode"], "read")
        self.assertEqual(self.s.reserve(t["id"], 1)["root"], str(self.ui))
        self.assertFalse((self.home / "checkouts").exists())

    def test_failed_prepare_is_atomic_and_retryable(self):
        dirty = self.ui / "untracked.txt"
        dirty.write_text("preserve")
        args = ("dirty", "ui", "qa", "change", "write")
        with self.assertRaisesRegex(ValueError, "dirty|bersih"):
            self.create(*args, paths=["states.json"])
        self.assertFalse(self.s.rows("select * from tasks"))
        self.assertEqual(dirty.read_text(), "preserve")
        dirty.unlink()
        self.assertTrue(Path(self.create(*args, paths=["states.json"])["checkout"]).is_dir())

    def test_concurrent_replay_reuses_grant_and_rejects_scope_change(self):
        args = ("x", "notes", "docs", "update", "write")

        def queue(paths):
            other = Store(self.home)
            try:
                return other.create(*args, paths=paths)
            finally:
                other.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(queue, [["new.md", "file.txt"], ["file.txt", "new.md"]])
        self.assertEqual(a, b)
        self.assertEqual(len(list((self.home / "checkouts").iterdir())), 1)
        self.assertEqual(len(self.s.rows("select * from events where kind='auto_grant'")), 1)
        with self.assertRaises(ValueError):
            self.create(*args, paths=["other.txt"])
        (self.notes / "file.txt").write_text("drift")
        with self.assertRaisesRegex(ValueError, "basis berubah"):
            self.s.reserve(a["id"], 1)

    def test_does_not_upgrade_existing_manual_queue_or_grant(self):
        args = ("old", "api", "docs", "update", "write")
        t = self.s.create(*args)
        with self.assertRaises(ValueError):
            self.create(*args, paths=["states.json"])
        approve_scope(self.s, t["id"], 1, self.s.project_base("api"), ["states.json"])
        with self.assertRaises(ValueError):
            self.create(*args, paths=["other.txt"])
        self.assertEqual(dashboard.status(self.s)["tasks"][0]["approval"], "manual")

    def test_cli_no_project_modes_and_automatic_scoped_queue(self):
        def run(*args):
            return subprocess.check_output(
                [str(hc.ROOT / "bin/ork"), *args],
                text=True,
                env={**os.environ, "ORK_HOME": str(self.home)},
            )

        self.assertNotIn("--mode", run("project", "add", "--help"))
        self.assertNotIn("mode", json.loads(run("project", "add", "ui", str(self.ui))))
        task = json.loads(run("queue", "q", "ui", "qa", "edit", "--path", "states.json"))
        self.assertEqual(task["approval"], "automatic")
        self.assertEqual(task["mode"], "write")
        self.assertTrue(Path(task["checkout"]).is_dir())

    def test_dispatch_rechecks_plain_copy_and_git_detachment(self):
        folder = self.create("n", "notes", "docs", "edit", "write", paths=["file.txt"])
        (Path(folder["checkout"]) / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.s.reserve(folder["id"], 1)
        repo = self.create("g", "ui", "fe", "edit", "write", paths=["states.json"])
        git(Path(repo["checkout"]), "switch", "-c", "test-branch")
        with self.assertRaises(ValueError):
            self.s.reserve(repo["id"], 1)
        self.assertEqual(self.s.rows("SELECT * FROM sessions WHERE task_id IS NOT NULL"), [])

    def test_old_alias_and_manual_grant_migrate_without_changing_history(self):
        import sqlite3

        home = self.home.parent / "v3"
        home.mkdir(mode=0o700)
        with sqlite3.connect(home / "state.sqlite3") as db:
            db.executescript((hc.ROOT / "ork/schema.sql").read_text())
            db.executescript("""
                ALTER TABLE projects ADD COLUMN kind TEXT NOT NULL DEFAULT 'git';
                ALTER TABLE tasks ADD COLUMN job TEXT NOT NULL DEFAULT 'DEV';
                ALTER TABLE sessions ADD COLUMN display_name TEXT;
                PRAGMA user_version=3;
            """)
            db.execute("INSERT INTO projects VALUES ('legacy',?,'read','git')", (str(self.ui),))
            db.execute(
                "INSERT INTO tasks(id,request_id,project,slice_id,title,mode,depends,updated_at,state) VALUES('old','R','legacy','prev','first','write','[]','yesterday','done')"
            )
            db.execute("INSERT INTO grants VALUES('old','saved','[]','/old/checkout')")
        other = Store(home)
        self.addCleanup(other.close)
        self.assertNotIn("mode", other.project("legacy"))
        self.assertEqual(other.task("old")["state"], "done")
        self.assertEqual(
            other.one("SELECT approval FROM grants WHERE task_id='old'")["approval"], "manual"
        )
        self.assertEqual(
            other.create("new", "legacy", "fe", "update", "write", paths=["states.json"])[
                "approval"
            ],
            "automatic",
        )
        self.assertFalse(other.rows("PRAGMA foreign_key_check"))
