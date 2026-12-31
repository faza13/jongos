import json
import os
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from ork import dashboard, hc, mcp, models, startup
from ork.operations import approve_scope
from ork.store import Store
from tests.test_store import Base


class GlobalStart(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home)))
        self.pool = []
        self.calls = []
        self.launches = []
        self.focus = Mock()

        def start(mock):
            p = mock.start()
            self.addCleanup(mock.stop)
            return p

        start(patch("ork.startup.prepare", return_value="herdr-app"))
        start(patch("ork.startup._action", self.focus))
        start(patch("ork.startup._wait"))
        start(patch("ork.hc.flags", return_value=[]))
        start(patch("ork.hc._name_tab"))
        start(patch("ork.hc.call", side_effect=self.core))

    def core(self, command, *args):
        self.calls.append(command)
        if command == "ls":
            return list(self.pool)
        if command == "get":
            return next((d for d in self.pool if d["address"] == args[0]), None)
        if command == "kill":
            target = next(d for d in self.pool if d["address"] == args[0])
            target.update(state="finished", foreground=None, status=None)
            return {}
        self.assertEqual(command, "run")
        n = len(self.pool) + 1
        name = args[args.index("--name") + 1]
        cwd = args[args.index("--cwd") + 1]
        codex = args[args.index("--") + 1 :]
        argv = codex
        if codex[0] == "/usr/bin/env":
            self.assertEqual(codex[:2], ("/usr/bin/env", "PYTHONDONTWRITEBYTECODE=1"))
            codex = codex[2:]
        self.launches.append(codex)
        self.assertEqual(codex[0], hc.CODEX)
        self.assertEqual(
            codex[1:5], ("--sandbox", "danger-full-access", "--ask-for-approval", "never")
        )
        if len(codex) != 6:
            self.assertEqual(len(codex), 8)
            self.assertEqual(codex[5], "resume")
        labels = dict(args[i + 1].split("=", 1) for i, opt in enumerate(args) if opt == "--label")
        d = {
            "address": f"t{n}",
            "name": name,
            "argv": list(argv),
            "pid": n,
            "created_ms": n + 1,
            "cwd": cwd,
            "state": "live",
            "status": {"app": "codex", "state": "idle"},
            "foreground": {"name": "codex", "pid": n, "cwd": cwd},
            "labels": labels,
        }
        self.pool.append(d)
        return d

    def register(self, terminal):
        with patch.dict(os.environ, HC_TERMINAL_ID=terminal["address"]):
            mcp.authorize(self.s, terminal["labels"]["ork.session"])

    def test_repeated_start_with_different_callers(self):
        from contextlib import chdir

        for index, folder in enumerate((Path.home(), Path("/tmp"), self.api)):
            with chdir(folder):
                row = startup.start(self.s)
                self.assertEqual(row["root"], str(self.home / "workspace"))
                self.assertEqual(row["action"], "focused" if index else "started")
        self.assertEqual(len(self.pool), 1)
        self.assertEqual(self.focus.call_count, 3)
        self.assertEqual((self.home / "workspace").stat().st_mode & 0o777, 0o700)
        self.assertNotIn("send", self.calls)

    def test_full_access_for_coordinator_and_both_worker_modes(self):
        lead = startup.start(self.s)
        self.assertEqual(lead["launch_access"], "full")
        hc.dispatch(self.s, self.task("read", project="ui")["id"], 1)
        tid = self.task("write", mode="write")["id"]
        with self.assertRaisesRegex(ValueError, "paths"):
            hc.dispatch(self.s, tid, 1)
        self.assertEqual(len(self.pool), 2)
        grant = approve_scope(self.s, tid, 1, self.s.project_base("api"), ["states.json"])
        hc.dispatch(self.s, tid, 1)
        self.assertEqual([d["cwd"] for d in self.pool[1:]], [str(self.ui), grant["checkout"]])
        self.assertEqual(self.pool[0]["argv"][0], hc.CODEX)
        self.assertEqual(
            self.pool[1]["argv"][:3], ["/usr/bin/env", "PYTHONDONTWRITEBYTECODE=1", hc.CODEX]
        )
        self.assertEqual(self.pool[2]["argv"][0], hc.CODEX)
        for terminal in self.pool:
            self.register(terminal)
        status = dashboard.status(self.s, True)
        for agent in [status["coordinator"], *status["workers"]]:
            self.assertEqual(agent["launch_access"], "full")
            self.assertTrue(agent["runtime_current"])
        for argv in self.launches:
            self.assertIn("pstack_read", argv[-1])
            self.assertNotIn("$poteto-mode", argv[-1])
        self.assertEqual(startup.start(self.s)["launch_access"], "full")

    def test_pr_tools_only_require_coordinator_refresh(self):
        first = startup.start(self.s)
        hc.dispatch(self.s, self.task()["id"], 1)
        self.assertIn("publish_pr(request_id, project, revision)", self.launches[0][-1])
        self.assertNotIn("publish_pr(request_id, project, revision)", self.launches[1][-1])
        self.assertEqual(self.pool[0]["labels"]["ork.runtime"], hc.COORDINATOR_RUNTIME)
        self.assertTrue(hc.supports_decision_threads(self.pool[0]))
        self.assertEqual(self.pool[1]["labels"]["ork.runtime"], hc.RUNTIME)
        for terminal in self.pool:
            self.register(terminal)
        self.pool[0]["labels"]["ork.runtime"] = hc.RUNTIME
        self.assertTrue(hc.supports_decision_threads(self.pool[0]))
        state = dashboard.status(self.s, True)
        self.assertFalse(state["coordinator"]["runtime_current"])
        self.assertTrue(state["workers"][0]["runtime_current"])
        result = startup.start(self.s)
        self.assertEqual(result["id"], first["id"])
        self.assertIn("PR/MR", result["notice"])
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys"}))

    def test_unstamped_mp4_sessions_stay_open_but_need_refresh(self):
        lead = startup.start(self.s)
        worker = hc.dispatch(self.s, self.task()["id"], 1)
        for terminal in self.pool:
            terminal["turn"] = 1
            terminal["labels"].pop("ork.build", None)
            self.assertTrue(hc.supports_decision_threads(terminal))
        self.s.sql("UPDATE sessions SET registered=1, ack=brief_rev")
        status = dashboard.status(self.s, True)
        self.assertFalse(status["coordinator"]["runtime_current"])
        self.assertFalse(status["workers"][0]["runtime_current"])
        self.assertEqual(status["coordinator"]["refresh_target"], lead["id"] + "/1")
        self.assertIn("refresh_target", status["workers"][0])
        self.assertEqual(status["workers"][0]["session_id"], worker["attempt_id"])
        self.assertFalse(startup.start(self.s)["runtime_current"])
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys", "label"}))

    def test_legacy_launcher_cannot_confirm_the_role_instructions(self):
        startup.start(self.s)
        hc.dispatch(self.s, self.task()["id"], 1)
        for terminal in self.pool:
            self.register(terminal)
        worker = self.pool[1]
        worker["labels"].pop("ork.build")
        result = dashboard.status(self.s, True)
        self.assertIs(result["coordinator"]["runtime_current"], True)
        self.assertIs(result["workers"][0]["runtime_current"], False)
        self.assertNotIn("kill", self.calls)

    def test_runtime_requires_registration_by_the_serving_process(self):
        lead = startup.start(self.s)
        worker = hc.dispatch(self.s, self.task()["id"], 1)
        self.assertIsNone(lead["runtime_current"])
        status = dashboard.status(self.s, True)
        self.assertIsNone(status["workers"][0]["runtime_current"])
        self.assertNotIn("refresh_target", status["coordinator"])
        self.assertEqual(startup.start(self.s, refresh=True)["action"], "focused")
        self.assertNotIn("kill", self.calls)
        for terminal in self.pool:
            terminal["turn"] = 1
            with patch.dict(hc.LOADED_BUILDS, coordinator="old", worker="old"):
                self.register(terminal)
        self.s.sql("UPDATE sessions SET ack=brief_rev")
        status = dashboard.status(self.s, True)
        for row in (status["coordinator"], status["workers"][0]):
            self.assertIs(row["runtime_current"], False)
            self.assertIn("refresh_target", row)
        self.assertEqual(worker["attempt_id"], status["workers"][0]["session_id"])
        for terminal in self.pool:
            self.register(terminal)
            changes = self.s.db.total_changes
            self.register(terminal)
            self.assertEqual(self.s.db.total_changes, changes)
        status = dashboard.status(self.s, True)
        for row in (status["coordinator"], status["workers"][0]):
            self.assertIs(row["runtime_current"], True)
            self.assertNotIn("refresh_target", row)
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys", "label"}))

    def test_build_registration_is_bound_to_terminal_identity(self):
        lead = startup.start(self.s)
        self.register(self.pool[0])
        self.assertTrue(dashboard.status(self.s, True)["coordinator"]["runtime_current"])
        for field in ("terminal", "created_ms", "pid"):
            with self.subTest(field=field):
                session = self.s.binding(lead["id"])
                session[field] = "new"
                self.assertFalse(hc.session_current(self.s, session, self.pool[0]))

    def test_live_mcp_detects_source_drift_without_restarting(self):
        source = self.home / "source"
        for name in ("ork", "bin", "prompts"):
            shutil.copytree(
                hc.ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__")
            )
        with patch.object(hc, "ROOT", source):
            startup.start(self.s)
            hc.dispatch(self.s, self.task()["id"], 1)
            for terminal in self.pool:
                self.register(terminal)
                terminal["status"]["state"] = "working"
                terminal["turn"] = 1

            def check(lead, worker):
                result = dashboard.lead_view(self.s)
                for row, expected in (
                    (result["coordinator"], lead),
                    (result["workers"][0], worker),
                ):
                    self.assertIs(row["runtime_current"], expected)
                    self.assertNotIn("refresh_target", row)

            check(True, True)
            (source / "SHA256SUMS").write_text("only documentation changed")
            (source / "README.md").write_text("note")
            (source / "tests").mkdir()
            (source / "tests/extra.py").write_text("# test")
            check(True, True)
            new_module = source / "ork/extra.py"
            new_module.write_text("# new")
            check(False, False)
            new_module.unlink()
            check(True, True)
            for name, lead, worker in (
                ("ork/jobs.py", False, False),
                ("bin/ork.py", False, False),
                ("ork/schema.sql", False, False),
                ("prompts/pstack.md", False, False),
                ("prompts/worker.md", True, False),
                ("prompts/coordinator.md", False, True),
            ):
                with self.subTest(name=name):
                    path = source / name
                    original = path.read_bytes()
                    old = path.stat()
                    path.write_bytes(b"!" + original[1:])
                    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
                    check(lead, worker)
                    path.unlink()
                    check(lead, worker)
                    path.write_bytes(original)
                    check(True, True)
            self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys", "label"}))

    def test_pre_pstack_sessions_stay_open_until_requested_refresh(self):
        first = startup.start(self.s)
        worker = hc.dispatch(self.s, self.task()["id"], 1)
        for d in self.pool:
            d["labels"]["ork.runtime"] = "steering-v1"
        focused = startup.start(self.s)
        self.assertEqual(focused["id"], first["id"])
        self.assertFalse(focused["runtime_current"])
        self.assertIn("PStack", focused["notice"])
        current = dashboard.status(self.s, True)["workers"][0]
        self.assertFalse(current["runtime_current"])
        self.assertEqual(current["session_id"], worker["attempt_id"])
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys"}))

    def test_pre_inbox_sessions_stay_open_until_requested_refresh(self):
        first = startup.start(self.s)
        self.pool[0]["turn"] = 1
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (first["id"],))
        worker = hc.dispatch(self.s, self.task("existing")["id"], 1)
        for terminal in self.pool:
            terminal["labels"]["ork.runtime"] = "worker-tools-v5"
        current = dashboard.status(self.s, True)
        self.assertFalse(current["coordinator"]["runtime_current"])
        self.assertEqual(current["coordinator"]["refresh_target"], first["id"] + "/1")
        self.assertFalse(current["workers"][0]["runtime_current"])
        self.assertEqual(current["workers"][0]["session_id"], worker["attempt_id"])
        focused = startup.start(self.s)
        self.assertEqual(focused["id"], first["id"])
        self.assertIn("verifikasi tugas", focused["notice"])
        self.assertIn("konteks keputusan Inbox", focused["notice"])
        self.assertEqual(len(self.launches), 2)
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys"}))

    def test_source_drift_aborts_refresh_before_closing(self):
        first, probe, _, _ = self.stale_session()
        with (
            patch.dict(hc.LOADED_BUILDS, coordinator="old"),
            self.assertRaisesRegex(ValueError, "Sumber Ork"),
        ):
            startup.start(self.s, refresh=True)
        probe.assert_not_called()
        self.assertNotIn("kill", self.calls)
        self.assertEqual(self.s.lead()["id"], first["id"])

    def test_refresh_prechecks_the_shared_guide_before_closing(self):
        first, probe, _, _ = self.stale_session()
        with patch.object(hc, "ROOT", self.home), self.assertRaises(FileNotFoundError):
            (self.home / "prompts").mkdir()
            (self.home / "prompts/coordinator.md").write_text("valid")
            startup.start(self.s, refresh=True)
        probe.assert_not_called()
        self.assertNotIn("kill", self.calls)
        self.assertEqual(self.s.lead()["id"], first["id"])

    def test_existing_legacy_coordinator_is_preserved_with_restart_notice(self):
        first = startup.start(self.s)
        del self.pool[0]["labels"]["ork.access"]
        focused = startup.start(self.s)
        self.assertEqual(focused["id"], first["id"])
        self.assertEqual(focused["action"], "focused")
        self.assertEqual(focused["launch_access"], "unknown")
        self.assertIn("/exit", focused["notice"])
        self.assertEqual(len(self.pool), 1)
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys"}))

    def stale_session(self):
        first = startup.start(self.s, self.api)
        terminal = self.pool[0]
        terminal["labels"].pop("ork.runtime")
        terminal["turn"] = 1
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (first["id"],))
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home)))
        self.enterContext(patch("ork.hc.shutil.which", return_value="/mock/lsof"))
        probe = self.enterContext(patch("ork.hc.subprocess.run"))
        thread = "12345678-1234-1234-1234-123456789abc"
        log = self.home / "sessions" / f"rollout-date-{thread}.jsonl"
        log.parent.mkdir()
        meta = {"id": thread, "source": "cli", "cwd": first["root"]}
        log.write_text(json.dumps({"type": "session_meta", "payload": meta}) + "\n")
        probe.return_value = Mock(returncode=0, stdout=f"p{terminal['pid']}\nn{log}\n")
        return first, probe, log, thread

    def test_refresh_resumes_verified_thread_once_in_original_workspace(self):
        first, probe, _, thread = self.stale_session()
        new = startup.start(self.s, brief="continue", refresh=True)
        self.assertEqual(new["action"], "refreshed")
        self.assertIsNone(new["runtime_current"])
        self.register(self.pool[-1])
        self.assertTrue(dashboard.status(self.s, True)["coordinator"]["runtime_current"])
        self.assertEqual(new["root"], first["root"])
        self.assertEqual(self.launches[1][5:-1], ("resume", thread))
        self.assertIn("pstack_read", self.launches[1][-1])
        self.assertEqual(self.s.lead()["brief"], "continue")
        self.assertEqual(self.pool[0]["state"], "finished")
        self.assertEqual(self.s.rows("SELECT id FROM sessions WHERE active"), [{"id": new["id"]}])
        focused = startup.start(self.s, refresh=True)
        self.assertEqual(focused["id"], new["id"])
        self.assertEqual(focused["action"], "focused")
        probe.assert_called_once()
        self.assertEqual(probe.call_args.args[0], ["/mock/lsof", "-nP", "-p", "1", "-Fn"])
        self.assertEqual(self.calls.count("kill"), 1)
        self.assertEqual(len(self.launches), 2)
        self.assertTrue(set(self.calls).isdisjoint({"send", "keys"}))

    def test_refresh_keeps_claudia_live_when_reasoning_profile_conflicts(self):
        first, _, _, _ = self.stale_session()
        (self.home / "models_cache.json").write_text(
            '{"models":[{"slug":"alpha","visibility":"list",'
            '"supported_reasoning_levels":[{"effort":"high"}]}]}'
        )
        self.s.sql(
            "UPDATE agent_launches SET model='alpha',effort='high' WHERE session_id=?",
            (first["id"],),
        )
        profile = self.home / "ork-effort-high.config.toml"
        profile.write_text('model_reasoning_effort = "low"\n')
        with self.assertRaisesRegex(ValueError, "Profil Codex"):
            startup.start(self.s, refresh=True)
        self.assertNotIn("kill", self.calls)
        self.assertEqual(self.s.lead()["id"], first["id"])
        self.assertFalse(self.s.rows("SELECT 1 FROM metadata WHERE key='resume_pending'"))

    def test_refresh_preserves_current_provider_when_next_planner_changes(self):
        self.stale_session()
        models.configure(self.s, "planner", "opus", provider="claude", effort="high")
        row = startup.start(self.s, refresh=True)
        self.assertEqual(row["provider"], "codex")
        self.assertEqual(
            models.status(self.s)["settings"]["planner"]["effective"]["provider"], "claude"
        )
        self.assertEqual(models.status(self.s)["settings"]["qa"]["effective"]["provider"], "codex")

    def test_refresh_rechecks_panel_target_and_turn_before_closing(self):
        first, probe, _, _ = self.stale_session()
        target = dashboard.status(self.s, True)["coordinator"]["refresh_target"]
        self.assertEqual(target, first["id"] + "/1")
        for stale in (first["id"] + "/2", "different/1"):
            with self.assertRaisesRegex(ValueError, "berubah"):
                startup.start(self.s, refresh=True, target=stale)
        probe.assert_not_called()
        probe.side_effect = lambda *_, **kw: self.pool[0].update(turn=2) or probe.return_value
        with self.assertRaisesRegex(ValueError, "Giliran"):
            startup.start(self.s, refresh=True, target=target)
        self.assertNotIn("kill", self.calls)
        self.assertEqual(self.s.lead()["id"], first["id"])

    def test_refresh_keeps_resume_pointer_when_stop_response_is_lost(self):
        _, _, _, thread = self.stale_session()

        def stop_then_timeout(command, *args):
            result = self.core(command, *args)
            if command == "kill":
                raise subprocess.TimeoutExpired(command, 1)
            return result

        with (
            patch("ork.hc.call", side_effect=stop_then_timeout),
            self.assertRaises(subprocess.TimeoutExpired),
        ):
            startup.start(self.s, refresh=True)
        self.assertEqual(startup.start(self.s)["action"], "refreshed")
        self.assertEqual(self.launches[1][5:-1], ("resume", thread))
        self.assertEqual(self.calls.count("kill"), 1)

    def test_interrupted_refresh_retries_same_conversation_on_start(self):
        first, _, _, thread = self.stale_session()
        with patch("ork.hc.flags", side_effect=[[], ValueError]), self.assertRaises(ValueError):
            startup.start(self.s, refresh=True)
        self.assertIsNone(self.s.lead())
        with self.assertRaises(ValueError):
            startup.start(self.s, self.ui)
        new = startup.start(self.s)
        self.assertEqual(new["root"], first["root"])
        self.assertEqual(self.launches[-1][5:-1], ("resume", thread))
        self.assertFalse(self.s.rows("SELECT 1 FROM metadata WHERE key='resume_pending'"))
        self.assertEqual(self.calls.count("kill"), 1)

    def test_refresh_keeps_busy_blocked_or_changed_terminal(self):
        first, probe, _, _ = self.stale_session()
        for changes in (
            {"status": {"app": "codex", "state": "working"}},
            {"status": {"app": "codex", "state": "blocked"}},
            {"records": ["pending"]},
            {"turn": 0},
            {"foreground": {"name": "zsh", "pid": 1, "cwd": first["root"]}},
            {"pid": 999},
        ):
            with self.subTest(changes=changes), patch.dict(self.pool[0], changes):
                with self.assertRaises(ValueError):
                    startup.start(self.s, refresh=True)
                self.assertEqual(self.s.lead()["id"], first["id"])
        probe.assert_not_called()
        self.assertEqual(len(self.launches), 1)
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys"}))

    def test_refresh_rejects_foreign_or_ambiguous_thread_before_kill(self):
        first, probe, log, _ = self.stale_session()
        original = json.loads(log.read_text())
        for changes in ({"cwd": str(self.ui)}, {"source": "exec"}, {"id": "invalid"}):
            with self.subTest(changes=changes):
                entry = {**original, "payload": {**original["payload"], **changes}}
                log.write_text(json.dumps(entry))
                with self.assertRaises(ValueError):
                    startup.start(self.s, refresh=True)
        log.write_text(json.dumps(original))
        foreign = self.home / log.name
        foreign.write_text(log.read_text())
        other = log.with_name(log.name.replace("date", "other"))
        other.write_text(log.read_text())
        for output in ("", f"n{foreign}\n", f"n{log}\nn{other}\n"):
            probe.return_value.stdout = output
            with self.assertRaises(ValueError):
                startup.start(self.s, refresh=True)
        self.assertEqual(self.s.lead()["id"], first["id"])
        self.assertEqual(len(self.launches), 1)
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "keys"}))

    def test_two_processes_share_start_lock(self):
        barrier = threading.Barrier(2)

        def run(_):
            s = Store(self.home)
            try:
                barrier.wait(timeout=5)
                return startup.start(s)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(run, range(2)))
        self.assertEqual({r["action"] for r in results}, {"started", "focused"})
        self.assertEqual(len({r["id"] for r in results}), 1)

    def test_retire_finished_handoff_only_lead(self):
        first = startup.start(self.s, self.api, "first")
        self.assertEqual(first["root"], str(self.api))
        a = self.s.reserve(self.task()["id"], 1)
        event = self.s.event(None, "idea", "hello", "lead")
        self.pool[0].update(state="finished", foreground=None, status=None)
        new = startup.start(self.s)
        self.assertNotEqual(first["id"], new["id"])
        self.assertTrue(self.s.binding(a["id"])["active"])
        self.assertEqual(
            self.s.one("select target from deliveries where event_id=?", event)["target"], new["id"]
        )
        self.assertEqual(
            self.s.one("select active from sessions where id=?", first["id"])["active"], 0
        )

    def test_changed_or_missing_target_never_gets_prompt(self):
        first = startup.start(self.s)
        d = self.pool.pop()
        self.focus.reset_mock()
        for pool in [
            [],
            [d, d],
            [dict(d, pid=901, state="finished")],
            [dict(d, foreground={"name": "zsh", "pid": 1})],
            [dict(d, created_ms=333)],
            [dict(d, labels={})],
        ]:
            self.pool = pool
            with self.assertRaises(ValueError):
                startup.start(self.s, brief="do this")
            self.assertEqual(self.s.lead()["id"], first["id"])
        self.focus.assert_not_called()
        self.assertTrue(set(self.calls).isdisjoint({"kill", "send", "read", "keys"}))

    def test_lost_attach_recovers_existing_lead(self):
        lead = startup.start(self.s)
        self.s.sql("update sessions set terminal=NULL,created_ms=NULL,pid=NULL")
        self.assertEqual(startup.start(self.s)["id"], lead["id"])
        self.assertEqual(len(self.pool), 1)

    def test_preflight_failure_does_not_strand_reservation(self):
        with patch("ork.hc.flags", side_effect=ValueError), self.assertRaises(ValueError):
            startup.start(self.s)
        self.assertIsNone(self.s.lead())
        self.assertFalse(self.pool)
        self.assertEqual(startup.start(self.s)["action"], "started")

    def test_bad_paths_never_launch(self):
        (self.home / "workspace").symlink_to(self.api, target_is_directory=True)
        with self.assertRaises(ValueError):
            startup.start(self.s)
        with self.assertRaises(ValueError):
            startup.start(self.s, self.api / "states.json")
        self.assertIsNone(self.s.lead())

    def test_active_session_never_silently_replays_another_brief(self):
        first = startup.start(self.s, brief="first")
        second = startup.start(self.s, self.ui, "other")
        self.assertIn("notice", second)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(self.s.lead()["brief"], "first")
        self.assertNotIn("send", self.calls)


class AppAndCLI(Base):
    def test_cold_app_launch_selects_layout(self):
        with (
            patch("ork.startup.shutil.which", return_value="/bin/app"),
            patch("ork.startup.subprocess.run"),
            patch("ork.startup.subprocess.Popen") as popen,
            patch(
                "ork.startup._app_status",
                side_effect=[None, {"layout": "main"}, {"layout": "ork-codex"}],
            ),
            patch("ork.startup._action") as action,
        ):
            self.assertEqual(startup.prepare(self.home), "/bin/app")
            popen.assert_called_once()
            action.assert_called_once_with("/bin/app", "layout.switch", "--name", "ork-codex")

    def test_app_already_open(self):
        with (
            patch("ork.startup.shutil.which", return_value="/bin/app"),
            patch("ork.startup.subprocess.run"),
            patch("ork.startup.subprocess.Popen") as popen,
            patch("ork.startup._app_status", return_value={"layout": "ork-codex"}),
            patch("ork.startup._action") as action,
        ):
            startup.prepare(self.home)
            popen.assert_not_called()
            action.assert_not_called()

    def run_ork(self, *argv):
        result = subprocess.run(
            [str(hc.ROOT / "bin/ork"), *argv],
            cwd=self.ui,
            env={**os.environ, "ORK_HOME": str(self.home)},
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(result.stdout)

    def test_real_project_commands_persist(self):
        self.assertEqual(self.run_ork("project", "list"), self.s.projects())
        self.assertEqual(self.run_ork("project", "info", "ui")["root"], str(self.ui))
        self.run_ork("project", "remove", "ui")
        self.assertEqual(len(self.run_ork("status")["projects"]), 1)
        self.assertTrue((self.ui / "states.json").is_file())
        self.run_ork("project", "add", "ui", str(self.ui))
        self.assertEqual(len(self.run_ork("project", "list")), 2)
