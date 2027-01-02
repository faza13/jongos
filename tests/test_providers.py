"""Selection, concurrent edits, terminal checks and history for mixed Ork teams."""

import json
import os
import sqlite3
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, mcp, models, providers, scheduler, tracker
from tests.test_store import Base


class Providers(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(
            patch.dict(
                os.environ,
                CODEX_HOME=str(self.home),
                HOME=str(self.home.parent),
                CLAUDE_CONFIG_DIR=str(self.home.parent / ".claude"),
                ANTHROPIC_MODEL="",
                CLAUDE_CODE_EFFORT_LEVEL="",
            )
        )
        self.enterContext(
            patch("ork.providers.shutil.which", side_effect=lambda name: "/cli/" + name)
        )
        self.enterContext(patch("ork.agy.connected", return_value=True))
        self.cache = self.home / "models_cache.json"
        self.cache.write_text(
            json.dumps(
                {
                    "models": [
                        {
                            "visibility": "list",
                            "slug": "alpha",
                            "supported_reasoning_levels": [{"effort": "low"}, {"effort": "ultra"}],
                        },
                        {
                            "visibility": "list",
                            "slug": "beta",
                            "default_reasoning_level": "medium",
                            "supported_reasoning_levels": [{"effort": "medium"}],
                        },
                    ]
                }
            )
        )
        self.cfg = self.home / "config.toml"
        self.cfg.write_text('model = "alpha"\nmodel_reasoning_effort = "ultra"\n')
        self.s.sql(
            "INSERT INTO metadata VALUES('catalog:agy',?)",
            (json.dumps(["gemini-example-high", "gemini-other"]),),
        )

    def coordinator(self):
        with patch("ork.hc.launch", side_effect=lambda _, a: a):
            a = hc.start(self.s, self.home, "")
        self.s.sql("UPDATE sessions SET terminal='t1', pid=12, created_ms=9 WHERE id=?", (a["id"],))
        return self.s.binding(a["id"])

    def test_codex_workers_pin_agents_defaults_separately_from_main_session(self):
        base = self.cfg.read_text()
        self.cfg.write_text(
            base + '[agents]\ndefault_subagent_model = "beta"\n'
            'default_subagent_reasoning_effort = "medium"\n'
        )
        lead = self.coordinator()
        self.assertEqual(
            models.saved(self.s, lead["id"]), providers.choice("codex", "alpha", "ultra")
        )
        workers = []
        for job in ("BE", "FE", "REVIEW", "QA"):
            task = self.task(job, job=job)
            cfg = models.status(self.s, task["id"])["task"]
            self.assertEqual(cfg["source"], "provider_default")
            self.assertEqual(cfg["effective"], providers.choice("codex", "beta", "medium"))
            workers.append(self.s.reserve(task["id"], 1))
        self.cfg.write_text(base + '[agents]\ndefault_subagent_reasoning_effort = "low"\n')
        for worker in workers:
            self.assertEqual(
                models.launch_options(self.s, worker),
                ["--model", "beta", "--profile", "ork-effort-medium"],
            )
        for session, effort in ((lead, "ultra"), (workers[0], "medium")):
            config = models.resume_config(self.s, session["id"])
            args = providers.codex_options(config)
            profile = self.home / (args[args.index("--profile") + 1] + ".config.toml")
            self.assertEqual(tomllib.loads(profile.read_text()), {"model_reasoning_effort": effort})
        for role in ("worker", "reviewer", "qa"):
            self.assertEqual(
                models.status(self.s)["settings"][role]["effective"],
                providers.choice("codex", "alpha", "low"),
            )

    def test_concurrent_codex_launches_keep_independent_profiles(self):
        before = self.cfg.read_bytes()
        levels = ["low", "ultra"] * 8
        configs = [providers.choice("codex", "alpha", level) for level in levels]
        with ThreadPoolExecutor(8) as pool:
            results = pool.map(providers.codex_options, configs)
            for level, args in zip(levels, results, strict=True):
                self.assertEqual(args, ["--model", "alpha", "--profile", f"ork-effort-{level}"])
                path = self.home / (args[-1] + ".config.toml")
                self.assertEqual(tomllib.loads(path.read_text()), {"model_reasoning_effort": level})
        self.assertEqual(self.cfg.read_bytes(), before)
        self.assertEqual(
            providers.codex_options(providers.choice("codex", "alpha")), ["--model", "alpha"]
        )

    def test_codex_project_trust_survives_reviewer_launch(self):
        config = providers.choice("codex", "alpha", "medium")
        args = providers.codex_options(config)
        profile = self.home / "ork-effort-medium.config.toml"
        initial = profile.read_text()
        trust = '[projects."/tmp/new repo"]\ntrust_level = "trusted"\n'
        trust += '[projects."/tmp/other"]\ntrust_level = "untrusted"\n'
        profile.write_text(initial + trust)
        self.assertEqual(providers.codex_options(config), args)
        self.assertEqual(profile.read_text(), initial + trust)
        for extra in (
            "projects = 1",
            '[projects]\npath = "trusted"',
            '[projects."relative"]\ntrust_level = "trusted"',
            '[projects."/tmp/repo"]\ntrust_level = "unknown"',
            trust + 'command = "extra"',
            trust + '[mcp_servers.other]\ncommand = "extra"',
        ):
            with self.subTest(extra=extra), self.assertRaises(providers.Unavailable):
                profile.write_text(initial + extra)
                providers.codex_options(config)

    def test_codex_rejects_conflicting_or_unsafe_profiles(self):
        profile = self.home / "ork-effort-low.config.toml"
        profile.write_text('model_reasoning_effort = "low"\nmodel = "beta"\n')
        original = profile.read_bytes()
        config = providers.choice("codex", "alpha", "low")
        with self.assertRaises(ValueError):
            providers.codex_options(config)
        self.assertEqual(profile.read_bytes(), original)
        profile.unlink()
        other = self.home / "other.toml"
        other.write_text('model_reasoning_effort = "low"\n')
        profile.symlink_to(other)
        with self.assertRaises(ValueError):
            providers.codex_options(config)
        self.assertTrue(profile.is_symlink())
        with self.assertRaises(ValueError):
            providers.codex_options(providers.choice("codex", "alpha", "../other"))

    def test_codex_agent_effort_overrides_main_and_respects_explicit_choices(self):
        self.cfg.write_text(
            self.cfg.read_text() + '[agents]\ndefault_subagent_reasoning_effort = "low"\n'
        )
        models.configure(self.s, "reviewer", None, follow=True)
        models.configure(self.s, "qa", "alpha", effort="ultra")
        models.configure(self.s, "worker", None, reset=False)
        settings = models.status(self.s)["settings"]
        for role in ("planner", "reviewer", "qa"):
            self.assertEqual(
                settings[role]["effective"], providers.choice("codex", "alpha", "ultra")
            )
        self.assertEqual(settings["worker"]["effective"], providers.choice("codex", "alpha", "low"))
        task = self.task()["id"]
        for effort, expected in ((None, "low"), ("ultra", "ultra")):
            choice = models.configure(
                self.s, "worker", "alpha", effort=effort, task_id=task, revision=1
            )["task"]
            self.assertEqual(choice["effective"], providers.choice("codex", "alpha", expected))

    def test_partial_codex_agents_defaults_merge_with_profile_and_catalog(self):
        self.cfg.write_text(
            'profile = "work"\nmodel = "beta"\n[agents]\ndefault_subagent_model = "alpha"\n'
            '[profiles.work]\nmodel_reasoning_effort = "ultra"\n'
        )
        self.assertEqual(
            models.status(self.s)["settings"]["worker"]["effective"],
            providers.choice("codex", "alpha", "ultra"),
        )
        self.cfg.write_text(
            self.cfg.read_text()
            + '[profiles.work.agents]\ndefault_subagent_reasoning_effort = "low"\n'
        )
        settings = models.status(self.s)["settings"]
        self.assertEqual(
            settings["planner"]["effective"], providers.choice("codex", "beta", "medium")
        )
        self.assertEqual(settings["worker"]["effective"], providers.choice("codex", "alpha", "low"))
        data = models.configure(self.s, "worker", "beta")
        self.assertEqual(
            data["settings"]["worker"]["effective"], providers.choice("codex", "beta", "medium")
        )

    def test_active_provider_uses_its_defaults_at_each_reservation(self):
        lead = self.coordinator()
        self.cfg.write_text('model = "beta"\n')
        models.configure(self.s, "planner", "opus", provider="claude", effort="max")
        self.assertEqual(
            models.status(self.s)["settings"]["planner"]["effective"]["provider"], "claude"
        )
        for job in ("BE", "QA", "REVIEW"):
            task = self.task(job, job=job)
            cfg = models.status(self.s, task["id"])["task"]
            self.assertEqual(cfg["effective"], providers.choice("codex", "beta", "medium"))
            self.assertEqual(cfg["source"], "provider_default")
            a = self.s.reserve(task["id"], 1)
            self.assertEqual(
                models.launch_options(self.s, a),
                ["--model", "beta", "--profile", "ork-effort-medium"],
            )
        self.assertEqual(
            models.saved(self.s, lead["id"]), providers.choice("codex", "alpha", "ultra")
        )
        hc.retire(self.s, lead)
        self.assertEqual(
            models.status(self.s)["settings"]["worker"]["effective"],
            providers.choice("claude"),
        )

    def test_default_follow_and_custom_are_distinct_when_claudia_changes(self):
        models.configure(self.s, "planner", "beta", effort="medium")
        default = providers.choice("codex", "alpha", "ultra")
        self.assertEqual(models.status(self.s)["settings"]["worker"]["effective"], default)
        models.configure(self.s, "worker", None, follow=True)
        models.configure(self.s, "reviewer", None, provider="codex", reset=False)
        old = models.status(self.s)["settings"]["worker"]
        self.assertEqual(old["source"], "planner")
        self.assertEqual(old["effective"], providers.choice("codex", "beta", "medium"))
        data = models.configure(self.s, "planner", "opus", provider="claude", effort="max")
        self.assertEqual(
            data["settings"]["worker"]["effective"], providers.choice("claude", "opus", "max")
        )
        self.assertEqual(data["settings"]["reviewer"]["effective"], default)
        self.assertEqual(data["settings"]["qa"]["effective"], providers.choice("claude"))
        with self.assertRaisesRegex(ValueError, "berubah"):
            models.configure(self.s, "worker", None, token=old["token"])
        models.configure(self.s, "worker", "beta")
        data = models.configure(self.s, "worker", None)
        self.assertEqual(data["settings"]["worker"]["source"], "provider_default")
        self.assertEqual(data["settings"]["worker"]["effective"], providers.choice("claude"))

    def test_unknown_default_leaves_flags_to_provider_and_preserves_launch(self):
        models.configure(self.s, "planner", "alpha", effort="ultra")
        self.coordinator()
        self.cfg.unlink()
        worker = self.s.reserve(self.task()["id"], 1)
        self.cfg.write_text('model = "beta"\n')
        self.assertEqual(models.launch_options(self.s, worker), [])
        self.assertEqual(models.saved(self.s, worker["id"]), providers.choice("codex"))
        self.assertEqual(models.status(self.s)["settings"]["worker"]["effective"]["model"], "beta")

    def test_legacy_roles_and_legacy_active_claudia(self):
        self.s.sql("INSERT INTO metadata VALUES('model:qa','beta')")
        lead = self.coordinator()
        self.s.sql("DELETE FROM agent_launches WHERE session_id=?", (lead["id"],))
        self.s.sql("INSERT INTO model_launches VALUES(?,?)", (lead["id"], "beta"))
        data = models.configure(self.s, "planner", "opus", provider="claude")
        self.assertEqual(
            data["settings"]["qa"]["effective"], providers.choice("codex", "beta", "medium")
        )
        self.assertEqual(
            data["settings"]["worker"]["effective"], providers.choice("codex", "alpha", "ultra")
        )
        models.configure(self.s, "qa", None)
        self.assertIsNone(models.status(self.s)["settings"]["qa"]["override"])

    def test_task_role_reset_and_immutable_launch(self):
        models.configure(self.s, "planner", "sonnet", provider="claude", effort="high")
        self.coordinator()
        first = self.task("qa1", job="QA")["id"]
        second = self.task("qa2", job="QA")["id"]
        models.configure(self.s, "qa", "beta")

        def task_choice(model):
            return models.configure(
                self.s, "qa", model, provider="agy", task_id=first, revision=1, reset=model is None
            )["task"]

        self.assertEqual(
            task_choice("gemini-example-high")["effective"],
            providers.choice("agy", "gemini-example-high", "high"),
        )
        self.assertEqual(models.status(self.s, second)["task"]["source"], "qa")
        self.assertEqual(
            task_choice(None)["effective"], providers.choice("codex", "beta", "medium")
        )
        models.configure(self.s, "qa", None)
        self.assertEqual(
            models.status(self.s, first)["task"]["effective"],
            providers.choice("claude"),
        )
        a = self.s.reserve(first, 1)
        models.configure(self.s, "qa", "beta")
        cfg = models.launch_config(self.s, a)
        self.assertEqual(cfg, providers.choice("claude"))
        with self.assertRaisesRegex(ValueError, "diambil"):
            task_choice("gemini-example-high")
        row = models.history(self.s, first)[0]
        self.assertEqual(
            [row[k] for k in ("provider", "requested", "effort", "source", "actual")],
            ["claude", None, None, "provider_default", None],
        )

    def test_stale_and_wrong_task_inputs_leave_schedule_unchanged(self):
        task = self.task(job="QA")["id"]
        with patch("ork.scheduler.drain"):
            scheduler.schedule(self.s, task, 1, 70)
        token = models.status(self.s, task)["task"]["token"]
        models.configure(self.s, "qa", "sonnet", provider="claude", effort="high")
        after = models.status(self.s, task)["task"]["token"]
        for role, rev, key in (
            ("qa", 2, token),
            ("worker", 2, after),
            ("qa", 1, after),
            ("planner", 2, after),
        ):
            with self.assertRaises(ValueError):
                models.configure(self.s, role, "alpha", task_id=task, revision=rev, token=key)
        models.configure(self.s, "qa", "alpha", effort="low", task_id=task, revision=2, token=after)
        self.assertEqual(self.s.task(task)["revision"], 2)
        self.assertTrue(scheduler.has_ready(self.s))
        self.assertEqual(
            self.s.one("SELECT priority FROM schedules WHERE task_id=?", task)["priority"], 70
        )
        self.assertEqual(models.status(self.s, task)["task"]["source"], "task")

    def test_unsupported_combinations_and_missing_cli(self):
        for provider, model, effort in (
            ("claude", "alpha", None),
            ("claude", "haiku", "max"),
            ("agy", "gemini-example-high", "low"),
            ("codex", "alpha", "max"),
            ("codex", "--help", None),
            ("codex", None, "low"),
            ("other", None, None),
        ):
            with self.assertRaises(ValueError):
                models.configure(self.s, "planner", model, provider=provider, effort=effort)
        models.configure(self.s, "qa", "sonnet", provider="claude")
        task = self.task(job="QA")["id"]
        with (
            patch("ork.providers.shutil.which", return_value=None),
            self.assertRaisesRegex(ValueError, "claude"),
        ):
            self.s.reserve(task, 1)
        self.assertEqual(self.s.task(task)["state"], "queued")
        self.assertFalse(self.s.rows("SELECT id FROM sessions WHERE active"))

    def test_discovery_explicit_and_failed_refresh_keeps_good_list(self):
        output = "Fetching models...\ngemini-one-high\tNeon\n--bad\tbad\ninvalid name\tx\nsk-proj-hidden\tx\ngemini-one-high\tNeon\n"
        with patch(
            "ork.providers.subprocess.run", return_value=subprocess.CompletedProcess([], 0, output)
        ) as run:
            models.status(self.s)
            run.assert_not_called()
            providers.discover_agy(self.s)
            self.assertEqual(run.call_args.args[0], ["/cli/agy", "models"])
        with (
            patch("ork.providers.subprocess.run", side_effect=subprocess.TimeoutExpired("agy", 20)),
            self.assertRaises(ValueError),
        ):
            providers.discover_agy(self.s)
        self.assertEqual(
            models.status(self.s)["providers"]["agy"]["models"],
            [{"id": "gemini-one-high", "efforts": ["high"], "default": "high"}],
        )

    def test_mixed_provider_terminal_identity_and_mcp(self):
        for provider, model, effort, app, name in (
            ("claude", "opus", "max", "claude-code", "2.1.352"),
            ("agy", "gemini-example-high", "high", "antigravity", "agy"),
        ):
            models.configure(self.s, "worker", model, provider=provider, effort=effort)
            task = self.task(provider)["id"]
            a = self.s.reserve(task, 1)
            term = "t-" + provider
            argv = ["/cli/" + provider]
            d = {
                "address": term,
                "pid": 10,
                "created_ms": 5,
                "state": "live",
                "turn": 1,
                "cwd": a["root"],
                "argv": argv,
                "foreground": {"name": name, "pid": 10, "cwd": a["root"], "argv": argv},
                "status": {"app": app, "state": "idle"},
                "labels": {
                    "ork": self.s.instance,
                    "ork.session": a["id"],
                    "ork.provider": provider,
                },
            }
            a = hc.attach(self.s, a, d)
            self.assertTrue(hc.verified(self.s, a, d))
            for change in (
                {"status": {"app": "codex", "state": "idle"}},
                {"labels": dict(d["labels"], **{"ork.provider": "codex"})},
                {"foreground": dict(d["foreground"], name="zsh")},
                {"foreground": dict(d["foreground"], pid=9)},
                {"pid": 15},
                {"created_ms": 4},
                {"cwd": "/tmp"},
            ):
                self.assertFalse(hc.verified(self.s, a, {**d, **change}))
            if provider == "claude":
                self.assertFalse(hc.verified(self.s, a, {**d, "argv": ["/cli/wrong"]}))
            with patch.dict(os.environ, HC_TERMINAL_ID=term), patch("ork.hc.call", return_value=d):
                mcp.authorize(self.s, a["id"])
                self.assertTrue(self.s.binding(a["id"])["registered"])
                row = next(
                    w for w in dashboard.status(self.s, True)["workers"] if w["task_id"] == task
                )
                self.assertEqual(
                    (row["provider"], row["requested"], row["effort"]), (provider, model, effort)
                )
                self.assertNotIn("refresh_target", row)
            with patch("ork.tracker.subprocess.run") as run:
                self.assertEqual(list(tracker._verified(self.s, [a])), [])
                run.assert_not_called()

    def test_actual_cli_provider_and_task_tokens(self):
        def cli(*args):
            return json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-B",
                        str(Path(__file__).parents[1] / "bin/ork.py"),
                        "--home",
                        str(self.home),
                        "models",
                        *args,
                    ],
                    env={**os.environ, "PATH": str(self.home) + os.pathsep + os.environ["PATH"]},
                    text=True,
                )
            )

        for name in providers.NAMES:
            path = self.home / name
            path.write_text("#!/bin/sh\nexit 1\n")
            path.chmod(0o700)
        task = self.task()["id"]
        data = cli("list", "--task", task)
        token = data["task"]["token"]
        data = cli(
            "set",
            "worker",
            "sonnet",
            "--provider",
            "claude",
            "--effort",
            "high",
            "--token",
            token,
            "--task",
            task,
            "--revision",
            "1",
        )
        self.assertEqual(data["task"]["source"], "task")
        data = cli(
            "--task", task, "reset", "worker", "--revision", "1", "--token", data["task"]["token"]
        )
        self.assertEqual(data["task"]["source"], "provider_default")
        cli("set", "planner", "beta")
        data = cli("list", "--task", task)
        self.assertEqual(data["task"]["effective"], providers.choice("codex", "alpha", "ultra"))
        role = data["settings"]["worker"]
        cli("follow", "worker", "--token", role["token"])
        data = cli("list", "--task", task)
        self.assertEqual(data["task"]["source"], "planner")
        self.assertEqual(data["task"]["effective"], providers.choice("codex", "beta", "medium"))
        reset = cli("reset", "worker", "--token", data["settings"]["worker"]["token"])
        self.assertEqual(reset["settings"]["worker"], role)

    def test_old_mcp_cannot_dispatch_codex_over_an_explicit_override(self):
        task = self.task()["id"]
        models.configure(self.s, "worker", "opus", provider="claude", task_id=task, revision=1)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Perbarui sesi Ork"), self.s.tx():
            self.s.sql(
                "INSERT INTO sessions(id,task_id,root) VALUES('legacy',?,?)", (task, str(self.api))
            )
            self.s.sql("UPDATE tasks SET attempt_id='legacy' WHERE id=?", (task,))
        self.assertEqual(self.s.task(task)["state"], "queued")
        self.assertEqual(models.saved(self.s, self.s.reserve(task, 1)["id"])["provider"], "claude")

    def test_pre_upgrade_mcp_cannot_copy_planner_settings_without_opt_in(self):
        self.coordinator()
        task = self.task(job="QA")["id"]
        models.configure(self.s, "worker", None, follow=True)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "bawaan provider"), self.s.tx():
            self.s.sql(
                "INSERT INTO sessions(id,task_id,root) VALUES('legacy',?,?)", (task, str(self.api))
            )
            models.pin(self.s, "legacy", {"source": "planner", "effective": providers.choice()})
        self.assertIsNone(self.s.task(task)["attempt_id"])
        models.configure(self.s, "qa", None, follow=True)
        self.assertEqual(self.s.reserve(task, 1)["task_id"], task)

    def test_provider_launch_commands_do_not_leak_codex_flags(self):
        for provider, model in (("claude", "sonnet"), ("agy", "gemini-example-high")):
            models.configure(self.s, "worker", model, provider=provider, effort="high")
            task = self.task(provider)["id"]
            a = self.s.reserve(task, 1)
            with (
                patch("ork.hc.call") as call,
                patch("ork.hc.attach", return_value=a),
                patch("ork.hc._name_tab"),
                patch("ork.hc.flags", side_effect=AssertionError),
            ):
                hc.launch(self.s, a)
            args = call.call_args_list[0].args
            self.assertIn("ork.provider=" + provider, args)
            command = args[args.index("--") + 1 :]
            self.assertIn("/cli/" + provider, command)
            self.assertIn("--dangerously-skip-permissions", command)
            self.assertNotIn("--sandbox", command)
            self.assertEqual(command[command.index("--model") + 1], model)
            self.assertEqual(command[command.index("--effort") + 1], "high")
            self.assertIn("assignment", command[-1])
            if provider == "agy":
                self.assertEqual(command[-2], "--prompt-interactive")
                self.assertIn("ORK_AGY_SESSION=" + a["id"], command)
                self.assertIn("ORK_AGY_HOME=" + str(self.home), command)
                self.assertIn("--no-server", command)
            else:
                self.assertEqual(command[-2], "--")
                self.assertIn("--mcp-config", command)

    def test_known_provider_defaults_are_shared_and_not_written_back(self):
        settings = self.home.parent / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text(
            json.dumps({"model": "fable", "effortLevel": "xhigh", "private": "not-linked"})
        )
        data = models.configure(self.s, "planner", "opus", provider="claude", effort="max")
        self.assertEqual(
            data["settings"]["qa"]["effective"], providers.choice("claude", "fable", "xhigh")
        )
        self.assertNotIn("not-linked", json.dumps(data))
        agy = self.home.parent / ".gemini/antigravity-cli/settings.json"
        agy.parent.mkdir(parents=True)
        agy.write_text('{"model":"Gemini Example (High)"}')
        data = models.configure(self.s, "planner", "gemini-other", provider="agy", effort="low")
        self.assertEqual(
            data["settings"]["reviewer"]["effective"],
            providers.choice("agy", "gemini-example-high", "high"),
        )
        self.assertEqual(agy.read_text(), '{"model":"Gemini Example (High)"}')
