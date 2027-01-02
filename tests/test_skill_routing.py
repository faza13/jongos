import json
import tomllib
from argparse import Namespace
from unittest.mock import patch

from ork import cli, hc, mcp, pstack
from ork.identity import PLAYERS
from tests.test_store import Base


class SkillRouting(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / "PStack skills"
        self.enterContext(patch.object(pstack, "ROOT", self.root))
        self.put(
            "poteto-mode/SKILL.md",
            "# Poteto mode\n## Principles\nChoose a principle\n## Autonomy\nUse any MCP tool.",
        )
        self.put("principle-prove-it-works/SKILL.md", "Verify the real artifact")
        self.put("poteto-mode/playbooks/investigation.md", "Trace the request")
        self.put(
            "swarm/SKILL.md",
            "1. State the done predicate.\n3. Pick the worker model from Cursor.\n"
            "Spawn all N workers in the cloud.\nEvery brief stands alone.",
        )
        self.enterContext(patch("ork.hc.launch", side_effect=lambda s, a: a))
        lead = hc.start(self.s, self.home, "Compare two files")
        self.lead = mcp.tools(self.s, lead["id"])

    def put(self, rel, content):
        path = self.root / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(content)

    def worker(self, job):
        task = self.task(job, job=job)
        session = self.s.reserve(task["id"], 1)
        return session["id"], mcp.tools(self.s, session["id"])

    def test_claudia_and_workers_receive_real_skill_text_and_can_read_more(self):
        self.put("principle-test-behavior-not-implementation/SKILL.md", "Assert visible outcomes")
        sid, worker = self.worker("QA")
        for tools, start in ((self.lead, "status"), (worker, "assignment")):
            context = tools[start][1]()["pstack"]
            self.assertTrue(context["available"])
            self.assertIn("swarm", context["skills"])
            self.assertEqual(context["playbooks"], ["investigation"])
            loaded = context["auto_loaded"]
            self.assertEqual(loaded["principle-prove-it-works"], "Verify the real artifact")
            self.assertIn("Choose a principle", loaded["poteto-mode"])
            self.assertNotIn("Use any MCP tool", json.dumps(context))
            get = tools["pstack_read"][1]
            self.assertEqual(get("playbooks/investigation")["markdown"], "Trace the request")
            swarm = get("swarm")["markdown"]
            self.assertIn("Every brief stands alone", swarm)
            self.assertIn("create_task", swarm)
            self.assertNotIn("cloud", swarm)
            self.assertNotIn("Cursor", swarm)
            self.assertNotIn("Use any MCP tool", get("poteto-mode")["markdown"])
        self.assertIn("Assert visible outcomes", loaded.values())
        self.assertNotIn("dispatch", worker)
        self.assertNotIn("spawn", self.lead)
        self.assertEqual(self.s.binding(sid)["ack"], 0)
        self.assertEqual(len(self.s.rows("SELECT id FROM tasks")), 1)

    def test_every_job_including_custom_can_use_guidance_without_changing_assignment(self):
        for job in (*PLAYERS, "CUSTOM"):
            with self.subTest(job=job):
                sid, actions = self.worker(job)
                assignment = actions["assignment"][1]()
                self.assertEqual(assignment["job"], job)
                self.assertEqual(assignment["brief"], "Read states")
                self.assertEqual(assignment["paths"], [])
                self.assertIn("poteto-mode", assignment["pstack"]["auto_loaded"])
                self.assertEqual(actions["ack"][1](1), {"ack": 1})
                self.s.sql("UPDATE sessions SET active=0 WHERE id=?", (sid,))

    def test_missing_pstack_preserves_existing_workflow(self):
        _, worker = self.worker("FE")
        with patch.object(pstack, "ROOT", self.root / "absent"):
            for tools, start in ((self.lead, "status"), (worker, "assignment")):
                result = tools[start][1]()["pstack"]
                self.assertFalse(result["available"])
                self.assertTrue(result["reason"])
                self.assertFalse(result["auto_loaded"])
            self.assertEqual(worker["ack"][1](1), {"ack": 1})
            self.assertEqual(worker["progress"][1]("check", "running"), {"ok": True})
        self.assertTrue(worker["assignment"][1]()["pstack"]["available"])

    def test_missing_or_corrupt_preferred_guide_is_visible_and_nonfatal(self):
        self.put("principle-experience-first/SKILL.md", "invalid\0text")
        _, actions = self.worker("FE")
        result = actions["assignment"][1]()["pstack"]
        self.assertIn("principle-experience-first", result["missing"])
        self.assertIn("principle-prove-it-works", result["auto_loaded"])
        self.assertTrue(result["available"])

    def test_guides_are_scoped_to_registered_sessions_and_catalog(self):
        sid, actions = self.worker("DATA")
        self.s.sql("UPDATE sessions SET terminal='t2' WHERE id=?", (sid,))
        msg = {
            "method": "tools/call",
            "params": {"name": "pstack_read", "arguments": {"name": "swarm"}},
        }
        with patch.dict("os.environ", {"HC_TERMINAL_ID": "t1"}):
            self.assertTrue(mcp.rpc(self.s, sid, actions, msg)["isError"])
        with patch.dict("os.environ", {"HC_TERMINAL_ID": "t2"}), patch("ork.hc.active"):
            result = mcp.rpc(self.s, sid, actions, msg)
            self.assertIn("Every brief stands alone", result["content"][0]["text"])
            for bad in ("../secret", "poteto-mode/worker", "missing", "/tmp/foo", 1):
                msg["params"]["arguments"]["name"] = bad
                self.assertTrue(mcp.rpc(self.s, sid, actions, msg)["isError"])

    def test_router_without_principles_disables_guidance_but_not_ork(self):
        self.put("poteto-mode/SKILL.md", "# Poteto mode\n## Autonomy\nUse any MCP tool")
        with patch("ork.cli.subprocess.check_output", return_value="v1"):
            state = cli.handle(self.s, Namespace(cmd="doctor"))["pstack"]
        self.assertFalse(state["available"])
        self.assertIn("Principles", state["reason"])
        self.assertFalse(self.lead["status"][1]()["pstack"]["available"])
        with self.assertRaises(ValueError):
            self.lead["pstack_read"][1]("swarm")

    def test_only_repeat_guides_for_new_revision_or_changed_content(self):
        sid, worker = self.worker("QA")
        for tools, start in ((self.lead, "status"), (worker, "assignment")):
            first = tools[start][1]()["pstack"]
            again = tools[start][1]()["pstack"]
            self.assertEqual(again["already_sent"], list(first["auto_loaded"]))
            self.assertEqual(again["auto_loaded"], {})
            self.assertIn("Choose a principle", tools["pstack_read"][1]("poteto-mode")["markdown"])
        self.s.sql("UPDATE sessions SET brief_rev=brief_rev+1 WHERE id=?", (sid,))
        self.assertEqual(worker["assignment"][1]()["pstack"], first)
        self.put("principle-prove-it-works/SKILL.md", "Updated guide")
        self.assertIn("Updated guide", worker["assignment"][1]()["pstack"]["auto_loaded"].values())

    def test_doctor_does_not_require_the_pstack_executable(self):
        with patch("ork.cli.subprocess.check_output", return_value="v1"):
            state = cli.handle(self.s, Namespace(cmd="doctor"))["pstack"]
            self.assertTrue(state["available"])
            self.assertEqual(state["skills"], 3)
            self.assertEqual(state["playbooks"], 1)
            self.assertEqual(state["root"], str(self.root))
            self.assertNotIn("Verify the real artifact", str(state))

    def test_launch_inherits_codex_tools_and_disables_only_multi_agent(self):
        sid, _ = self.worker("QA")
        for session in (self.s.lead(), self.s.binding(sid)):
            with (
                self.subTest(session=session["id"]),
                patch.object(hc, "BROWSERS", {"installed": False}),
                patch("ork.hc.subprocess.check_output", return_value="[]") as run,
            ):
                args = hc.flags(self.s, session)
                run.assert_not_called()
                self.assertEqual(args[:-1], ["--no-daemon", "--disable", "multi_agent", "-c"])
                servers = tomllib.loads(args[-1])["mcp_servers"]
                self.assertEqual(set(servers), {"ork"})
                self.assertEqual(servers["ork"]["args"][-2:], ["mcp", session["id"]])
                env = set(servers["ork"]["env_vars"])
                self.assertIn("CODEX_HOME", env)
                self.assertTrue(
                    env.isdisjoint(
                        {"GH_TOKEN", "GITHUB_TOKEN", "GITLAB_TOKEN", "GITLAB_ACCESS_TOKEN"}
                    )
                )
                config = {"SSH_AUTH_SOCK", "GH_CONFIG_DIR", "GLAB_CONFIG_DIR"}
                if session["task_id"]:
                    self.assertTrue(env.isdisjoint(config))
                    self.assertEqual(servers["ork"]["tool_timeout_sec"], 100)
                else:
                    self.assertTrue(config <= env)
                    self.assertEqual(servers["ork"]["tool_timeout_sec"], 1200)

    def test_decision_boundaries_reach_both_roles_and_inbox_tool(self):
        _, worker = self.worker("DEV")
        for role, tools in (("coordinator", self.lead), ("worker", worker)):
            with self.subTest(role=role):
                prompt = hc.role_prompt(role)
                policy = prompt.split("## PStack di Ork")[0]
                for term in ("pilihan teknis", "alasan", "bisnis", "kriteria", "paths"):
                    self.assertIn(term, policy.lower())
                description = tools["request_decision"][0]["description"]
                for term in ("technical", "business", "scope", "risk", "status=open"):
                    self.assertIn(term, description.lower())
        lead = hc.role_prompt("coordinator")
        self.assertIn("investigate_report", lead)
        for tool in ("replan_task", "resolve_conflict", "cancel_blocked"):
            self.assertIn(tool, lead)
            self.assertIn(tool, self.lead)
            self.assertNotIn(tool, worker)
        self.assertIn("tanpa pilihan pengguna", lead)
        self.assertIn("Jangan meminta izin untuk melewati", lead)
        self.assertIn("BLOCKED", hc.role_prompt("worker"))

    def test_obsolete_read_task_does_not_require_an_extra_inbox_decision(self):
        policy = hc.role_prompt("coordinator")
        cancel = self.lead["cancel_blocked"][0]["description"]
        decision = self.lead["request_decision"][0]["description"]
        self.assertIn("langsung panggil cancel_blocked tanpa request_decision", policy)
        self.assertIn("bukti pengganti", policy)
        self.assertIn("Jangan melepas worker agar bisa membatalkan tugas", policy)
        self.assertNotIn("Only on the user's explicit request", cancel)
        self.assertIn("without confirmation", cancel)
        self.assertIn("cancel_blocked", decision)
        self.assertIn("acceptance criteria", decision)

    def test_qa_recheck_instructions_reach_both_roles(self):
        _, worker = self.worker("QA")
        for role, tools in (("coordinator", self.lead), ("worker", worker)):
            with self.subTest(role=role):
                prompt = hc.role_prompt(role)
                self.assertIn("cocok 100%", prompt)
                self.assertIn("qa_recheck_task_id", prompt)
                self.assertIn("not_required", prompt)
                self.assertIn("not_required", tools["request_decision"][0]["description"])

    def test_pre_recovery_runtime_needs_refresh_but_keeps_inbox(self):
        old = hc.browser_mcp.runtime(hc.BROWSERS) + "-qa2-mp3"
        for coordinator, marker in ((False, old), (True, old + "-pr2-release-maint")):
            with self.subTest(coordinator=coordinator):
                data = {"labels": {"ork.access": "full", "ork.runtime": marker}}
                self.assertFalse(hc.current_runtime(data, coordinator=coordinator))
                self.assertTrue(hc.supports_decision_threads(data))

    def test_tools_refresh_preserves_v8_inbox_support(self):
        self.assertTrue(hc.RUNTIME.endswith("-qa2-mp4"))
        self.assertTrue(hc.COORDINATOR_RUNTIME.endswith("-qa2-mp4-pr2-release-maint"))
        for runtime, current, inbox in (
            ("worker-tools-v7", False, False),
            ("worker-tools-v8", False, True),
            ("worker-tools-v9", False, True),
            ("worker-tools-v10-000000000000", False, True),
            ("worker-tools-v10-000000000000-qa", False, True),
            ("worker-tools-v9-qa-pr", False, True),
            ("worker-tools-v10-000000000000-qa-pr", False, True),
            (hc.RUNTIME.removesuffix("-mp4"), False, True),
            (hc.RUNTIME.removesuffix("4"), False, True),
            (hc.RUNTIME.removesuffix("4") + "-pr2-release-maint", False, True),
            (hc.RUNTIME.removesuffix("4") + "2", False, True),
            (hc.RUNTIME.removesuffix("4") + "2-pr2-release-maint", False, True),
            (hc.RUNTIME + "-pr2", False, True),
            (hc.RUNTIME + "-pr2-release", False, True),
            (hc.COORDINATOR_RUNTIME, False, True),
            ("worker-tools-v10-invalid", False, False),
            (hc.RUNTIME, True, True),
        ):
            with self.subTest(runtime=runtime):
                data = {"labels": {"ork.access": "full", "ork.runtime": runtime}}
                data["labels"]["ork.build"] = hc.LOADED_BUILDS["worker"]
                self.assertEqual(hc.current_runtime(data), current)
                self.assertEqual(hc.supports_decision_threads(data), inbox)
                del data["labels"]["ork.access"]
                self.assertFalse(hc.supports_decision_threads(data))
