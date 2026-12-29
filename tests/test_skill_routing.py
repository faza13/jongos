import json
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

    def test_launch_flags_disable_other_servers_including_pstack(self):
        servers = [{"name": name, "enabled": True} for name in ("pstack_herdr", "other", "ork")]
        with patch("ork.hc.subprocess.check_output", return_value=json.dumps(servers)):
            args = hc.flags(self.s, self.s.lead())
        self.assertIn("mcp_servers.pstack_herdr.enabled=false", args)
        self.assertIn("mcp_servers.other.enabled=false", args)
        self.assertTrue(any(x.startswith("mcp_servers.ork={") for x in args))
        self.assertNotIn("mcp_servers.ork.enabled=false", args)
        self.assertNotIn("bridge.py", str(args))
        self.assertIn("multi_agent", args)
