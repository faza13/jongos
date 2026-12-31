import argparse
import json
import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ork import catalog, changes, delivery, hc, integration, integration_review, jobs, mcp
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

    def claudia(self):
        with patch.object(hc, "launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "Kirim hasil R1 untuk ditinjau")
        tools = mcp.tools(self.s, lead["id"])
        self.assertEqual(
            set(tools["prepare_pr"][0]["inputSchema"]["properties"]),
            {"request_id", "project", "title", "body", "message", "branch", "target"},
        )
        self.assertEqual(
            set(tools["publish_pr"][0]["inputSchema"]["properties"]),
            {"request_id", "project", "revision"},
        )
        self.assertEqual(
            set(tools["change_pr_branch"][0]["inputSchema"]["required"]),
            {"request_id", "project", "revision", "branch"},
        )

        def call(name, **kwargs):
            if name == "prepare_pr":
                kwargs.setdefault("title", "fix(api): status")
                kwargs.setdefault("body", "Perbaiki status. Tes lokal lulus.")
            return tools[name][1](request_id="R1", project="api", **kwargs)

        return call

    def combined(
        self, check="assert Path('second').read_text() == 'ok'", *, reviewer=False, runner=False
    ):
        self.remote("git@github.com:tim/api.git")
        self.response = {"html_url": "https://github.com/tim/api/pull/17"}
        call = self.claudia()
        tasks = [self.report(), self.report({"second": b"ok"}, name="T2")]
        tool = {
            "id": "combined",
            "required": True,
            "integration": True,
            "expected": "Semua tes lulus",
            "argv": [sys.executable, "-c", "from pathlib import Path;" + check],
        }
        catalog.approve(self.s, "api", {"project": "api", "revision": 0, "tools": [tool]})
        if reviewer:
            integration_review.policy(self.s, "api", enable="api:combined@1")
        if runner:
            import time

            sid = self.s.lead()["id"]
            with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
                queued = mcp.tools(self.s, sid)["run_integration"][1]("R1")
            worker = self.s.task(queued["task_id"])["attempt_id"]
            jobs.Agent(self.s, worker).ack(1)
            mcp.tools(self.s, worker)["execute_integration"][1]()
            end = time.monotonic() + 15
            while (run := integration.latest(self.s, "R1"))["state"] == "RUNNING":
                self.assertLess(time.monotonic(), end)
                time.sleep(0.03)
        else:
            run = integration.advance(self.s, "R1", background=False)
        return call, tasks, run

    def ready_events(self):
        return self.s.rows(
            """SELECT e.summary FROM events e JOIN deliveries d ON d.event_id=e.id
               WHERE e.kind='delivery_ready' AND d.target=?""",
            self.s.lead()["id"],
        )

    def test_combined_pass_prompts_claudia_after_last_review_and_publishes_once(self):
        call, tasks, run = self.combined(runner=True)
        self.assertEqual(run["state"], "PASS")
        self.assertTrue(run["runner_task_id"])
        tools = mcp.tools(self.s, self.s.lead()["id"])
        events = tools["next_events"][1](timeout_s=0)
        self.assertEqual(
            [e["kind"] for e in events if e["kind"].startswith("integration")], ["integration"]
        )
        self.assertTrue(integration.status(self.s, "R1")["confirmed"])
        self.assertEqual(integration.advance(self.s, "R1"), run)
        self.review(tasks[0])
        self.assertFalse(self.ready_events())
        with self.assertRaisesRegex(ValueError, "review akhir"):
            call("prepare_pr")
        last = tasks[1]["id"]
        result = tools["review"][1](task_id=last, report_id=last, verdict="Lulus")
        self.assertEqual(result["delivery_ready"]["projects"], ["api"])
        self.assertEqual(result["delivery_ready"]["run_id"], run["id"])
        (event,) = self.ready_events()
        self.assertIn(run["id"], event["summary"])
        self.assertIn("api", event["summary"])
        self.assertFalse(self.network)
        draft = call("prepare_pr")
        self.assertIn(run["id"], draft["evidence"]["integration"]["checks"])
        published = call("publish_pr", revision=draft["revision"])
        self.assertEqual(published["url"], self.response["html_url"])
        self.assertEqual(call("publish_pr", revision=draft["revision"]), published)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(git(self.bare, "show", published["commit_sha"] + ":second"), "ok")

    def test_combined_failure_cannot_trigger_claudia_even_with_manual_note(self):
        call, tasks, run = self.combined("raise SystemExit(1)")
        self.assertEqual(run["state"], "FAIL")
        self.assertFalse(integration.confirmed(self.s, "R1"))
        jobs.confirm_integration(self.s, "R1", "Tes terpisah lulus")
        self.review(*tasks)
        self.assertFalse(self.ready_events())
        with self.assertRaisesRegex(ValueError, "PASS"):
            call("prepare_pr")
        self.assertFalse(self.network)

    def test_combined_pass_waits_for_enabled_reviewer(self):
        call, tasks, run = self.combined(reviewer=True)
        self.assertTrue(integration.status(self.s, "R1")["delegated"])
        self.assertFalse(integration.confirmed(self.s, "R1"))
        with self.assertRaisesRegex(ValueError, "reviewer"):
            jobs.confirm_integration(self.s, "R1", None, run_id=run["id"])
        with self.assertRaisesRegex(ValueError, "konfirmasi"):
            self.review(tasks[0])
        self.assertFalse(self.ready_events())
        self.assertEqual(call("pr_status")["state"], "missing")

        tools = mcp.tools(self.s, self.s.lead()["id"])
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            reviewed = tools["run_integration"][1]("R1")
        reviewer = self.s.task(reviewed["reviewers"]["api"])
        agent = jobs.Agent(self.s, reviewer["attempt_id"])
        assignment = agent.assignment()
        agent.ack(assignment["revision"])
        agent.submit_report(
            "independent",
            "PASS",
            "Bukti sesuai",
            assignment["base_sha"],
            [],
            [{"name": "Tes gabungan", "result": "PASS"}],
            [],
            [],
        )
        jobs.review(self.s, reviewer["id"], "independent", "Lulus")
        tools["accept_reviewed_integration"][1](
            "R1", run["id"], ["independent"], "Bukti tes sesuai hasil"
        )
        self.review(*tasks)
        self.assertEqual(len(self.ready_events()), 1)
        self.assertEqual(call("prepare_pr")["state"], "draft")

    def test_combined_draft_rechecks_complete_pass_before_remote_access(self):
        call, tasks, run = self.combined()
        self.review(*tasks)
        draft = call("prepare_pr")
        for checks in (
            [],
            [dict(run["checks"][0], exit_code=1)],
            [dict(run["checks"][0], counts={"PASS": 1, "SKIP": 1})],
            run["checks"] * 2,
        ):
            self.s.sql(
                "UPDATE integration_runs SET body=?", (json.dumps(dict(run, checks=checks)),)
            )
            with self.assertRaisesRegex(ValueError, "PASS"):
                call("publish_pr", revision=draft["revision"])
        self.assertFalse(self.network)
        self.assertFalse(self.posts)

    def test_pr_tools_are_coordinator_only_and_require_a_supported_origin(self):
        task = self.report()
        worker = mcp.tools(self.s, self.s.task(task["id"])["attempt_id"])
        self.assertTrue(
            {"prepare_pr", "pr_status", "publish_pr", "change_pr_branch"}.isdisjoint(worker)
        )
        self.review(task)
        call = self.claudia()
        with self.assertRaises(ValueError):
            call("prepare_pr")
        self.remote()
        with self.assertRaises(ValueError):
            call("prepare_pr")
        self.assertEqual(self.network, [])
        self.assertEqual(self.posts, [])

    def test_claudia_requires_public_text_before_any_git_delivery(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        for field in ("title", "body", "message"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "kredensial"):
                call("prepare_pr", **{field: "token=contoh-rahasia"})
        for field in ("title", "body"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                call("prepare_pr", **{field: None})
        self.assertEqual(call("pr_status")["state"], "missing")
        self.assertEqual(git(self.api, "branch", "--list", "ork/R1-api"), "")
        self.assertEqual(self.network, [])
        self.assertEqual(self.posts, [])

    def test_claudia_can_correct_a_collision_or_gitlab_command_before_saving(self):
        self.remote("git@gitlab.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        git(self.api, "branch", "ork/R1-api")
        for branch in ("ork/R1-api", "ork", "ork/R1-api/sub"):
            with self.subTest(branch=branch), self.assertRaisesRegex(ValueError, "Branch lokal"):
                call("prepare_pr", branch=branch)
        for command in ("/merge", "  /approve", "Catatan\r\n/assign @contoh"):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, "perintah"):
                call("prepare_pr", branch="ork/status", body=command)
        self.assertEqual(call("pr_status")["state"], "missing")
        draft = call("prepare_pr", branch="ork/status", body="Periksa rute `/status`.")
        self.assertEqual(draft["state"], "draft")
        self.assertEqual(git(self.api, "rev-parse", "ork/R1-api"), self.base)
        self.assertEqual(self.network, [])
        self.assertEqual(self.posts, [])

    def test_remote_only_collision_keeps_draft_and_accepts_reviewed_replacement(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        draft = call("prepare_pr")
        git(self.bare, "branch", draft["branch"], self.base)
        with self.assertRaisesRegex(ValueError, "Branch remote"):
            call("publish_pr", revision=1)
        self.assertEqual(call("pr_status"), draft)
        self.assertEqual(git(self.api, "branch", "--list", draft["branch"]), "")
        self.assertEqual([cmd for cmd in self.network if "push" in cmd], [])
        self.assertFalse(self.posts)
        for rev in (True, 0, 2):
            with self.subTest(rev=rev), self.assertRaises(ValueError):
                call("change_pr_branch", revision=rev, branch="ork/new")
        for branch in (self.target, "refs/heads/x", "ork", draft["branch"] + "/sub"):
            with self.subTest(branch=branch), self.assertRaises(ValueError):
                call("change_pr_branch", revision=1, branch=branch)
        self.assertEqual(call("pr_status"), draft)
        edited = call("change_pr_branch", revision=1, branch="ork/new")
        self.assertEqual(edited, draft | {"branch": "ork/new", "revision": 2})
        self.assertEqual(git(self.api, "branch", "--list", "ork/new"), "")
        with self.assertRaises(ValueError):
            call("publish_pr", revision=1)
        self.response = {"html_url": "https://github.com/tim/api/pull/17"}
        result = call("publish_pr", revision=2)
        self.assertEqual(result["state"], "published")
        self.assertEqual(git(self.bare, "rev-parse", draft["branch"]), self.base)
        self.assertEqual(git(self.bare, "rev-parse", "ork/new"), result["commit_sha"])
        self.assertEqual(sum("push" in cmd for cmd in self.network), 1)
        self.assertEqual(len(self.posts), 1)
        with self.assertRaises(ValueError):
            call("change_pr_branch", revision=result["revision"], branch="ork/another")

    def test_collision_after_preflight_recovers_same_commit_without_replacing_branches(self):
        self.remote("git@gitlab.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        draft = call("prepare_pr")
        read = delivery._remote_refs

        def concurrent_branch(*args):
            refs = read(*args)
            if len(self.network) == 1:
                git(self.bare, "branch", "ork", self.base)
            return refs

        with (
            patch.object(delivery, "_remote_refs", side_effect=concurrent_branch),
            self.assertRaisesRegex(ValueError, "Branch remote"),
        ):
            call("publish_pr", revision=1)
        saved = call("pr_status")
        self.assertEqual(saved["state"], "committed")
        sha = saved["commit_sha"]
        with self.assertRaises(ValueError):
            call("change_pr_branch", revision=saved["revision"], branch="ork/new")
        edited = call("change_pr_branch", revision=saved["revision"], branch="fix/status")
        self.assertEqual(edited, saved | {"branch": "fix/status", "revision": 3})
        self.assertEqual(git(self.api, "rev-parse", draft["branch"]), sha)
        self.assertEqual(git(self.api, "rev-parse", "fix/status"), sha)
        self.assertEqual(git(self.api, "rev-parse", "HEAD"), self.base)
        self.assertFalse(any("push" in cmd for cmd in self.network))
        self.assertFalse(self.posts)
        self.response = {"web_url": "https://gitlab.com/tim/api/-/merge_requests/5", "sha": sha}
        result = call("publish_pr", revision=edited["revision"])
        self.assertEqual(result["commit_sha"], sha)
        self.assertEqual(git(self.bare, "rev-parse", "fix/status"), sha)
        self.assertEqual(git(self.bare, "rev-parse", "ork"), self.base)
        self.assertEqual(sum("push" in cmd for cmd in self.network), 1)
        self.assertEqual(len(self.posts), 1)

    def test_cli_rebranch_requires_actual_collision_and_unchanged_local_ref(self):
        self.remote()
        self.review(self.report())
        self.call("draft", "--branch", "review")
        saved = self.call("commit", 1)
        action = ("rebranch", 2, "--branch", "replacement")
        with self.assertRaisesRegex(ValueError, "Tidak ada benturan"):
            self.call(*action)
        git(self.bare, "fetch", "-q", str(self.api), "refs/heads/review:refs/heads/review")
        with self.assertRaisesRegex(ValueError, "commit sudah terkirim"):
            self.call(*action)
        git(self.bare, "update-ref", "refs/heads/review", self.base)
        git(self.api, "update-ref", "refs/heads/review", self.base)
        with self.assertRaisesRegex(ValueError, "Branch lokal berbeda"):
            self.call(*action)
        self.assertEqual(git(self.api, "branch", "--list", "replacement"), "")
        git(self.api, "update-ref", "refs/heads/review", saved["commit_sha"])
        result = self.call(*action)
        self.assertEqual(result, saved | {"branch": "replacement", "revision": 3})
        self.assertEqual(git(self.api, "rev-parse", "review"), saved["commit_sha"])
        self.assertEqual(git(self.api, "rev-parse", "replacement"), saved["commit_sha"])
        self.assertFalse(any("push" in cmd for cmd in self.network))

    def test_remote_preflight_rechecks_draft_after_operator_takes_over(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        draft = call("prepare_pr")
        read = delivery._remote_refs

        def takeover(*args):
            refs = read(*args)
            self.call("edit", draft["revision"], "--body", "Draf operator")
            return refs

        with (
            patch.object(delivery, "_remote_refs", side_effect=takeover),
            self.assertRaisesRegex(ValueError, "terminal kontrol"),
        ):
            call("publish_pr", revision=1)
        edited = call("pr_status")
        self.assertEqual(edited["state"], "draft")
        self.assertNotIn("prepared_by", edited)
        with self.assertRaisesRegex(ValueError, "terminal kontrol"):
            call("change_pr_branch", revision=edited["revision"], branch="fix/status")
        self.assertEqual(git(self.api, "branch", "--list", draft["branch"]), "")
        self.assertEqual(len(self.network), 1)
        self.assertFalse(self.posts)

    def test_claudia_publishes_reviewed_github_pr_once(self):
        self.remote("git@github.com:tim/api.git")
        call = self.claudia()
        self.assertEqual(call("pr_status")["state"], "missing")
        with self.assertRaises(ValueError):
            call("publish_pr", revision=1)
        task = self.report()
        with self.assertRaises(ValueError):
            call("prepare_pr")
        self.review(task)
        draft = call(
            "prepare_pr", message="Perbaiki status", branch="ork/status", target=self.target
        )
        self.assertEqual(draft["state"], "draft")
        self.assertEqual(draft, call("pr_status"))
        self.assertEqual(draft["remote"], "origin")
        self.assertEqual(self.network, [])
        self.assertEqual(git(self.api, "branch", "--list", "ork/status"), "")
        self.response = {"html_url": "https://github.com/tim/api/pull/42"}
        published = call("publish_pr", revision=draft["revision"])
        self.assertEqual(published["state"], "published")
        self.assertEqual(published["url"], self.response["html_url"])
        self.assertEqual(published, call("pr_status"))
        sha = published["commit_sha"]
        self.assertEqual(git(self.bare, "rev-parse", "refs/heads/ork/status"), sha)
        self.assertEqual(git(self.bare, "rev-parse", self.target), self.base)
        self.assertEqual(git(self.bare, "log", "-1", "--pretty=%B", sha), "Perbaiki status")
        self.assertEqual(git(self.bare, "show", sha + ":states.json"), "hasil")
        self.assertEqual(git(self.api, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(self.api, "status", "--porcelain"), "")
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))
        replay = call("publish_pr", revision=draft["revision"])
        self.assertEqual(replay, published)
        self.assertEqual(sum("push" in cmd for cmd in self.network), 1)
        [(cmd, payload)] = self.posts
        self.assertEqual(cmd[:2], ["gh", "api"])
        self.assertIn("repos/tim/api/pulls", cmd)
        self.assertEqual(
            payload,
            {
                "head": "ork/status",
                "base": self.target,
                "title": draft["title"],
                "body": draft["body"],
            },
        )

    def test_claudia_resumes_gitlab_mr_without_pushing_twice(self):
        self.remote("https://gitlab.com/tim/sub/api.git")
        self.review(self.report())
        call = self.claudia()
        draft = call("prepare_pr")
        with (
            patch.object(delivery, "_publish", side_effect=FileNotFoundError("glab")),
            self.assertRaises(ValueError),
        ):
            call("publish_pr", revision=draft["revision"])
        pushed = call("pr_status")
        self.assertEqual(pushed["state"], "pushed")
        self.assertFalse(self.posts)
        self.response = {
            "web_url": "https://gitlab.com/tim/sub/api/-/merge_requests/12",
            "sha": pushed["commit_sha"],
        }
        result = call("publish_pr", revision=pushed["revision"])
        self.assertEqual(result["state"], "published")
        self.assertEqual(result["url"], self.response["web_url"])
        self.assertEqual(result["commit_sha"], pushed["commit_sha"])
        self.assertEqual(sum("push" in cmd for cmd in self.network), 1)
        [(cmd, payload)] = self.posts
        self.assertEqual(cmd[:2], ["glab", "api"])
        self.assertIn("projects/tim%2Fsub%2Fapi/merge_requests", cmd)
        self.assertEqual(payload["description"], draft["body"])
        self.assertEqual(payload["source_branch"], draft["branch"])
        self.assertEqual(payload["target_branch"], self.target)

    def test_claudia_does_not_retry_uncertain_publication(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        draft = call("prepare_pr")
        self.response = {"html_url": "https://github.com/tim/lain/pull/1"}
        with self.assertRaises(ValueError):
            call("publish_pr", revision=draft["revision"])
        saved = call("pr_status")
        self.assertEqual(saved["state"], "uncertain")
        with self.assertRaises(ValueError):
            call("publish_pr", revision=saved["revision"])
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(sum("push" in cmd for cmd in self.network), 1)

    def test_claudia_rejects_stale_revision_and_changed_evidence_before_commit(self):
        self.remote("git@github.com:tim/api.git")
        task = self.report()
        self.review(task)
        call = self.claudia()
        draft = call("prepare_pr")
        with self.assertRaises(ValueError):
            call("publish_pr", revision=draft["revision"] + 1)
        (Path(task["checkout"]) / "states.json").write_text("berubah")
        with self.assertRaises(ValueError):
            call("publish_pr", revision=draft["revision"])
        self.assertEqual(git(self.api, "branch", "--list", draft["branch"]), "")
        self.assertFalse(self.network)
        self.assertFalse(self.posts)

    def test_claudia_cannot_publish_cli_draft(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        draft = self.call("draft")
        call = self.claudia()
        with self.assertRaises(ValueError):
            call("publish_pr", revision=draft["revision"])
        self.assertEqual(self.call("show"), draft)
        self.assertFalse(self.network)
        self.assertFalse(self.posts)

    def test_replaced_claudia_cannot_commit_with_cached_mcp_tools(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        stale = self.claudia()
        draft = stale("prepare_pr")
        hc.retire(self.s, self.s.lead())
        current = self.claudia()
        with self.assertRaises(ValueError):
            stale("publish_pr", revision=draft["revision"])
        self.assertEqual(current("pr_status"), draft)
        self.assertEqual(git(self.api, "branch", "--list", draft["branch"]), "")
        self.assertFalse(self.network)
        self.assertFalse(self.posts)

    def test_cli_edit_revokes_claudia_publication_even_with_latest_revision(self):
        self.remote("git@github.com:tim/api.git")
        self.review(self.report())
        call = self.claudia()
        draft = call("prepare_pr")
        edited = self.call("edit", draft["revision"], "--body", "Draf operator")
        with self.assertRaises(ValueError):
            call("publish_pr", revision=edited["revision"])
        self.assertEqual(self.call("show"), edited)
        self.assertFalse(self.network)
        self.assertFalse(self.posts)
