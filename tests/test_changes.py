import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ork import changes, jobs
from ork.store import Store, git
from tests.test_store import Base


class Diff(Base):
    def setUp(self):
        super().setUp()
        self.notes = self.home.parent / "notes"
        self.notes.mkdir()
        (self.notes / "states.json").write_text("awal\n")
        self.s.register("notes", self.notes, no_git=True)
        self.parser = argparse.ArgumentParser(prog="ork")
        changes.add_commands(self.parser.add_subparsers(dest="cmd", required=True))

    def diff(self, *args, store=None):
        options = self.parser.parse_args(["diff", self.tid, *args])
        return json.loads(json.dumps(changes.handle(store or self.s, options)))

    def start(self, alias, *paths):
        task = self.s.create(alias, alias, "edit", "Ubah", "write", paths=list(paths))
        self.tid = task["id"]
        self.base = task["base_sha"]
        self.checkout = Path(task["checkout"])
        self.root = Path(self.s.project(alias)["root"])
        self.worker = jobs.Agent(self.s, self.s.reserve(self.tid, 1)["id"])
        self.worker.ack(1)

    def report(self, *paths):
        self.worker.submit_report(
            self.tid,
            "PASS",
            "OK",
            self.base,
            [],
            [{"name": "tes", "result": "PASS"}],
            [],
            list(paths),
        )

    def reviewed(self, alias):
        self.start(alias, "states.json")
        (self.checkout / "states.json").write_text("hasil\n")
        self.report("states.json")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        return self.diff()["fingerprint"]

    def test_preview_review_and_apply_both_project_kinds(self):
        for alias in ("api", "notes"):
            with self.subTest(alias=alias):
                self.start(alias, "states.json", "src/file baru")
                original = (self.root / "states.json").read_bytes()
                index = self.root / ".git/index"
                if alias == "api":
                    initial_index = index.read_bytes()
                (self.checkout / "states.json").write_text("baru\n")
                (self.checkout / "src").mkdir()
                new = self.checkout / "src/file baru"
                new.write_text("isi")
                new.chmod(0o751)
                self.report("states.json", "src/file baru")
                before = self.diff("--json")
                self.assertFalse(before["can_apply"] or before["can_reject"])
                for action in ("--apply", "--reject"):
                    with self.assertRaises(ValueError):
                        self.diff(action, before["fingerprint"])
                jobs.review(self.s, self.tid, self.tid, "Lulus")
                with self.assertRaises(ValueError):
                    self.diff("--apply", before["fingerprint"])
                view = self.diff()
                self.assertEqual(view, self.diff("--preview"))
                self.assertTrue(view["can_apply"] and view["can_reject"])
                self.assertEqual(view["violations"], [])
                self.assertEqual(view["state"], "done")
                self.assertEqual(view["base_sha"], self.base)
                added, modified = view["files"]
                self.assertEqual((added["path"], added["status"]), ("src/file baru", "added"))
                self.assertIn("+isi", added["diff"])
                self.assertEqual(modified["status"], "modified")
                self.assertIn("+baru\n", modified["diff"])
                self.assertIn("-" + original.decode().splitlines()[0], modified["diff"])
                self.assertFalse((self.root / "src").exists())
                self.assertEqual((self.root / "states.json").read_bytes(), original)
                if alias == "api":
                    self.assertEqual(index.read_bytes(), initial_index)
                result = self.diff("--apply", view["fingerprint"])
                self.assertEqual(result["decision"], "applied")
                self.assertEqual((self.root / "states.json").read_text(), "baru\n")
                self.assertEqual((self.root / "src/file baru").read_text(), "isi")
                self.assertEqual((self.root / "src/file baru").stat().st_mode & 0o777, 0o751)
                self.assertEqual(new.read_text(), "isi")
                if alias == "api":
                    self.assertEqual(index.read_bytes(), initial_index)
                    self.assertEqual(git(self.root, "rev-parse", "HEAD"), self.base)
                else:
                    self.assertFalse((self.root / ".git").exists())
                self.assertFalse(self.diff()["can_apply"])
                with self.assertRaises(ValueError):
                    self.diff("--reject", view["fingerprint"])

    def test_delete_and_binary_are_explicit(self):
        for alias in ("api", "notes"):
            self.start(alias, "states.json", "raw")
            (self.checkout / "states.json").unlink()
            (self.checkout / "raw").write_bytes(b"\0\xff")
            self.report("states.json", "raw")
            jobs.review(self.s, self.tid, self.tid, "Lulus")
            view = self.diff()
            binary, deleted = view["files"]
            self.assertTrue(binary["binary"])
            self.assertEqual(deleted["status"], "deleted")
            self.assertIn("/dev/null", deleted["diff"])
            self.diff("--accept", view["fingerprint"])
            self.assertFalse((self.root / "states.json").exists())
            self.assertEqual((self.root / "raw").read_bytes(), b"\0\xff")

    def test_reject_is_persistent_and_keeps_source_and_checkout(self):
        for alias in ("api", "notes"):
            token = self.reviewed(alias)
            original = (self.root / "states.json").read_bytes()
            self.assertEqual(self.diff("--reject", token)["decision"], "rejected")
            other = Store(self.home)
            self.addCleanup(other.close)
            self.assertEqual(self.diff(store=other)["decision"], "rejected")
            with self.assertRaises(ValueError):
                self.diff("--apply", token, store=other)
            self.assertEqual((self.root / "states.json").read_bytes(), original)
            self.assertEqual((self.checkout / "states.json").read_text(), "hasil\n")
            self.assertEqual(self.s.task(self.tid)["state"], "done")

    def test_stale_bytes_mode_and_revision_block_both_decisions(self):
        for alias in ("api", "notes"):
            token = self.reviewed(alias)
            original = (self.root / "states.json").read_bytes()
            for change in (
                lambda: (self.checkout / "states.json").write_text("ganti\n"),
                lambda: (self.checkout / "states.json").chmod(0o755),
                lambda: self.s.change(self.tid, "done", "Review kedua"),
            ):
                change()
                for action in ("--apply", "--reject"):
                    with self.assertRaises(ValueError):
                        self.diff(action, token)
                next_token = self.diff()["fingerprint"]
                self.assertNotEqual(token, next_token)
                token = next_token
            self.assertEqual((self.root / "states.json").read_bytes(), original)

    def test_out_of_scope_files_listed_and_blocked_even_with_new_token(self):
        for alias in ("api", "notes"):
            old = self.reviewed(alias)
            (self.checkout / "lain").write_text("di luar\n")
            view = self.diff()
            self.assertTrue(view["violations"])
            outside = next(row for row in view["files"] if row["path"] == "lain")
            self.assertTrue(outside["violations"])
            self.assertFalse(view["can_apply"])
            for token in (old, view["fingerprint"]):
                with self.assertRaises(ValueError):
                    self.diff("--apply", token)
            self.assertFalse((self.root / "lain").exists())
            self.assertNotEqual((self.root / "states.json").read_text(), "hasil\n")

    def test_source_edits_block_old_and_fresh_apply(self):
        for alias in ("api", "notes"):
            old = self.reviewed(alias)
            target = self.root / "states.json"
            target.write_text("milik pengguna")
            if alias == "api":
                git(self.root, "add", "states.json")
            view = self.diff()
            self.assertFalse(view["can_apply"])
            for token in (old, view["fingerprint"]):
                with self.assertRaises(ValueError):
                    self.diff("--apply", token)
            self.assertEqual(target.read_text(), "milik pengguna")

    def test_git_ignored_destination_and_hidden_local_edit(self):
        self.start("api", "cache")
        (self.checkout / "cache").write_text("hasil")
        self.report("cache")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        old = self.diff()["fingerprint"]
        (self.api / ".git/info/exclude").write_text("cache\n")
        (self.api / "cache").write_text("penting")
        self.assertEqual(git(self.api, "status", "--porcelain"), "")
        self.assertFalse(self.diff()["can_apply"])
        with self.assertRaises(ValueError):
            self.diff("--apply", old)
        self.assertEqual((self.api / "cache").read_text(), "penting")
        self.reviewed("ui")
        git(self.ui, "update-index", "--assume-unchanged", "states.json")
        (self.ui / "states.json").write_text("lokal")
        self.assertEqual(git(self.ui, "status", "--porcelain"), "")
        self.assertFalse(self.diff()["can_apply"])

    def test_symlink_parent_and_hard_link_never_publish(self):
        for alias in ("api", "notes"):
            self.start(alias, "src/file")
            folder = self.checkout / "src"
            folder.mkdir()
            (folder / "file").write_text("hasil")
            self.report("src/file")
            jobs.review(self.s, self.tid, self.tid, "Lulus")
            old = self.diff()["fingerprint"]
            external = self.home.parent / ("external-" + alias)
            external.mkdir()
            for side in [self.root, self.checkout]:
                if side == self.checkout:
                    folder.rename(self.home.parent / ("backup-" + alias))
                (side / "src").symlink_to(external)
                self.assertFalse(self.diff()["can_apply"])
                with self.assertRaises(ValueError):
                    self.diff("--apply", old)
                self.assertFalse((external / "file").exists())
                (side / "src").unlink()
            folder.mkdir()
            (external / "file").write_text("penting")
            os.link(external / "file", folder / "file")
            self.assertFalse(self.diff()["can_apply"])
            self.assertEqual((external / "file").read_text(), "penting")

    def test_git_head_drift_even_with_clean_source(self):
        from tests.test_worktrees import git as fixture_git

        token = self.reviewed("api")
        fixture_git(self.api, "commit", "--allow-empty", "-qm", "advance fixture")
        self.assertEqual(git(self.api, "status", "--porcelain"), "")
        view = self.diff()
        self.assertTrue(view["violations"])
        for stale in (token, view["fingerprint"]):
            with self.assertRaises(ValueError):
                self.diff("--apply", stale)
        self.assertEqual(git(self.api, "status", "--porcelain"), "")

    def test_different_file_after_review_even_inside_scope_is_blocked(self):
        self.start("notes", "a", "b")
        (self.checkout / "a").write_text("hasil")
        self.report("a")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        old = self.diff()["fingerprint"]
        (self.checkout / "a").rename(self.checkout / "b")
        view = self.diff()
        self.assertFalse(view["can_apply"])
        for token in (old, view["fingerprint"]):
            with self.assertRaises(ValueError):
                self.diff("--apply", token)
        self.assertFalse((self.notes / "b").exists())

    def test_group_integration_survives_first_folder_apply_but_not_new_worker_edits(self):
        tasks = {}
        for alias in ("notes", "api"):
            t = self.s.create("pair", alias, "edit", "Edit", "write", paths=["states.json"])
            worker = jobs.Agent(self.s, self.s.reserve(t["id"], 1)["id"])
            worker.ack(1)
            (Path(t["checkout"]) / "states.json").write_text("lulus")
            worker.submit_report(
                alias,
                "PASS",
                "OK",
                t["base_sha"],
                [],
                [{"name": "tes", "result": "PASS"}],
                [],
                ["states.json"],
            )
            tasks[alias] = t
        jobs.confirm_integration(self.s, "pair", "Gabungan lulus")
        for alias, task in tasks.items():
            jobs.review(self.s, task["id"], alias, "Lulus")
        self.tid = tasks["notes"]["id"]
        checked = Path(tasks["api"]["checkout"]) / "states.json"
        checked.write_text("belum diuji")
        self.assertFalse(self.diff()["can_apply"])
        checked.write_text("lulus")
        self.diff("--apply", self.diff()["fingerprint"])
        self.tid = tasks["api"]["id"]
        checked.write_text("belum diuji")
        self.assertFalse(self.diff()["can_apply"])
        checked.write_text("lulus")
        self.diff("--apply", self.diff()["fingerprint"])
        for root in (self.api, self.notes):
            self.assertEqual((root / "states.json").read_text(), "lulus")

    def test_rollback_when_decision_cannot_be_saved(self):
        self.start("notes", "nested/new", "states.json")
        (self.checkout / "nested").mkdir()
        (self.checkout / "nested/new").write_text("baru")
        (self.checkout / "states.json").unlink()
        self.report("nested/new", "states.json")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        view = self.diff()
        self.s.sql("""CREATE TEMP TRIGGER fail_event BEFORE INSERT ON events
                      BEGIN SELECT RAISE(ABORT, 'gagal'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.diff("--apply", view["fingerprint"])
        self.assertEqual(list(self.root.iterdir()), [self.root / "states.json"])
        self.assertEqual((self.root / "states.json").read_text(), "awal\n")
        self.assertEqual(self.diff(), view)

    def test_rollback_on_second_write(self):
        self.start("api", "states.json", "z")
        (self.checkout / "states.json").write_text("baru")
        (self.checkout / "z").write_text("akhir")
        self.report("states.json", "z")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        view = self.diff()
        link = os.link

        def fail_last(src, dest, **kwargs):
            if Path(dest).name == "z":
                self.assertEqual((self.root / "states.json").read_text(), "baru")
                raise OSError("gagal menulis")
            return link(src, dest, **kwargs)

        with patch("os.link", side_effect=fail_last), self.assertRaises(ValueError):
            self.diff("--apply", view["fingerprint"])
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        self.assertEqual(self.diff(), view)

    def test_concurrent_local_file_is_never_overwritten_even_during_rollback(self):
        token = self.reviewed("notes")
        link = os.link

        def local_change(src, dest, **kwargs):
            if Path(src).suffix == ".new":
                (self.root / "states.json").write_text("perubahan lokal")
            return link(src, dest, **kwargs)

        with patch("os.link", side_effect=local_change), self.assertRaises(ValueError) as error:
            self.diff("--apply", token)
        self.assertEqual((self.root / "states.json").read_text(), "perubahan lokal")
        (backup,) = self.root.glob(".ork-diff-*")
        self.assertIn(str(backup), str(error.exception))
        self.assertEqual(json.loads((backup / "paths.json").read_text()), ["states.json"])
        self.assertEqual((backup / "0.old").read_text(), "awal\n")
        self.assertIsNone(self.diff()["decision"])

    def test_edit_through_open_original_is_preserved(self):
        token = self.reviewed("notes")
        target = self.root / "states.json"
        link = os.link
        with target.open("ab", buffering=0) as local:

            def save_local(src, dest, **kwargs):
                if Path(src).suffix == ".new":
                    local.write(b"suntingan lokal")
                return link(src, dest, **kwargs)

            with patch("os.link", side_effect=save_local), self.assertRaises(ValueError):
                self.diff("--apply", token)
        self.assertEqual(target.read_text(), "awal\nsuntingan lokal")
        self.assertIsNone(self.diff()["decision"])

    def test_active_grant_required_and_review_cannot_be_forged_by_state_alone(self):
        self.tid = self.task()["id"]
        with self.assertRaises(ValueError):
            self.diff()
        self.start("notes", "states.json")
        (self.checkout / "states.json").write_text("hasil")
        self.s.change(self.tid, "done", "Tanpa laporan")
        view = self.diff()
        self.assertFalse(view["can_apply"] or view["can_reject"])
        with self.assertRaises(ValueError):
            self.diff("--apply", view["fingerprint"])
        self.assertEqual((self.root / "states.json").read_text(), "awal\n")

    def test_no_original_moved_on_filesystem_without_hard_links(self):
        token = self.reviewed("notes")
        with patch("os.link", side_effect=OSError("unsupported")), self.assertRaises(ValueError):
            self.diff("--apply", token)
        self.assertEqual((self.root / "states.json").read_text(), "awal\n")
        self.assertEqual(self.diff()["fingerprint"], token)

    def test_hidden_checkout_edit_outside_grant_invalidates_preview(self):
        self.start("api", "new")
        (self.checkout / "new").write_text("hasil")
        self.report("new")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        token = self.diff()["fingerprint"]
        git(self.checkout, "update-index", "--skip-worktree", "states.json")
        (self.checkout / "states.json").write_text("tersembunyi")
        self.assertFalse(self.diff()["can_apply"])
        with self.assertRaises(ValueError):
            self.diff("--apply", token)
        self.assertFalse((self.root / "new").exists())

    def test_fingerprint_covers_content_omitted_from_preview(self):
        self.start("notes", "large")
        file = self.checkout / "large"
        file.write_bytes(b"a" * 300000)
        self.report("large")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        view = self.diff()
        self.assertTrue(view["files"][0]["truncated"])
        self.assertEqual(view["files"][0]["diff"], "")
        file.write_bytes(b"a" * 299999 + b"b")
        with self.assertRaises(ValueError):
            self.diff("--apply", view["fingerprint"])
        self.assertFalse((self.root / "large").exists())

    def test_plain_folder_mode_change_and_independent_local_edit(self):
        self.start("notes", "states.json")
        (self.checkout / "states.json").chmod(0o751)
        self.report("states.json")
        jobs.review(self.s, self.tid, self.tid, "Lulus")
        view = self.diff()
        self.assertEqual(view["files"][0]["after"]["mode"], "0751")
        self.assertEqual(view["files"][0]["diff"], "")
        local = self.root / "unrelated"
        local.write_text("penting")
        with self.assertRaises(ValueError):
            self.diff("--apply", view["fingerprint"])
        self.assertEqual(local.read_text(), "penting")
        local.unlink()
        self.diff("--apply", view["fingerprint"])
        self.assertEqual((self.root / "states.json").stat().st_mode & 0o777, 0o751)

    def review_pair(self, alias, names):
        tasks = []
        for name in names:
            task = self.s.create(
                alias, alias, "edit-" + str(len(tasks)), "Edit", "write", paths=[name]
            )
            worker = jobs.Agent(self.s, self.s.reserve(task["id"], 1)["id"])
            worker.ack(1)
            (Path(task["checkout"]) / name).write_text("hasil " + name)
            worker.submit_report(
                task["id"],
                "PASS",
                "OK",
                task["base_sha"],
                [],
                [{"name": "tes", "result": "PASS"}],
                [],
                [name],
            )
            tasks.append(task)
        self.tid = tasks[0]["id"]
        jobs.confirm_integration(self.s, alias, "Lulus")
        for task in tasks:
            jobs.review(self.s, task["id"], task["id"], "OK")
        return tasks

    def test_joint_apply_blocks_overlap(self):
        # Simulate historical reports accepted before reservation checks existed.
        with patch("ork.conflicts.check", return_value=[]):
            self.review_pair("notes", ("states.json", "states.json"))
        view = self.diff("--group")
        self.assertFalse(view["can_apply"])
        self.assertIn("bertumpang tindih", " ".join(view["violations"]))
        with self.assertRaises(ValueError):
            self.diff("--group", "--apply", view["fingerprint"])
        self.assertEqual((self.notes / "states.json").read_text(), "awal\n")

    def test_joint_apply_same_project_disjoint_paths(self):
        for alias in ("api", "notes"):
            tasks = self.review_pair(alias, ("states.json", "guide.md"))
            single = self.diff()
            self.assertFalse(single["can_apply"])
            with self.assertRaisesRegex(ValueError, "--group"):
                self.diff("--apply", single["fingerprint"])
            view = self.diff("--group")
            with self.assertRaises(ValueError):
                self.diff("--group", "--reject", view["fingerprint"])
            self.assertEqual(set(view["task_ids"]), {t["id"] for t in tasks})
            self.assertEqual(sorted(f["path"] for f in view["files"]), ["guide.md", "states.json"])
            path = Path(tasks[1]["checkout"]) / "guide.md"
            path.write_text("berubah")
            with self.assertRaises(ValueError):
                self.diff("--group", "--apply", view["fingerprint"])
            path.write_text("hasil guide.md")
            self.diff("--group", "--apply", view["fingerprint"])
            for name in ("states.json", "guide.md"):
                self.assertEqual(
                    (Path(self.s.project(alias)["root"]) / name).read_text(), "hasil " + name
                )
            self.tid = tasks[1]["id"]
            self.assertEqual(self.diff()["decision"], "applied")

    def test_restore_checkpoint_after_project_rename(self):
        for alias in ("api", "notes"):
            path = Path(self.s.project(alias)["root"]) / "states.json"
            original = path.read_bytes()
            self.diff("--apply", self.reviewed(alias))
            self.s.sql("UPDATE sessions SET active=0 WHERE task_id=?", (self.tid,))
            self.s.rename_project(alias, alias + "-new")
            self.assertEqual(path.read_text(), "hasil\n")
            plan = self.diff("--rollback")
            self.assertEqual(plan["project"], alias + "-new")
            self.diff("--restore", plan["fingerprint"])
            self.assertEqual(path.read_bytes(), original)

    def test_checkpoint_group_round_trip_and_drift(self):
        for alias in ("notes", "api"):
            root = Path(self.s.project(alias)["root"])
            old = (root / "states.json").read_bytes()
            tasks = self.review_pair(alias, ("states.json", "added"))
            self.diff("--group", "--apply", self.diff("--group")["fingerprint"])
            self.tid = tasks[-1]["id"]
            with closing(Store(self.s.home)) as store:
                plan = self.diff("--rollback", store=store)
            self.assertEqual(len(plan["files"]), 2)
            self.assertTrue(plan["can_restore"])
            (root / "added").write_text("edit lokal")
            self.assertFalse(self.diff("--rollback")["can_restore"])
            with self.assertRaises(ValueError):
                self.diff("--restore", plan["fingerprint"])
            self.assertEqual((root / "added").read_text(), "edit lokal")
            self.assertEqual((root / "states.json").read_text(), "hasil states.json")
            (root / "added").write_text("hasil added")
            self.diff("--restore", plan["fingerprint"])
            self.assertFalse((root / "added").exists())
            self.assertEqual((root / "states.json").read_bytes(), old)
            for task in tasks:
                self.tid = task["id"]
                self.assertEqual(self.diff()["decision"], "restored")
                with self.assertRaises(ValueError):
                    self.diff("--restore", plan["fingerprint"])

    def test_checkpoint_restores_deleted_binary_and_permissions(self):
        path = self.notes / "states.json"
        path.write_bytes(b"\0\xff")
        path.chmod(0o751)
        self.start("notes", "states.json")
        (self.checkout / "states.json").unlink()
        self.report("states.json")
        jobs.review(self.s, self.tid, self.tid, "baik")
        self.diff("--apply", self.diff()["fingerprint"])
        plan = self.diff("--rollback")
        self.assertTrue(plan["files"][0]["binary"])
        path.symlink_to(self.api / "states.json")
        with self.assertRaises(ValueError):
            self.diff("--restore", plan["fingerprint"])
        self.assertTrue(path.is_symlink())
        path.unlink()
        self.diff("--restore", plan["fingerprint"])
        self.assertEqual(path.read_bytes(), b"\0\xff")
        self.assertEqual(path.stat().st_mode & 0o777, 0o751)

    def test_checkpoint_removes_only_own_empty_directories(self):
        (self.notes / "preexisting").mkdir()
        base = self.s.project_base("notes")
        self.start("notes", "preexisting/new/file", "a/b/file")
        for name in ("preexisting/new/file", "a/b/file"):
            file = self.checkout / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("data")
        self.report("preexisting/new/file", "a/b/file")
        jobs.review(self.s, self.tid, self.tid, "ok")
        self.diff("--apply", self.diff()["fingerprint"])
        self.diff("--restore", self.diff("--rollback")["fingerprint"])
        self.assertTrue((self.notes / "preexisting").is_dir())
        self.assertEqual(self.s.project_base("notes"), base)

    def test_late_write_to_open_original_survives_restore(self):
        token = self.reviewed("notes")
        self.diff("--apply", token)
        plan = self.diff("--rollback")
        source = self.notes / "states.json"
        record = self.s.event
        with source.open("ab", buffering=0) as original:

            def update(tid, kind, *args):
                if kind == "diff_restored":
                    original.write(b"lokal")
                return record(tid, kind, *args)

            with patch.object(self.s, "event", side_effect=update), self.assertRaises(ValueError):
                self.diff("--restore", plan["fingerprint"])
        self.assertEqual(source.read_bytes(), b"hasil\nlokal")
        self.assertEqual(self.diff()["decision"], "applied")
