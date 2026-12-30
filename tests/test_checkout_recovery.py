import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ork import cleanup, folders, hc, jobs, operations, workflow, worktrees
from ork.store import Store
from tests.test_store import Base


class CheckoutRecovery(Base):
    def setUp(self):
        super().setUp()
        for name in ("notes", "other"):
            root = self.home.parent / name
            root.mkdir()
            (root / "note").write_text("initial")
            self.s.register(name, root, no_git=True)
        self.peer = Store(self.home)
        self.addCleanup(self.peer.close)
        self.peer.sql("PRAGMA busy_timeout=0")

    def observe(self, backend):
        prepare = backend.prepare

        def observed(root, base, paths, dest):
            with self.peer.tx():
                self.peer.event(None, "idea", "parallel")
            self.assertFalse(self.s.db.in_transaction)
            return prepare(root, base, paths, dest)

        return patch.object(backend, "prepare", side_effect=observed)

    def partial(self, first, backend):
        link = self.home.parent / "other" / "link"
        link.symlink_to("note")
        stages = [
            dict(id=k, project=k, brief="Edit", job="DEV", depends_on=deps, paths=["note"])
            for k, deps in [(first, []), ("other", [first])]
        ]
        draft = workflow._read(None, json.dumps(dict(request_id="R2", stages=stages)))
        with self.observe(backend):
            for _ in range(2):
                with self.assertRaises(ValueError):
                    workflow._create(self.s, draft)
                self.assertEqual([], self.s.rows("SELECT id FROM tasks"))
                self.assertEqual([], self.s.rows("SELECT * FROM grants"))
                items = cleanup.preview(self.s)["checkouts"]
                self.assertEqual(1, len(items))
                self.assertFalse(items[0]["removable"])
                self.assertEqual(items[0]["state"], "preparing")
            link.unlink()
            workflow._create(self.s, draft)
            workflow._create(self.s, draft)
        self.assertEqual(2, len(list((self.home / "checkouts").iterdir())))
        self.assertEqual(2, len(self.s.rows("SELECT * FROM grants")))
        self.assertEqual(2, len(self.s.rows("SELECT * FROM events WHERE kind='queued'")))

    def test_partial_git(self):
        self.partial("api", worktrees)
        listing = worktrees._git(self.api, "worktree", "list", "--porcelain")
        self.assertEqual(1, listing.splitlines().count(b"detached"))

    def test_partial_folder(self):
        self.partial("notes", folders)

    def test_session_bindings_and_legacy_grant(self):
        with patch.object(hc, "launch", side_effect=lambda s, a: a):
            hc.start(self.s, self.home, "")
        reader = self.task("read", project="notes")
        worker = jobs.Agent(self.s, self.s.reserve(reader["id"], 1)["id"])
        worker.ack(1)
        before = self.s.rows("SELECT * FROM sessions ORDER BY id")
        self.peer.create("R2", "other", "edit", "Ubah", "write", paths=["note"])
        task = self.task("legacy", project="other", mode="write")
        # This is the signature used by an already loaded Store on first lazy import.
        with self.s.tx():
            result = operations.prepare_grant(
                self.s, task, self.s.project_base("other"), ["note"], automatic=True
            )
        self.assertEqual((Path(result["checkout"]) / "note").read_text(), "initial")
        self.assertEqual(self.s.rows("SELECT * FROM sessions ORDER BY id"), before)
        self.assertEqual(self.s.sql("PRAGMA user_version").fetchone()[0], 4)
        self.assertEqual(worker.assignment()["task_id"], reader["id"])

    def test_manual_and_dispatch(self):
        with self.observe(folders):
            for key in ["manual", "dispatch"]:
                tid = self.task(key, project="notes", mode="write")["id"]
                if key == "manual":
                    operations.approve_scope(self.s, tid, 1, self.s.project_base("notes"), ["note"])
                else:
                    self.s._scope_queued(tid, 1, ["note"])

    def test_interrupted_create(self):
        child = subprocess.run([sys.executable, "-B", "-c", """
import os, sys
from ork import folders
from ork.store import Store
prepare = folders.prepare
def crash(*args):
    prepare(*args)
    os._exit(73)
folders.prepare = crash
Store(sys.argv[1]).create("R1", "notes", "edit", "Read states", "write", paths=["note"])
""", str(self.home)])
        self.assertEqual(73, child.returncode)
        dest, = (self.home / "checkouts").iterdir()
        (dest / "note").write_text("user")
        with self.assertRaises(ValueError):
            self.task("edit", project="notes", mode="write", paths=["note"])
        self.assertEqual("user", (dest / "note").read_text())
        (dest / "note").write_text("initial")
        task = self.task("edit", project="notes", mode="write", paths=["note"])
        self.assertEqual(dest, Path(task["checkout"]))

    def test_revalidate_all_after_last_copy(self):
        prepare = folders.prepare
        copies = []

        def tamper(*args):
            prepare(*args)
            copies.append(args[-1])
            if len(copies) == 2:
                (copies[0] / "note").write_text("edited during second copy")

        stages = [
            dict(id=k, project=k, brief="Edit", job="DEV", depends_on=deps, paths=["note"])
            for k, deps in [("notes", []), ("other", ["notes"])]
        ]
        draft = workflow._read(None, json.dumps(dict(request_id="R2", stages=stages)))
        with patch.object(folders, "prepare", tamper):
            with self.assertRaises(ValueError):
                workflow._create(self.s, draft)
        self.assertEqual([], self.s.rows("SELECT * FROM tasks"))
        self.assertEqual([], self.s.rows("SELECT * FROM grants"))
        self.assertEqual("edited during second copy", (copies[0] / "note").read_text())

    def test_reject_changed_git_head_on_retry(self):
        prepare = worktrees.prepare

        def interrupt(*args):
            prepare(*args)
            raise InterruptedError

        def create():
            return self.task("edit", mode="write", paths=["states.json"])

        with patch.object(worktrees, "prepare", interrupt), self.assertRaises(InterruptedError):
            create()
        dest, = (self.home / "checkouts").iterdir()
        worktrees._git(dest, "-c", "user.name=Tester", "-c", "user.email=test@example.org",
                       "commit", "--allow-empty", "-qm", "changed")
        with self.assertRaises(ValueError):
            create()
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))
        self.assertEqual([dest], list((self.home / "checkouts").iterdir()))

    def test_unregistered_is_protected(self):
        stray = self.home / "checkouts" / "unknown"
        stray.mkdir(parents=True)
        (stray / "link").symlink_to(self.api)
        item, = cleanup.preview(self.s)["checkouts"]
        self.assertFalse(item["removable"])
        self.assertEqual("unregistered", item["state"])
