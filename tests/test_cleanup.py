import argparse
import json
import shutil
from pathlib import Path
from unittest.mock import patch

from ork import cleanup, jobs
from tests.test_store import Base
from tests.test_worktrees import git


class Cleanup(Base):
    def setUp(self):
        super().setUp()
        self.parser = argparse.ArgumentParser(prog="ork")
        cleanup.add_commands(self.parser.add_subparsers(dest="cmd", required=True))
        self.source = self.home.parent / "folder sumber"
        self.source.mkdir()
        (self.source / "note").write_text("awal")
        (self.source / ".hidden").write_text("abc")
        self.s.register("notes", self.source, no_git=True)

    def command(self, *args):
        parsed = self.parser.parse_args(["cleanup", *args])
        self.assertEqual(parsed.cmd, "cleanup")
        return json.loads(json.dumps(cleanup.handle(self.s, parsed)))

    def apply(self, plan, *ids):
        flags = [option for tid in ids for option in ("--id", tid)]
        return self.command("--apply", "--confirm", plan["digest"], *flags)

    def checkout(self, key="one", alias="notes", state="cancelled"):
        filename = "note" if alias == "notes" else "states.json"
        task = self.s.create(key, alias, key, "Test", "write", paths=[filename])
        if state:
            with self.s.tx():
                self.s.change(task["id"], state, "Fixture")
        return task["id"], Path(task["checkout"])

    def assert_protected(self, tid):
        plan = self.command("--preview")
        item = next(i for i in plan["checkouts"] if i["id"] == tid)
        self.assertFalse(item["removable"], item)
        self.assertTrue(item["reason"])
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        return item

    def test_preview_and_selection_preserve_session_report_grant_and_other_work(self):
        tid, folder = self.checkout(state=None)
        session = self.s.reserve(tid, 1)
        worker = jobs.Agent(self.s, session["id"])
        worker.ack(1)
        worker.submit_report(
            "pass",
            "PASS",
            "OK",
            session["base_sha"],
            [],
            [{"name": "test", "result": "PASS"}],
            [],
            [],
        )
        jobs.review(self.s, tid, "pass", "Reviewed")
        self.assert_protected(tid)
        with self.s.tx():
            self.s.sql("UPDATE sessions SET active=0 WHERE id=?", (session["id"],))
            self.s.event(tid, "closed", session["id"])
        other, worktree = self.checkout("git", "api", "failed")
        before = {
            k: self.s.rows(f"SELECT * FROM {k}") for k in ("sessions", "reports", "tasks", "grants")
        }
        events = self.s.rows("SELECT * FROM events ORDER BY id")
        plan = self.command()
        self.assertEqual(plan, self.command("--preview"))
        self.assertEqual(self.s.rows("SELECT * FROM events ORDER BY id"), events)
        self.assertEqual(plan["mode"], "preview")
        self.assertEqual(plan["sessions"][0]["id"], session["id"])
        self.assertFalse(plan["sessions"][0]["active"])
        self.assertFalse(plan["sessions"][0]["removable"])
        self.assertRegex(plan["digest"], r"^[0-9a-f]{64}$")
        sizes = {i["id"]: i["size_bytes"] for i in plan["checkouts"]}
        self.assertEqual(sizes[tid], 7)
        self.assertEqual(sizes[other], sum(p.stat().st_size for p in worktree.iterdir()))
        self.assertEqual(plan["reclaimable_bytes"], sum(sizes.values()))
        with self.assertRaises(ValueError):
            self.apply(plan, session["id"])
        result = self.apply(plan, tid)
        self.assertEqual(
            result,
            {"mode": "apply", "digest": plan["digest"], "removed": [tid], "removed_bytes": 7},
        )
        self.assertFalse(folder.exists())
        self.assertTrue(worktree.is_dir())
        self.assertEqual((self.source / "note").read_text(), "awal")
        for table, rows in before.items():
            self.assertEqual(self.s.rows(f"SELECT * FROM {table}"), rows)
        history = self.s.rows("SELECT * FROM events ORDER BY id")
        self.assertEqual(history[:-2], events)
        self.assertEqual(
            [e["kind"] for e in history[-2:]], ["cleanup_requested", "cleanup_removed"]
        )
        self.assertIn(plan["digest"], history[-1]["summary"])
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        shutil.copytree(self.source, folder)
        self.assertEqual([i["id"] for i in self.command()["checkouts"]], [other])
        self.assertTrue(folder.is_dir())

    def test_remove_worktree_and_copy_together_without_pruning_other_worktrees(self):
        tid, path = self.checkout("first", "api")
        _, keep = self.checkout("other", "api")
        folder_id, folder = self.checkout()
        original = (self.api / "states.json").read_bytes()
        plan = self.command()
        result = self.apply(plan, tid, folder_id)
        self.assertEqual(result["removed"], [tid, folder_id])
        self.assertFalse(path.exists())
        self.assertFalse(folder.exists())
        listing = git(self.api, "worktree", "list", "--porcelain")
        self.assertNotIn(str(path), listing)
        self.assertIn(str(keep), listing)
        self.assertIn(str(self.api), listing)
        self.assertEqual((self.api / "states.json").read_bytes(), original)
        self.assertEqual(git(self.api, "status", "--porcelain"), "")

    def test_reject_missing_duplicate_unknown_and_mixed_ids_before_removal(self):
        tid, path = self.checkout()
        blocked, _ = self.checkout("other", state="blocked")
        plan = self.command()
        for args in [
            ["--apply"],
            ["--apply", "--id", tid],
            ["--apply", "--confirm", plan["digest"]],
            ["--id", tid],
            ["--preview", "--confirm", plan["digest"]],
            ["--apply", "--id", tid, "--confirm", "abc"],
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.command(*args)
        for extra in (tid, "unknown", blocked, "../data", "*"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.apply(plan, tid, extra)
        self.assertTrue(path.is_dir())
        self.assertFalse(self.s.rows("SELECT id FROM events WHERE kind LIKE 'cleanup_%'"))

    def test_active_worker_coordinator_and_intermediate_review_protect_checkout(self):
        tid, path = self.checkout(state=None)
        self.assert_protected(tid)
        session = self.s.reserve(tid, 1)
        with self.s.tx():
            self.s.change(tid, "done", "Reported")
        self.assertTrue(self.command()["sessions"][0]["active"])
        self.assert_protected(tid)
        with self.s.tx():
            self.s.sql("UPDATE sessions SET active=0")
            self.s.change(tid, "review", "Review")
        self.assert_protected(tid)
        with self.s.tx():
            self.s.change(tid, "done", "Done")
            self.s.sql("INSERT INTO sessions(id,root) VALUES('lead',?)", (str(path / "sub"),))
        self.assert_protected(tid)
        self.assertTrue(self.s.binding("lead")["active"])
        self.assertEqual(self.s.task(tid)["attempt_id"], session["id"])
        self.assertTrue(path.is_dir())

    def test_stale_preview_transitive_dependencies_and_integration_group(self):
        tid, path = self.checkout(state="done")
        mid = self.s.create("two", "notes", "mid", "Read", depends_on=[tid])
        with self.s.tx():
            self.s.change(mid["id"], "done", "Done")
        plan = self.command()
        end = self.s.create("three", "ui", "end", "Read", depends_on=[mid["id"]])
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assert_protected(tid)
        with self.s.tx():
            self.s.change(end["id"], "cancelled", "Cancelled")
        sibling = self.s.create("one", "ui", "integration", "Test", "write")
        self.assert_protected(tid)
        with self.s.tx():
            self.s.change(sibling["id"], "done", "Done")
        self.apply(self.command(), tid)
        self.assertFalse(path.exists())

    def test_new_session_after_confirmation_stops_removal(self):
        tid, path = self.checkout()
        plan = self.command()
        self.s.sql("""CREATE TEMP TRIGGER reserve_after_confirmation AFTER INSERT ON events
            WHEN NEW.kind='cleanup_requested' BEGIN
            INSERT INTO sessions(id,root) SELECT 'lead',checkout FROM grants WHERE task_id=NEW.task_id;
            END""")
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertEqual(self.s.binding("lead")["root"], str(path))
        self.assertEqual((path / "note").read_text(), "awal")
        self.assert_protected(tid)

    def test_invalid_dependency_record_blocks_cleanup(self):
        tid, path = self.checkout()
        plan = self.command()
        other = self.task("read")
        self.s.sql("UPDATE tasks SET depends='[null]' WHERE id=?", (other["id"],))
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertTrue(path.is_dir())

    def test_copy_and_source_changes_and_replaced_directory_invalidate_preview(self):
        tid, path = self.checkout()
        plan = self.command()
        (path / "note").write_text("edit")
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertEqual(self.assert_protected(tid)["size_bytes"], 7)
        self.assertEqual(self.command()["reclaimable_bytes"], 0)
        self.assertEqual((path / "note").read_text(), "edit")
        (path / "note").write_text("awal")
        (self.source / ".hidden").unlink()
        self.assert_protected(tid)
        (self.source / ".hidden").write_text("abc")
        plan = self.command()
        path.rename(self.home / "old")
        shutil.copytree(self.source, path)
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertTrue(path.exists())

    def test_only_exact_managed_paths_without_links_are_inspected(self):
        tid, path = self.checkout()
        orphan = path.parent / "orphan"
        shutil.copytree(self.source, orphan)
        self.s.sql("UPDATE grants SET checkout=?", (str(orphan),))
        self.assertIsNone(self.assert_protected(tid)["size_bytes"])
        self.s.sql("UPDATE grants SET checkout=?", (str(self.source),))
        self.assertIsNone(self.assert_protected(tid)["size_bytes"])
        self.s.sql("UPDATE grants SET checkout=?", (str(path),))
        (path / "link").symlink_to(self.source)
        self.assertIsNone(self.assert_protected(tid)["size_bytes"])
        (path / "link").unlink()
        (path / "link").hardlink_to(self.source / "note")
        self.assertIsNone(self.assert_protected(tid)["size_bytes"])
        (path / "link").unlink()
        path.rename(self.home / "saved")
        path.symlink_to(self.source)
        self.assertIsNone(self.assert_protected(tid)["size_bytes"])
        path.unlink()
        self.assert_protected(tid)
        (self.home / "saved").rename(path)
        parent = path.parent
        parent.rename(self.home / "saved")
        parent.symlink_to(self.home / "saved")
        self.assertIsNone(self.assert_protected(tid)["size_bytes"])
        for folder in (self.source, orphan, path):
            self.assertEqual((folder / "note").read_text(), "awal")

    def test_git_protects_ignored_staged_untracked_hidden_edits_and_lock(self):
        tid, path = self.checkout(alias="api")
        plan = self.command()
        (path / "untracked").write_text("keep")
        self.assert_protected(tid)
        (self.api / ".git/info/exclude").write_text("untracked\n")
        self.assertEqual(git(path, "status", "--porcelain"), "")
        self.assert_protected(tid)
        (path / "untracked").unlink()
        git(self.api, "worktree", "lock", str(path))
        self.assert_protected(tid)
        git(self.api, "worktree", "unlock", str(path))
        git(path, "update-index", "--assume-unchanged", "states.json")
        (path / "states.json").write_text("keep")
        self.assert_protected(tid)
        git(path, "update-index", "--no-assume-unchanged", "states.json")
        self.assert_protected(tid)
        git(path, "add", "states.json")
        self.assert_protected(tid)
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertEqual((path / "states.json").read_text(), "keep")

    def test_git_protects_unmerged_commits_even_after_return_to_base(self):
        tid, path = self.checkout(alias="api")
        plan = self.command()
        base = git(path, "rev-parse", "HEAD")
        git(path, "commit", "--allow-empty", "-qm", "unmerged fixture")
        commit = git(path, "rev-parse", "HEAD")
        self.assert_protected(tid)
        git(path, "-c", "advice.detachedHead=false", "switch", "--quiet", "--detach", base)
        self.assertEqual(git(path, "status", "--porcelain"), "")
        self.assert_protected(tid)
        with self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertIn(commit, git(path, "reflog", "show", "--format=%H"))

    def test_git_rejects_rebound_worktree_and_registered_project(self):
        tid, path = self.checkout(alias="api")
        _, other = self.checkout("other", "ui")
        marker = path / ".git"
        original = marker.read_bytes()
        marker.write_bytes((other / ".git").read_bytes())
        self.assert_protected(tid)
        marker.write_bytes(original)
        admin = self.api / ".git" / "worktrees" / tid
        admin.rename(self.api / ".git" / "saved")
        admin.symlink_to(self.api / ".git" / "saved")
        self.assert_protected(tid)
        admin.unlink()
        (self.api / ".git" / "saved").rename(admin)
        self.s.register("another", path)
        self.assert_protected(tid)
        self.assertTrue(path.is_dir())
        self.assertTrue(other.is_dir())

    def test_recheck_between_items_preserves_new_work_and_partial_audit(self):
        first, deleted = self.checkout()
        next_id, keep = self.checkout("next")
        plan = self.command()
        real_remove = shutil.rmtree

        def edit_after_first(*args, **kwargs):
            real_remove(*args, **kwargs)
            (keep / "note").write_text("baru")

        with patch("shutil.rmtree", side_effect=edit_after_first), self.assertRaises(ValueError):
            self.apply(plan, first, next_id)
        self.assertFalse(deleted.exists())
        self.assertEqual((keep / "note").read_text(), "baru")
        self.assertEqual(
            self.s.rows("SELECT task_id,kind FROM events WHERE kind LIKE 'cleanup_%' ORDER BY id")[
                -2:
            ],
            [
                {"task_id": first, "kind": "cleanup_removed"},
                {"task_id": next_id, "kind": "cleanup_failed"},
            ],
        )

    def test_filesystem_failure_is_reported_and_can_be_retried(self):
        tid, path = self.checkout()
        plan = self.command()
        with patch("shutil.rmtree", side_effect=PermissionError), self.assertRaises(ValueError):
            self.apply(plan, tid)
        self.assertTrue(path.exists())
        self.assertEqual(
            self.s.one("SELECT task_id FROM events WHERE kind='cleanup_failed'")["task_id"], tid
        )
        self.apply(self.command(), tid)
        self.assertFalse(path.exists())
