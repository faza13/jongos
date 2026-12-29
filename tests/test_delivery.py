import argparse
import json
import os
import subprocess
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ork import changes, delivery, hc, jobs
from ork.store import Store, git
from tests.test_store import Base


class Delivery(Base):
    def setUp(self):
        super().setUp()
        self.a = self.s.reserve(self.task()["id"], 1)
        self.sid = self.a["id"]
        self.s.sql("UPDATE sessions SET registered=1,terminal='t99' WHERE id=?", (self.sid,))
        self.s.event(self.a["task_id"], "assignment", "Baca penugasan", self.sid)

    def state(self):
        return self.s.one("SELECT state FROM deliveries")["state"]

    def terminal(self, state):
        return {"status": {"state": state}, "turn": 1, "address": "t99", "records": {}}

    def test_done_to_idle(self):
        with (
            patch("ork.hc.active", side_effect=[self.terminal("done"), self.terminal("idle")]),
            patch("ork.hc.subprocess.run") as run,
            patch("ork.hc.call", return_value={"started": True}) as call,
        ):
            self.assertTrue(hc.deliver(self.s, self.sid))
            self.assertFalse(hc.deliver(self.s, self.sid))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(self.state(), "sent")

    def test_refuse_busy_or_unknown(self):
        for state in ("working", "blocked", "unknown"):
            with (
                patch("ork.hc.active", return_value=self.terminal(state)),
                patch("ork.hc.call") as call,
            ):
                self.assertFalse(hc.deliver(self.s, self.sid))
                call.assert_not_called()
        self.assertEqual(self.state(), "pending")

    def test_indeterminate_no_duplicate(self):
        with (
            patch("ork.hc.active", return_value=self.terminal("idle")),
            patch("ork.hc.call", side_effect=subprocess.TimeoutExpired("hc", 80)) as call,
        ):
            with self.assertRaises(subprocess.TimeoutExpired):
                hc.deliver(self.s, self.sid)
            self.assertEqual(self.state(), "uncertain")
            self.assertFalse(hc.deliver(self.s, self.sid))
            self.assertEqual(call.call_count, 1)

    def test_rebind_pending_coordinator(self):
        self.s.event(None, "idea", "foo", "lead")
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.api, "a")
            with self.assertRaises(ValueError):
                hc.start(self.s, self.api, "b")
            hc.retire(self.s, lead)
            other = hc.start(self.s, self.api, "c")
            self.assertEqual(
                len(self.s.rows("SELECT * FROM deliveries WHERE target=?", other["id"])), 1
            )


class GitDelivery(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.home.parent)}))
        self.parser = argparse.ArgumentParser(prog="ork")
        commands = self.parser.add_subparsers(dest="cmd", required=True)
        delivery.add_commands(commands)
        changes.add_commands(commands)
        for root in (self.api, self.ui):
            git(root, "config", "user.name", "Tes")
            git(root, "config", "user.email", "tes@example.invalid")
        self.base = git(self.api, "rev-parse", "HEAD")
        self.target = git(self.api, "branch", "--show-current")
        self.bare = self.home.parent / "bare.git"
        self.url = None
        self.network = []
        self.posts = []
        self.response = {}
        run = subprocess.run

        def local_only(cmd, **kwargs):
            if cmd[0] in ("gh", "glab"):
                self.posts.append((cmd, json.loads(kwargs["input"])))
                return subprocess.CompletedProcess(cmd, 0, json.dumps(self.response).encode())
            self.assertEqual(cmd[0], "git")
            if "push" in cmd or "ls-remote" in cmd:
                self.network.append(cmd)
                self.assertIn(self.url, cmd)
                self.assertTrue(self.bare.is_dir())
                cmd = [str(self.bare) if item == self.url else item for item in cmd]
            return run(cmd, **kwargs)

        self.enterContext(patch("subprocess.run", side_effect=local_only))

    def remote(self, url=None):
        git(self.api, "clone", "-q", "--bare", "--no-hardlinks", str(self.api), str(self.bare))
        self.url = url or str(self.bare)
        git(self.api, "remote", "add", "origin", self.url)

    def call(self, action, *args, project="api", store=None):
        a = self.parser.parse_args(["delivery", action, "R1", project, *map(str, args)])
        return json.loads(json.dumps(delivery.handle(store or self.s, a)))

    def diff(self, task, *args):
        return changes.handle(self.s, self.parser.parse_args(["diff", task["id"], *args]))

    def report(self, files=None, project="api", name="T1"):
        if files is None:
            files = {"states.json": b"hasil\n"}
        task = self.task(name, project=project, mode="write", paths=list(files))
        worker = jobs.Agent(self.s, self.s.reserve(task["id"], 1)["id"])
        worker.ack(1)
        for path, data in files.items():
            file = Path(task["checkout"]) / path
            if data is None:
                file.unlink()
            else:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(data)
                if path.endswith(".sh"):
                    file.chmod(0o755)
        worker.submit_report(
            task["id"],
            "PASS",
            f"Hasil {name}",
            task["base_sha"],
            [],
            [{"name": f"Tes {name}", "result": "PASS"}],
            ["Belum diuji di server"],
            list(files),
        )
        return task

    def review(self, *tasks):
        for task in tasks:
            jobs.review(self.s, task["id"], task["id"], "Lulus")

    def test_review_edit_reopen_and_stale_revision(self):
        task = self.report()
        with self.assertRaises(ValueError):
            self.call("draft")
        self.review(task)
        draft = self.call("draft")
        self.assertEqual(draft["revision"], 1)
        self.assertEqual(draft["evidence"]["base_sha"], self.base)
        self.assertEqual(draft["evidence"]["tasks"][0]["report_id"], task["id"])
        for text in ("Hasil T1", "states.json", "Tes T1", "PASS", "Belum diuji di server"):
            self.assertIn(text, draft["body"])
        edited = self.call(
            "edit",
            1,
            "--branch",
            "fitur/satu",
            "--message",
            "Ubah status",
            "--title",
            "Judul",
            "--body",
            "Isi\nbaru",
        )
        self.assertEqual(edited["revision"], 2)
        with closing(Store(self.home)) as store:
            self.assertEqual(self.call("show", store=store), edited)
            for command in (
                ("draft",),
                ("edit", 1, "--title", "lama"),
                ("commit", 1),
                ("push", 2),
                ("publish", 2),
                ("refresh", 1),
            ):
                with self.assertRaises(ValueError):
                    self.call(*command, store=store)
        self.assertEqual(git(self.api, "branch", "--list", "fitur/satu"), "")
        self.assertEqual(self.network, [])
        self.assertEqual(self.posts, [])

    def test_commit_uses_only_reviewed_bytes_and_keeps_user_index(self):
        self.review(self.report({"states.json": None, "src/a b.sh": b"tes\n", "raw": b"\0\xff"}))
        draft = self.call("draft", "--message", "Hasil uji", "--branch", "uji")
        other = self.api / "lain"
        other.write_text("staged")
        git(self.api, "add", "lain")
        other.write_text("unstaged")
        (self.api / "pribadi").write_text("rahasia")
        index = self.api / ".git/index"
        initial = index.read_bytes()
        result = self.call("commit", draft["revision"])
        sha = result["commit_sha"]
        self.assertEqual(result["state"], "committed")
        self.assertEqual(git(self.api, "rev-parse", "refs/heads/uji"), sha)
        self.assertEqual(git(self.api, "rev-parse", sha + "^"), self.base)
        self.assertEqual(git(self.api, "log", "-1", "--pretty=%B", sha), "Hasil uji")
        self.assertEqual(git(self.api, "ls-tree", "-r", "--name-only", sha), "raw\nsrc/a b.sh")
        self.assertTrue(git(self.api, "ls-tree", sha, "src/a b.sh").startswith("100755"))
        self.assertEqual(
            subprocess.check_output(["git", "show", sha + ":raw"], cwd=self.api), b"\0\xff"
        )
        self.assertEqual(index.read_bytes(), initial)
        self.assertEqual(git(self.api, "show", ":lain"), "staged")
        self.assertEqual(other.read_text(), "unstaged")
        self.assertEqual((self.api / "pribadi").read_text(), "rahasia")
        self.assertEqual(git(self.api, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(self.api, "branch", "--show-current"), self.target)
        self.assertTrue((self.api / "states.json").exists())
        self.assertFalse((self.api / "raw").exists())
        for command in (
            ("commit", 2),
            ("edit", 2, "--message", "ubah"),
            ("refresh", 2),
            ("push", 2),
        ):
            with self.assertRaises(ValueError):
                self.call(*command)
        self.assertEqual(self.network, [])

    def test_stale_worktree_source_revision_and_rejection(self):
        task = self.report()
        self.review(task)
        path = Path(task["checkout"]) / "states.json"
        path.write_text("lain")
        with self.assertRaises(ValueError):
            self.call("draft")
        path.write_text("hasil\n")
        draft = self.call("draft")
        for item in (path, self.api / "states.json"):
            original = item.read_bytes()
            item.write_text("belum diperiksa")
            with self.assertRaises(ValueError):
                self.call("commit", 1)
            item.write_bytes(original)
        self.s.change(task["id"], "done", "Peninjauan baru")
        with self.assertRaises(ValueError):
            self.call("commit", 1)
        self.assertEqual(self.call("refresh", 1)["revision"], 2)
        self.diff(task, "--reject", self.diff(task)["fingerprint"])
        with self.assertRaises(ValueError):
            self.call("commit", 2)
        self.assertEqual(git(self.api, "branch", "--list", draft["branch"]), "")

    def test_applied_checkpoint_keeps_new_local_edits(self):
        task = self.report()
        self.review(task)
        self.diff(task, "--apply", self.diff(task)["fingerprint"])
        self.call("draft")
        path = self.api / "states.json"
        path.write_text("lokal")
        with self.assertRaises(ValueError):
            self.call("commit", 1)
        self.assertEqual(path.read_text(), "lokal")
        path.write_text("hasil\n")
        sha = self.call("commit", 1)["commit_sha"]
        self.assertEqual(git(self.api, "show", sha + ":states.json"), "hasil")
        self.assertEqual(path.read_text(), "hasil\n")
        self.assertTrue(self.diff(task, "--rollback")["can_restore"])

    def test_group_uses_only_this_project_and_integration_evidence(self):
        a = self.report()
        b = self.report({"baru": b"tambahan"}, name="T2")
        c = self.report(project="ui", name="T3")
        proof = jobs.confirm_integration(self.s, "R1", "Uji API dan UI lulus")
        self.review(a, b)
        with self.assertRaises(ValueError):
            self.call("draft")
        self.review(c)
        draft = self.call("draft")
        self.assertEqual(draft["evidence"]["integration"]["digest"], proof["digest"])
        self.assertIn("Uji API dan UI lulus", draft["body"])
        self.assertNotIn("Tes T3", draft["body"])
        self.assertIn("Tes T3", self.call("draft", project="ui")["body"])
        self.assertEqual(self.call("show"), draft)
        sha = self.call("commit", 1)["commit_sha"]
        self.assertEqual(git(self.api, "show", sha + ":baru"), "tambahan")
        self.assertEqual(git(self.api, "show", sha + ":states.json"), "hasil")
        (Path(a["checkout"]) / "states.json").write_text("berubah")
        with self.assertRaises(ValueError):
            self.call("commit", 1, project="ui")

    def test_preserve_existing_ref_and_reject_changed_base(self):
        self.review(self.report())
        self.call("draft", "--branch", "milik-user")
        git(self.api, "branch", "milik-user")
        with self.assertRaises(ValueError):
            self.call("commit", 1)
        self.assertEqual(git(self.api, "rev-parse", "milik-user"), self.base)
        self.call("edit", 1, "--branch", "baru")
        git(self.api, "switch", "milik-user")
        with self.assertRaises(ValueError):
            self.call("commit", 2)
        self.assertEqual(git(self.api, "branch", "--list", "baru"), "")
        self.assertEqual(self.network, [])

    def test_separate_push_only_sends_one_branch_to_local_bare(self):
        self.remote()
        self.review(self.report())
        self.call("draft", "--branch", "review")
        commit = self.call("commit", 1)
        git(self.api, "config", "push.followTags", "true")
        git(self.api, "tag", "-a", "pribadi", "-m", "jangan kirim")
        git(self.api, "config", "push.pushOption", "merge_request.create")
        git(self.api, "config", "remote.origin.mirror", "true")
        self.assertFalse(self.network)
        refs = git(self.api, "show-ref")
        with self.assertRaises(ValueError):
            self.call("push", 1)
        pushed = self.call("push", commit["revision"])
        self.assertEqual(pushed["state"], "pushed")
        self.assertEqual(git(self.bare, "rev-parse", "refs/heads/review"), commit["commit_sha"])
        self.assertEqual(git(self.bare, "tag", "-l"), "")
        self.assertEqual(git(self.api, "show-ref"), refs)
        self.assertEqual(git(self.bare, "rev-parse", self.target), self.base)
        self.assertFalse(self.posts)
        for action in ("push", "publish"):
            with self.assertRaises(ValueError):
                self.call(action, pushed["revision"])
        self.assertEqual(len([cmd for cmd in self.network if "push" in cmd]), 1)

    def test_remote_collision_and_local_ref_changes_block_push(self):
        self.remote()
        self.review(self.report())
        self.call("draft", "--branch", "review")
        self.call("commit", 1)
        git(self.bare, "branch", "review", self.base)
        with self.assertRaises(ValueError):
            self.call("push", 2)
        self.assertEqual(git(self.bare, "rev-parse", "review"), self.base)
        self.assertFalse(any("push" in cmd for cmd in self.network))
        self.network.clear()
        git(self.api, "update-ref", "refs/heads/review", self.base)
        with self.assertRaises(ValueError):
            self.call("push", 2)
        self.assertEqual(self.network, [])

    def publish_case(self, url, response):
        self.remote(url)
        self.review(self.report())
        self.call("draft", "--branch", "review")
        self.call("commit", 1)
        pushed = self.call("push", 2)
        edited = self.call(
            "edit",
            pushed["revision"],
            "--title",
            "fix(api): status",
            "--body",
            "Satu\n\nDua `$HOME`",
        )
        with self.assertRaises(ValueError):
            self.call("publish", pushed["revision"])
        self.assertEqual(self.posts, [])
        self.response = response
        return edited

    def test_publish_github_once_using_edited_body(self):
        url = "https://github.com/tim/api/pull/123"
        edited = self.publish_case("git@github.com:tim/api.git", {"html_url": url})
        published = self.call("publish", edited["revision"])
        self.assertEqual(published["url"], url)
        self.assertEqual(published["state"], "published")
        self.assertEqual(published, self.call("show"))
        with self.assertRaises(ValueError):
            self.call("publish", published["revision"])
        self.assertEqual(len([cmd for cmd in self.network if "push" in cmd]), 1)
        self.assertEqual(len(self.posts), 1)
        cmd, payload = self.posts[0]
        self.assertEqual(cmd[:2], ["gh", "api"])
        self.assertIn("POST", cmd)
        self.assertIn("repos/tim/api/pulls", cmd)
        self.assertEqual(
            payload,
            {
                "head": "review",
                "base": self.target,
                "body": "Satu\n\nDua `$HOME`",
                "title": "fix(api): status",
            },
        )

    def test_publish_gitlab_nested_and_refuse_stale_remote(self):
        url = "https://gitlab.com/tim/sub/api/-/merge_requests/9"
        edited = self.publish_case("https://gitlab.com/tim/sub/api.git", {"web_url": url})
        git(self.bare, "update-ref", "refs/heads/review", self.base)
        with self.assertRaises(ValueError):
            self.call("publish", edited["revision"])
        self.assertEqual(self.posts, [])
        git(self.bare, "update-ref", "refs/heads/review", edited["commit_sha"])
        published = self.call("publish", edited["revision"])
        self.assertEqual(published["url"], url)
        self.assertEqual(len(self.posts), 1)
        cmd, payload = self.posts[0]
        self.assertEqual(cmd[:2], ["glab", "api"])
        self.assertIn("POST", cmd)
        self.assertIn("projects/tim%2Fsub%2Fapi/merge_requests", cmd)
        self.assertEqual(
            payload,
            {
                "source_branch": "review",
                "target_branch": self.target,
                "description": edited["body"],
                "title": edited["title"],
            },
        )

    def test_bad_response_does_not_publish_twice(self):
        edited = self.publish_case(
            "https://github.com/tim/api.git", {"html_url": "https://example.invalid"}
        )
        with self.assertRaises(ValueError):
            self.call("publish", edited["revision"])
        saved = self.call("show")
        self.assertEqual(saved["state"], "uncertain")
        with self.assertRaises(ValueError):
            self.call("publish", saved["revision"])
        self.assertEqual(len(self.posts), 1)

    def test_refuse_unsafe_arguments_and_changed_destination(self):
        self.remote()
        self.review(self.report())
        for args in (
            ("--branch", "../keluar"),
            ("--branch=-f",),
            ("--branch", self.target),
            ("--target", "a:b"),
            ("--remote=--mirror",),
            ("--body", "token=12345678"),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.call("draft", *args)
        self.call("draft")
        self.call("commit", 1)
        for changed in (
            "https://github.com/tim/lain.git",
            "https://user:pass@github.com/tim/api.git",
        ):
            git(self.api, "remote", "set-url", "--push", "origin", changed)
            with self.assertRaises(ValueError):
                self.call("push", 2)
        self.assertFalse(self.network)
        self.assertFalse(self.posts)

    def test_preserve_dangling_symbolic_ref(self):
        self.review(self.report())
        git(self.api, "symbolic-ref", "refs/heads/alias", "refs/heads/tujuan")
        self.call("draft", "--branch", "alias")
        with self.assertRaises(ValueError):
            self.call("commit", 1)
        self.assertEqual(git(self.api, "symbolic-ref", "refs/heads/alias"), "refs/heads/tujuan")
        self.assertEqual(git(self.api, "branch", "--list", "tujuan"), "")

    def test_changed_review_after_commit_stops_before_remote_access(self):
        self.remote()
        task = self.report()
        self.review(task)
        self.call("draft")
        self.call("commit", 1)
        (Path(task["checkout"]) / "states.json").write_text("hasil lain")
        with self.assertRaises(ValueError):
            self.call("push", 2)
        self.assertEqual(self.network, [])
        self.assertEqual(self.posts, [])

    def test_restore_invalidates_applied_draft(self):
        task = self.report()
        self.review(task)
        self.diff(task, "--apply", self.diff(task)["fingerprint"])
        self.call("draft")
        self.diff(task, "--restore", self.diff(task, "--rollback")["fingerprint"])
        with self.assertRaises(ValueError):
            self.call("commit", 1)
        self.assertEqual(self.call("show")["state"], "draft")

    def test_source_index_cannot_hide_local_work_on_approved_path(self):
        self.review(self.report())
        self.call("draft")
        path = self.api / "states.json"
        before = path.read_bytes()
        path.write_text("untuk commit lain")
        git(self.api, "add", "states.json")
        path.write_bytes(before)
        with self.assertRaises(ValueError):
            self.call("commit", 1)
        self.assertEqual(git(self.api, "show", ":states.json"), "untuk commit lain")
        self.assertEqual(path.read_bytes(), before)

    def test_explicit_push_url_cannot_be_redirected_after_review(self):
        self.remote()
        git(self.api, "remote", "set-url", "--push", "origin", self.url)
        self.review(self.report())
        self.call("draft")
        self.call("commit", 1)
        other = self.home.parent / "other.git"
        git(self.api, "config", f"url.{other}.pushInsteadOf", self.url)
        with self.assertRaises(ValueError):
            self.call("push", 2)
        self.assertEqual(self.network, [])

    def test_local_pre_push_hook_can_veto_delivery(self):
        self.remote()
        task = self.report()
        self.review(task)
        self.call("draft", "--branch", "review")
        commit = self.call("commit", 1)
        hooks = self.home / "hooks"
        hooks.mkdir()
        hook = hooks / "pre-push"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        git(self.api, "config", "core.hooksPath", str(hooks))
        with self.assertRaises(ValueError):
            self.call("push", commit["revision"])
        self.assertEqual(self.call("show")["state"], "committed")
        self.assertEqual(git(self.bare, "branch", "--list", "review"), "")
