import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ork import budgets, catalog, integration_review, lab_data, profiles, recurring, testplan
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
        error = subprocess.CalledProcessError(128, ["git"], stderr=b"sensitive details")
        with patch("ork.store.git", side_effect=error), self.assertRaises(ValueError) as raised:
            self.s.register("extra", self.ui)
        self.assertIn("git rev-parse --show-toplevel", str(raised.exception))
        self.assertNotIn("sensitive", str(raised.exception))


class Rename(Base):
    def test_rename_preserves_history_notes_checkpoint_and_drafts(self):
        task = self.task()
        stage = {"id": "api", "project": "api", "brief": "api"}
        plan = {"stages": [stage, dict(stage, project="ui")]}
        with self.s.tx():
            self.s.change(task["id"], "done", "api")
            self.s.sql("INSERT INTO project_notes VALUES('n','api','rule','api',2,1)")
            for key, data in (
                ("plan:p", plan),
                ("workflow:w", {"draft": plan}),
                ("diff:" + task["id"], {"project": "api", "checkpoint": "api"}),
            ):
                self.s.sql("INSERT INTO metadata VALUES(?,?)", (key, json.dumps(data)))
        history = self.s.task(task["id"])
        before = self.s.revision()
        saved = self.s.rename_project("api", "backend")
        self.assertEqual(saved, {"alias": "backend", "kind": "git", "root": str(self.api)})
        self.assertEqual(self.s.revision(), before + 1)
        self.assertEqual(self.s.task(task["id"]), dict(history, project="backend"))
        self.assertEqual(
            self.s.one("SELECT project,text FROM project_notes"),
            {"project": "backend", "text": "api"},
        )
        for key in ("plan:p", "workflow:w"):
            data = json.loads(self.s.one("SELECT value FROM metadata WHERE key=?", key)["value"])
            self.assertEqual(
                data.get("draft", data)["stages"],
                [dict(stage, project="backend"), dict(stage, project="ui")],
            )
        receipt = self.s.one("SELECT value FROM metadata WHERE key=?", "diff:" + task["id"])
        self.assertEqual(json.loads(receipt["value"]), {"project": "backend", "checkpoint": "api"})
        self.assertEqual(self.s.rows("PRAGMA foreign_key_check"), [])
        self.assertEqual(self.s.sql("PRAGMA foreign_keys").fetchone()[0], 1)
        with self.assertRaises(ValueError):
            self.s.project("api")
        self.assertEqual(self.task("new", project="backend")["project"], "backend")

    def test_rename_moves_settings_without_changing_pins(self):
        tool = {
            "id": "all",
            "argv": ["python", "api"],
            "required": True,
            "integration": True,
            "expected": "api",
        }
        catalog.approve(self.s, "api", {"project": "api", "revision": 0, "tools": [tool]})
        integration_review.policy(self.s, "api", enable="api:all@1")
        profiles.save(self.s, "qa", "api", [], tools=["api:all@1"])
        recurring.create(self.s, "daily", "api", "api", 60)
        budgets.set_limit(self.s, "project", "api", 123)
        self.s.sql(
            "INSERT INTO metadata VALUES('verification:api',?)",
            (json.dumps({"version": 2, "rules": []}),),
        )
        self.s.rename_project("api", "svc")
        self.assertTrue(integration_review.policy(self.s, "svc")["enabled"])
        self.assertEqual(profiles.selected(self.s, "qa@1", "svc")["tools"], ["svc:all@1"])
        self.assertEqual(testplan._rules(self.s, "svc")["version"], 2)
        self.assertEqual(self.s.one("SELECT key FROM token_budgets")["key"], "svc")
        schedule = self.s.one("SELECT * FROM recurring")
        recurring._check(self.s, schedule)
        self.assertEqual(
            (schedule["project"], schedule["brief"], schedule["paused"]), ("svc", "api", 0)
        )
        self.api.rename(self.api.parent / "moved")
        self.api.mkdir()
        (self.api / ".git").mkdir()
        self.s.rename_project("svc", "other")
        with self.assertRaisesRegex(ValueError, "Lokasi alat"):
            catalog.reviewed(self.s, "other")
        with self.assertRaisesRegex(ValueError, "Proyek berubah"):
            recurring._check(self.s, self.s.one("SELECT * FROM recurring"))

    def test_rename_rejects_invalid_reserved_busy_or_stale_targets(self):
        for alias in ("", "a/b", "a b", "-api", "a" * 81, "api", "ui"):
            with self.subTest(alias=alias), self.assertRaises(ValueError):
                self.s.rename_project("api", alias)
        self.s.remove_project("ui")
        for old, new in (("api", "ui"), ("ui", "new")):
            with self.assertRaises(ValueError):
                self.s.rename_project(old, new)
        for method, args in (
            (self.s.rename_project, ("api", "new")),
            (self.s.remove_project, ("api",)),
        ):
            with self.assertRaisesRegex(ValueError, "Folder proyek berubah"):
                method(*args, expected_root=str(self.ui))
        self.s.sql("INSERT INTO sessions(id,root) VALUES('lead',?)", (str(self.api),))
        with self.assertRaisesRegex(ValueError, "sesi"):
            self.s.rename_project("api", "new")
        self.s.sql("UPDATE sessions SET active=0")
        self.s.sql("INSERT INTO metadata VALUES('diff-pending:api','{}')")
        with self.assertRaisesRegex(ValueError, "pemulihan"):
            self.s.rename_project("api", "new")
        self.s.sql("DELETE FROM metadata WHERE key='diff-pending:api'")
        self.task()
        with self.assertRaisesRegex(ValueError, "belum selesai"):
            self.s.rename_project("api", "new")
        self.assertEqual(self.s.projects(), [self.s.project("api")])

    def test_rename_rollback_during_git_push_and_retry(self):
        self.s.sql(
            "CREATE TABLE git_drafts(request_id TEXT, project TEXT REFERENCES projects, body TEXT)"
        )
        draft = {"project": "api", "branch": "api", "state": "pushing"}
        self.s.sql("INSERT INTO git_drafts VALUES('r','api',?)", (json.dumps(draft),))
        budgets.set_limit(self.s, "project", "api", 123)
        revision = self.s.revision()
        with self.assertRaisesRegex(ValueError, "pengiriman"):
            self.s.rename_project("api", "svc")
        self.assertEqual(self.s.revision(), revision)
        self.assertEqual(self.s.one("SELECT key FROM token_budgets")["key"], "api")
        self.assertEqual(self.s.project("api")["root"], str(self.api))
        draft["state"] = "pushed"
        self.s.sql("UPDATE git_drafts SET body=?", (json.dumps(draft),))
        self.s.rename_project("api", "svc")
        self.assertEqual(
            json.loads(self.s.one("SELECT body FROM git_drafts WHERE project='svc'")["body"]),
            dict(draft, project="svc"),
        )

    def test_cli_rename_plain_folder_with_spaces(self):
        root = self.api.parent / "My docs"
        root.mkdir()
        (root / "note").write_text("docs")
        registered = self.s.register("docs", root, no_git=True)
        launcher = Path(__file__).resolve().parents[1] / "bin/ork.py"
        result = subprocess.check_output(
            [
                sys.executable,
                "-I",
                launcher,
                "--home",
                self.home,
                "project",
                "rename",
                "--expected-root",
                root,
                "--",
                "docs",
                "docs.v2",
            ]
        )
        self.assertEqual(json.loads(result), dict(registered, alias="docs.v2"))
        self.assertEqual((root / "note").read_text(), "docs")
        self.assertEqual(self.s.inspect_project(root)["alias"], "docs.v2")

    def test_rename_only_carries_current_lab_approvals(self):
        for scenario, identity in (
            ("valid", lab_data._identity(self.s, "api")),
            ("retired", "expired"),
        ):
            review = {
                "project": "api",
                "kind": "application",
                "scenario_id": scenario,
                "identity": identity,
            }
            self.s.sql(
                "INSERT INTO metadata VALUES(?,?)", ("lab-review:" + scenario, json.dumps(review))
            )
        self.s.rename_project("api", "backend")
        self.assertEqual(
            [i["scenario_id"] for i in lab_data.regressions(self.s, "backend")], ["valid"]
        )
