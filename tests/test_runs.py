import sys
import tempfile
import unittest
from pathlib import Path

from ork import integration, jobs
from ork.store import Store


class Runs(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.s = Store(root / "data")
        self.addCleanup(self.s.close)
        for alias in ("api", "ui"):
            path = root / alias
            path.mkdir()
            (path / "states").write_text("awal")
            self.s.register(alias, path, no_git=True)

    def report(self, task, content="baru", name="states"):
        session = self.s.reserve(task["id"], 1)
        agent = jobs.Agent(self.s, session["id"])
        agent.ack(1)
        (Path(session["root"]) / name).write_text(content)
        agent.submit_report(
            task["id"],
            "PASS",
            "ok",
            session["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            [name],
        )

    def pair(self, same=False):
        for i, alias in enumerate(("api", "api" if same else "ui")):
            name = "other" if i and same else "states"
            task = self.s.create("R", alias, "t" + str(i), "edit", "write", paths=[name])
            self.report(task, name=name)

    def plan(self, check="assert Path('../api/states').read_text()=='baru'"):
        return {
            "api": [
                sys.executable,
                "-c",
                "from pathlib import Path;Path('generated').touch();print('api ok')",
            ],
            "ui": [sys.executable, "-c", "from pathlib import Path;" + check],
        }

    def test_both_projects_and_explicit_confirmation(self):
        self.pair()
        result = integration.run(self.s, "R", self.plan())
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(len(result["tasks"]), 2)
        self.assertEqual(result["checks"][0]["output"], "api ok")
        self.assertFalse(self.s.rows("SELECT * FROM integrations"))
        self.assertFalse((Path(self.s.project("api")["root"]) / "generated").exists())
        self.assertEqual(integration.status(self.s, "R")["runs"], [result])
        jobs.confirm_integration(self.s, "R", None, run_id=result["id"])
        self.assertTrue(self.s.rows("SELECT * FROM integrations"))

    def test_failed_or_stale_runs_cannot_be_confirmed(self):
        self.pair()
        with self.assertRaises(ValueError):
            integration.run(self.s, "R", {"api": ["echo", "wrong"]})
        result = integration.run(self.s, "R", self.plan("raise SystemExit(3)"))
        self.assertEqual(result["state"], "FAIL")
        self.assertEqual(result["checks"][1]["exit_code"], 3)
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R", None, run_id=result["id"])
        passed = integration.run(self.s, "R", self.plan())
        from ork import verify

        ids = [result["id"], passed["id"]]
        compared = verify.status(self.s, passed["tasks"][0]["task_id"], ids)["comparison"]
        self.assertEqual([r["counts"]["PASS"] for r in compared], [1, 2])
        self.assertEqual(compared[0]["steps"][1]["actual"], "Kode keluar 3")
        self.assertNotIn("argv", str(compared))
        (Path(self.s.one("SELECT checkout FROM grants LIMIT 1")["checkout"]) / "states").write_text(
            "later"
        )
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R", None, run_id=passed["id"])
        self.assertFalse(self.s.rows("SELECT * FROM integrations"))

    def test_merge_two_tasks_one_project(self):
        self.pair(True)
        plan = {
            "api": [
                sys.executable,
                "-c",
                "from pathlib import Path; assert Path('states').read_text()==Path('other').read_text()=='baru'",
            ]
        }
        self.assertEqual(integration.run(self.s, "R", plan)["state"], "PASS")
        self.assertFalse((Path(self.s.project("api")["root"]) / "other").exists())

    def test_combined_node_reports_skipped_tests_even_at_exit_zero(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "api"
            folder.mkdir()
            script = folder / "test.cjs"
            for method, expected in (("test", "PASS"), ("test.skip", "SKIP")):
                script.write_text(f"const {{test}}=require('node:test'); {method}('ok',()=>{{}})")
                for reporter in ("tap", "spec"):
                    argv = ["node", "--test", "--test-reporter=" + reporter, script.name]
                    check = integration._execute(Path(root), "api", argv, 5)
                    self.assertEqual(check["exit_code"], 0)
                    self.assertEqual(check["state"], expected, check["output"])

    def test_combined_unittest_skip_and_empty_suite_are_not_a_full_pass(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "api"
            folder.mkdir()
            suite = folder / "test_check.py"
            for decorator, expected in (("", "PASS"), ("@unittest.skip('later')", "SKIP")):
                suite.write_text(
                    f"import unittest\nclass Check(unittest.TestCase):\n    {decorator}\n"
                    "    def test_check(self): pass\n"
                )
                check = integration._execute(
                    Path(root), "api", [sys.executable, "-B", "-m", "unittest"], 5
                )
                self.assertEqual(check["state"], expected)
            suite.unlink()
            check = integration._execute(
                Path(root), "api", [sys.executable, "-B", "-m", "unittest"], 5
            )
            self.assertEqual(check["state"], "FAIL")

    def test_timeout_and_missing_program(self):
        self.pair()
        plan = self.plan("import time;time.sleep(10)")
        plan["api"] = ["./tidak-ada"]
        result = integration.run(self.s, "R", plan, timeout=1)
        self.assertEqual(result["state"], "ERROR")
        self.assertEqual([r["state"] for r in result["checks"]], ["ERROR", "TIMEOUT"])

    def failed_workflow(self, check):
        from ork import workflow

        stages = [
            {
                "id": name,
                "job": job,
                "brief": "edit",
                "project": name,
                "depends_on": [],
                "priority": 50,
                "paths": ["states"],
            }
            for name, job in (("api", "BE"), ("ui", "FE"))
        ]
        flow = workflow._create(self.s, {"request_id": "R", "stages": stages})
        for stage in flow["stages"]:
            self.report(self.s.task(stage["task_id"]))
        return integration.run(self.s, "R", self.plan(check), max_repairs=1)

    def repair(self, failed, background=False, stage="api", automatic=False, name="states"):
        from unittest.mock import patch

        with patch(
            "ork.scheduler.hc.launch_worker", side_effect=lambda s, attempt: attempt
        ) as launch:
            args = ("R", failed["id"], stage, "Nilai harus tetap konsisten")
            repair = integration.heal(self.s, *args)
            self.assertEqual(integration.heal(self.s, *args), repair)
            launch.assert_called_once()
        with self.assertRaises(ValueError):
            integration.retest(self.s, "R", failed["id"])
        task = self.s.task(repair["task_id"])
        self.assertIn("Nilai harus tetap konsisten", task["title"])
        agent = jobs.Agent(self.s, task["attempt_id"])
        agent.ack(1)
        assignment = agent.assignment()
        self.assertEqual(assignment["paths"], [name])
        session = self.s.binding(task["attempt_id"])
        (Path(session["root"]) / name).write_text("fixed")
        agent.submit_report(
            task["id"],
            "PASS",
            "ok",
            session["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            [name],
        )
        if automatic:
            self.assertEqual(list(integration.pending(self.s)), ["R"])
            return integration.advance(self.s, "R", background=background)
        return integration.retest(self.s, "R", failed["id"], background=background)

    def test_one_repair_then_pass_still_needs_confirmation(self):
        initial = self.failed_workflow("assert Path('../api/states').read_text()=='fixed'")
        self.assertEqual(initial["state"], "FAIL")
        result = self.repair(initial)
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["parent"], initial["id"])
        self.assertFalse(self.s.rows("SELECT * FROM integrations"))
        self.assertEqual(integration.retest(self.s, "R", initial["id"]), result)
        self.assertEqual(len(integration.status(self.s, "R")["runs"]), 2)

    def test_stop_on_limit_and_drift(self):
        failed = self.failed_workflow("raise SystemExit(4)")
        task = failed["tasks"][0]
        path = (
            Path(
                self.s.one("SELECT checkout FROM grants WHERE task_id=?", task["task_id"])[
                    "checkout"
                ]
            )
            / "states"
        )
        path.write_text("edited")
        with self.assertRaises(ValueError):
            integration.heal(self.s, "R", failed["id"], "api", "bukti berubah")
        path.write_text("baru")
        last = self.repair(failed)
        self.assertEqual(last["state"], "FAIL")
        self.assertEqual(last["repairs_left"], 0)
        with self.assertRaises(ValueError):
            integration.heal(self.s, "R", last["id"], "ui", "lagi")
        self.assertEqual(len(self.s.rows("SELECT * FROM tasks")), 3)

    def test_new_failure_invalidates_prior_success(self):
        self.pair()
        passed = integration.run(self.s, "R", self.plan())
        jobs.confirm_integration(self.s, "R", None, run_id=passed["id"])
        integration.run(self.s, "R", self.plan("raise SystemExit(1)"))
        first = passed["tasks"][0]
        with self.assertRaisesRegex(ValueError, "tes gabungan"):
            jobs.review(self.s, first["task_id"], first["report_id"], "lama")

    def test_same_request_cannot_overlap_an_accepted_write_report(self):
        first = self.s.create("R", "api", "a", "edit", "write", paths=["states"])
        self.report(first)
        second = self.s.create("R", "api", "b", "edit", "write", paths=["states"])
        with self.assertRaisesRegex(ValueError, "Konflik"):
            self.s.reserve(second["id"], 1)

    def test_retest_returns_immediately_and_publishes_evidence(self):
        import time

        failed = self.failed_workflow("assert Path('../api/states').read_text()=='fixed'")
        started = self.repair(failed, background=True)
        self.assertEqual(started["state"], "RUNNING")
        end = time.monotonic() + 10
        while time.monotonic() < end:
            latest = integration.latest(self.s, "R")
            if latest["state"] != "RUNNING":
                break
            time.sleep(0.05)
        self.assertEqual(latest["id"], started["id"])
        self.assertEqual(latest["state"], "PASS")
        self.assertFalse(list(self.s.home.glob("integration-*")))

    def approve_combined(self, alias, check, revision=0):
        from ork import catalog

        tool = {
            "id": "combined",
            "required": True,
            "integration": True,
            "expected": "Combined checks pass",
            "argv": [sys.executable, "-c", "from pathlib import Path;" + check],
            "timeout": 15,
        }
        catalog.approve(self.s, alias, {"project": alias, "revision": revision, "tools": [tool]})

    def test_automatic_integration_needs_approved_commands_for_every_project(self):
        from ork import catalog, dashboard

        self.approve_combined("api", "assert Path('states').read_text()=='baru'")
        self.assertEqual(catalog.scenarios(self.s, "api", "DEV", ["states"]), [])
        self.pair()
        with self.assertRaisesRegex(ValueError, "untuk ui"):
            integration.advance(self.s, "R")
        self.assertFalse(list(integration.pending(self.s)))
        self.assertIsNone(integration.latest(self.s, "R"))
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "UNCONFIGURED")
        self.approve_combined("ui", "assert Path('../api/states').read_text()=='baru'")
        self.assertEqual(list(integration.pending(self.s)), ["R"])
        run = integration.advance(self.s, "R", background=False)
        self.assertEqual([c["project"] for c in run["checks"]], ["api", "ui"])
        self.assertEqual(run["state"], "PASS")
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["run"], run)
        self.assertFalse(integration.confirmed(self.s, "R"))
        self.assertEqual(integration.advance(self.s, "R"), run)
        jobs.confirm_integration(self.s, "R", None, run_id=run["id"])
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "CONFIRMED")
        self.assertEqual(integration.advance(self.s, "R"), run)
        self.assertTrue(integration.confirmed(self.s, "R"))

    def test_automatic_repair_without_prior_workflow(self):
        from ork import dashboard, workflow

        self.pair()
        self.approve_combined("api", "assert Path('states').read_text()=='fixed'")
        self.approve_combined("ui", "assert Path('states').read_text()=='baru'")
        failed = integration.advance(self.s, "R", background=False)
        self.assertEqual(failed["state"], "FAIL")
        self.assertEqual(failed["repairs_left"], 2)
        self.assertFalse(list(integration.pending(self.s)))
        self.assertEqual(integration.advance(self.s, "R"), failed)
        tid = next(t["task_id"] for t in failed["tasks"] if t["project"] == "api")
        result = self.repair(failed, stage=tid, automatic=True)
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["parent"], failed["id"])
        self.assertEqual(result["automatic"], failed["automatic"])
        self.assertEqual(result["repairs_left"], 1)
        self.assertNotEqual(workflow._load(self.s, "R")["tasks"][tid], tid)
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "PASS")
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_additional_test_can_be_revised_after_workflow_exists(self):
        from ork import limits, workflow

        limits.configure(self.s, {"max_workers": 6})
        self.pair(same=True)
        self.approve_combined("api", "assert Path('test_menu.py').read_text()=='fixed'")
        first = integration.advance(self.s, "R", background=False)
        original = workflow.from_tasks(self.s, "R")
        extra = self.s.create("R", "api", "diag", "Trace", "write", paths=["test_menu.py"])
        self.report(extra, name="test_menu.py")
        failed = integration.advance(self.s, "R", background=False)
        self.assertEqual(failed["parent"], first["id"])
        result = self.repair(failed, stage=extra["id"], automatic=True, name="test_menu.py")
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["repairs_left"], 0)
        current = workflow._load(self.s, "R")
        self.assertTrue(original["tasks"].items() <= current["tasks"].items())
        self.assertNotEqual(current["tasks"][extra["id"]], extra["id"])
        self.assertFalse(integration.confirmed(self.s, "R"))
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))

    def test_automatic_failure_budget_cannot_be_reset(self):
        self.pair()
        self.approve_combined("api", "raise AssertionError('failed')")
        self.approve_combined("ui", "pass")
        failed = integration.advance(self.s, "R", background=False)
        tid = next(t["task_id"] for t in failed["tasks"] if t["project"] == "api")
        for remaining in [1, 0]:
            failed = self.repair(failed, stage=tid, automatic=True)
            self.assertEqual(failed["state"], "FAIL")
            self.assertEqual(failed["repairs_left"], remaining)
        with self.assertRaisesRegex(ValueError, "Batas perbaikan"):
            integration.heal(self.s, "R", failed["id"], tid, "Ulang")
        self.assertEqual(integration.advance(self.s, "R"), failed)
        self.assertEqual(len(integration.status(self.s, "R")["runs"]), 3)

    def test_automatic_approval_change_invalidates_pass(self):
        from ork import dashboard

        self.pair(same=True)
        self.approve_combined("api", "assert Path('states').read_text()==Path('other').read_text()")
        run = integration.advance(self.s, "R", background=False)
        self.assertEqual(run["state"], "PASS")
        self.assertEqual(len(run["checks"]), 1)
        self.approve_combined("api", "pass", revision=1)
        with self.assertRaisesRegex(ValueError, "Izin tes gabungan berubah"):
            jobs.confirm_integration(self.s, "R", None, run_id=run["id"])
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "STALE")
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_refresh_uses_new_catalog_once_and_preserves_history(self):
        failed = self.exhausted()
        with self.assertRaisesRegex(ValueError, "belum berubah"):
            integration.refresh(self.s, "R", failed["id"])
        self.approve_combined("api", "print('new')", revision=1)
        with self.assertRaises(ValueError):
            integration.refresh(self.s, "R", failed["parent"])
        result = integration.refresh(self.s, "R", failed["id"], background=False)
        self.assertEqual((result["state"], result["repairs_left"]), ("PASS", 0))
        self.assertEqual(result["checks"][0]["output"], "new")
        self.assertEqual(result["refreshed_from"]["api"], failed["automatic"]["api"]["ref"])
        self.assertEqual(integration.refresh(self.s, "R", failed["id"]), result)
        self.assertEqual(integration.status(self.s, "R")["runs"][-2:], [failed, result])
        jobs.confirm_integration(self.s, "R", None, run_id=result["id"])
        self.approve_combined("api", "pass", revision=2)
        with self.assertRaisesRegex(ValueError, "sudah dikonfirmasi"):
            integration.refresh(self.s, "R", result["id"])

    def test_claudia_refresh_after_addition(self):
        import time
        from unittest.mock import patch

        from ork import hc, mcp

        failed = self.exhausted()
        integration.allow(self.s, "R", failed["id"])
        task = self.s.create("R", "api", "last", "fix", "write", paths=["final"])
        self.report(task, name="final")
        self.approve_combined("api", "assert Path('final').is_file()", revision=1)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            sid = hc.start(self.s, self.s.home, "test")["id"]
        action = "refresh_integration_approval"
        self.assertNotIn(action, mcp.tools(self.s, self.s.task(task["id"])["attempt_id"]))
        schema, refresh = mcp.tools(self.s, sid)[action]
        self.assertEqual(set(schema["inputSchema"]["properties"]), {"request_id", "run_id"})
        with self.assertRaisesRegex(ValueError, "Sesi Claudia"):
            integration.refresh(self.s, "R", failed["id"], coordinator="old")
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            queued = refresh("R", failed["id"])
        self.assertTrue(queued["refresh"])
        started = self.execute_runner(queued)
        self.assertEqual(started["refreshed_by"], sid)
        self.assertEqual(started["additional_tasks"], [task["id"]])
        self.assertEqual(started["repairs_left"], 0)
        end = time.monotonic() + 10
        while integration.latest(self.s, "R")["state"] == "RUNNING" and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(integration.latest(self.s, "R")["state"], "PASS")
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_refresh_keeps_skipped_check_blocking(self):
        import json

        self.pair(same=True)
        self.approve_combined("api", "pass")
        old = integration.advance(self.s, "R", background=False)
        self.approve_combined("api", "pass", revision=1)
        report = old["tasks"][0]["report_id"]
        body = json.loads(self.s.one("SELECT body FROM reports WHERE id=?", report)["body"])
        body["checks"].append({"name": "browser", "result": "SKIP"})
        self.s.sql("UPDATE reports SET body=? WHERE id=?", (json.dumps(body), report))
        with self.assertRaisesRegex(ValueError, report + ".*SKIP"):
            integration.refresh(self.s, "R", old["id"])
        self.assertEqual(integration.latest(self.s, "R"), old)

    def test_refresh_refuses_manual(self):
        self.pair()
        manual = integration.run(self.s, "R", self.plan())
        with self.assertRaisesRegex(ValueError, "otomatis"):
            integration.refresh(self.s, "R", manual["id"])

    def test_automatic_run_from_verified_coordinator_only(self):
        import time
        from unittest.mock import patch

        from ork import hc, mcp

        self.approve_combined("api", "import time;time.sleep(.25)")
        self.pair(same=True)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            sid = hc.start(self.s, self.s.home, "test")["id"]
        actions = mcp.tools(self.s, sid)
        self.assertEqual(
            set(actions["run_integration"][0]["inputSchema"]["properties"]), {"request_id"}
        )
        self.assertNotIn("confirm_integration", actions)
        self.assertNotIn("allow_integration", actions)
        self.s.sql("UPDATE sessions SET registered=1,terminal='t1' WHERE id=?", (sid,))
        with (
            patch("ork.mcp.authorize", side_effect=ValueError("wrong")),
            self.assertRaises(ValueError),
        ):
            mcp.resume_queue(self.s, sid)
        self.assertIsNone(integration.latest(self.s, "R"))
        with (
            patch("ork.mcp.authorize"),
            patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a) as launch,
        ):
            mcp.resume_queue(self.s, sid)
            mcp.resume_queue(self.s, sid)
            queued = actions["run_integration"][1]("R")
            launch.assert_called_once()
        self.assertNotIn("execute_integration", actions)
        self.assertIsNone(integration.latest(self.s, "R"))
        self.assertEqual(integration.status(self.s, "R")["runner"], queued)
        first = self.execute_runner(queued)
        self.assertEqual(actions["run_integration"][1]("R")["id"], first["id"])
        end = time.monotonic() + 10
        while integration.latest(self.s, "R")["state"] == "RUNNING" and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(integration.latest(self.s, "R")["state"], "PASS")
        self.assertEqual(len(integration.status(self.s, "R")["runs"]), 1)

    def test_repair_preserves_dependencies_and_waits_for_new_reports(self):
        from unittest.mock import patch

        from ork import dashboard, workflow

        parent = self.s.create("R", "api", "one", "update api", "write", paths=["states"])
        child = self.s.create(
            "R", "ui", "two", "update ui", "write", paths=["states"], depends_on=[parent["id"]]
        )
        self.approve_combined("api", "raise AssertionError()")
        self.approve_combined("ui", "pass")
        self.report(parent)
        self.assertFalse(list(integration.pending(self.s)))
        with self.assertRaises(ValueError):
            integration.advance(self.s, "R")
        jobs.review_dependency(self.s, parent["id"], parent["id"], "ok")
        self.report(child)
        failed = integration.advance(self.s, "R", background=False)
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, attempt: attempt):
            repair = integration.heal(self.s, "R", failed["id"], parent["id"], "Fix api")
        flow = workflow._load(self.s, "R")
        self.assertEqual(flow["tasks"][parent["id"]], repair["task_id"])
        replacement = self.s.task(flow["tasks"][child["id"]])
        self.assertEqual(replacement["state"], "queued")
        self.assertIn(repair["task_id"], replacement["depends"])
        self.assertFalse(list(integration.pending(self.s)))
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "REPAIRING")

    def test_manual_confirmation_and_manual_run_are_never_replaced(self):
        self.pair()
        self.approve_combined("api", "raise AssertionError()")
        self.approve_combined("ui", "pass")
        jobs.confirm_integration(self.s, "R", "Separate suite passed")
        self.assertFalse(list(integration.pending(self.s)))
        with self.assertRaisesRegex(ValueError, "sudah dikonfirmasi"):
            integration.advance(self.s, "R")
        self.assertIsNone(integration.latest(self.s, "R"))
        manual = integration.run(self.s, "R", self.plan("raise AssertionError()"))
        self.assertEqual(integration.advance(self.s, "R"), manual)
        self.assertFalse(list(integration.pending(self.s)))

    def test_approval_revoked_between_validation_and_execution(self):
        from unittest.mock import patch

        from ork import catalog

        self.pair()
        self.approve_combined("api", "pass")
        self.approve_combined("ui", "pass")
        execute = integration._execute

        def revoke(*args):
            catalog.approve(self.s, "ui", {"project": "ui", "revision": 1, "tools": []})
            return execute(*args)

        with patch("ork.integration._execute", side_effect=revoke) as invoked:
            result = integration.advance(self.s, "R", background=False)
            invoked.assert_called_once()
        self.assertEqual(result["state"], "STALE")
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_additional_scoped_fix_runs_same_checks_without_resetting_budget(self):
        from ork import dashboard

        self.pair(same=True)
        self.approve_combined("api", "assert Path('fix').is_file()")
        first = integration.advance(self.s, "R", background=False)
        self.assertEqual(first["state"], "FAIL")
        more = self.s.create("R", "api", "extra", "fix", "write", paths=["fix"])
        self.assertFalse(list(integration.pending(self.s)))
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "REPAIRING")
        self.report(more, name="fix")
        self.assertEqual(list(integration.pending(self.s)), ["R"])
        second = integration.advance(self.s, "R", background=False)
        self.assertEqual(second["parent"], first["id"])
        self.assertEqual(second["state"], "PASS")
        self.assertEqual(second["additional_tasks"], [more["id"]])
        self.assertEqual(second["repairs_left"], 1)
        self.assertEqual(second["automatic"], first["automatic"])
        self.assertEqual(len(second["tasks"]), 3)
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_extra_task_cannot_introduce_another_project_or_replace_a_report(self):
        self.pair(same=True)
        self.approve_combined("api", "raise AssertionError()")
        first = integration.advance(self.s, "R", background=False)
        self.approve_combined("ui", "pass")
        extra = self.s.create("R", "ui", "extra", "extra", "write", paths=["states"])
        self.report(extra)
        self.assertFalse(integration.extended(self.s, first))
        with self.assertRaisesRegex(ValueError, "Tunggu perbaikan"):
            integration.retest(self.s, "R", first["id"])
        self.s.change(extra["id"], "cancelled", "skip")
        more = self.s.create("R", "api", "extra", "fix", "write", paths=["fix"])
        self.report(more, name="fix")
        self.assertTrue(integration.extended(self.s, first))
        self.s.change(first["tasks"][0]["task_id"], "cancelled", "removed")
        self.assertFalse(integration.extended(self.s, first))

    def exhausted(self):
        from ork import limits

        limits.configure(self.s, {"max_workers": 6})
        self.pair(same=True)
        self.approve_combined("api", "assert Path('final').is_file()")
        result = integration.advance(self.s, "R", background=False)
        for name in ("third", "fourth"):
            task = self.s.create("R", "api", name, "fix", "write", paths=[name])
            self.report(task, name=name)
            result = integration.advance(self.s, "R", background=False)
        self.assertEqual((result["state"], result["repairs_left"]), ("FAIL", 0))
        return result

    def review_investigation(self, outcome="ISSUES", gaps=None):
        from unittest.mock import patch

        from ork import hc, mcp

        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            sid = hc.start(self.s, self.s.home, "test")["id"]
        actions = {name: tool[1] for name, tool in mcp.tools(self.s, sid).items()}
        task = self.s.create("R", "api", "investigate", "Periksa sesi", job="QA")
        session = self.s.reserve(task["id"], 1)
        worker = jobs.Agent(self.s, session["id"])
        worker.ack(1)
        worker.submit_report(
            "i14",
            outcome,
            "Pemeriksaan sesi",
            session["base_sha"],
            [],
            [{"name": "normal", "result": "PASS"}],
            gaps or [],
            [],
        )
        actions["review"](task_id=task["id"], report_id="i14", verdict="Investigasi selesai")
        events = [
            e for e in actions["next_events"](timeout_s=0) if e["kind"] == "integration_follow_up"
        ]
        return actions, events

    def test_read_issues_after_fail_need_scheduled_action_or_inbox(self):
        from unittest.mock import patch

        failed = self.exhausted()
        actions, events = self.review_investigation()
        (event,) = events
        self.assertIn(failed["id"], event["summary"])
        ack = actions["ack_event"]
        with self.assertRaisesRegex(ValueError, "follow_up_id"):
            ack(event["id"])
        with self.assertRaises(ValueError):
            ack(event["id"], follow_up_id=failed["tasks"][0]["task_id"])
        with patch("ork.scheduler.drain"):
            helper = actions["investigate_report"](event["task_id"], "i14", "FE", "Uji menu")
        ack(event["id"], follow_up_id=helper["id"])
        self.assertEqual(integration.latest(self.s, "R"), failed)
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))

    def test_follow_up_user_choice_requires_real_inbox_thread(self):
        from tests.test_inbox import DECISION

        self.exhausted()
        actions, events = self.review_investigation("PASS", ["Kontrak bisnis belum jelas"])
        (event,) = events
        with self.assertRaises(ValueError):
            actions["ack_event"](event["id"], follow_up_id="missing")
        decision = actions["request_decision"](**DECISION)
        actions["ack_event"](event["id"], follow_up_id=decision["id"])
        self.assertEqual(
            actions["decision_thread"](decision_id=decision["id"])["phase"], "waiting_user"
        )
        self.assertEqual(actions["request_decision"](**DECISION), decision)

    def test_superseded_follow_up_needs_no_new_work(self):
        failed = self.exhausted()
        actions, events = self.review_investigation()
        (event,) = events
        integration.allow(self.s, "R", failed["id"])
        task = self.s.create("R", "api", "diag", "Test", "write", paths=["final"])
        with self.assertRaises(ValueError):
            actions["ack_event"](event["id"], follow_up_id=task["id"])
        self.report(task, name="final")
        self.assertEqual(integration.advance(self.s, "R", background=False)["state"], "PASS")
        self.assertEqual(actions["ack_event"](event["id"]), {"ack": event["id"]})

    def test_no_follow_up_on_complete_read_after_failure(self):
        self.exhausted()
        self.assertFalse(self.review_investigation("PASS")[1])

    def test_follow_up_can_record_a_technical_stop(self):
        self.exhausted()
        actions, events = self.review_investigation()
        (event,) = events
        reason = "Lingkungan lokal tidak tersedia setelah pemeriksaan kedua"
        for _ in range(2):
            actions["ack_event"](event["id"], stop_reason=reason)
        rows = self.s.rows("SELECT summary FROM events WHERE kind='investigation_stopped'")
        self.assertEqual(rows, [{"summary": reason}])

    def test_no_follow_up_without_integration(self):
        self.assertFalse(self.review_investigation()[1])

    def test_no_follow_up_for_confirmed_failure(self):
        self.exhausted()
        jobs.confirm_integration(self.s, "R", "Uji manual terpisah")
        self.assertFalse(self.review_investigation()[1])

    def test_operator_allows_one_extra_round_without_rerunning_old_results(self):
        import json
        import subprocess

        failed = self.exhausted()
        self.assertEqual(integration.advance(self.s, "R"), failed)
        before = self.s.revision()
        for _ in range(2):
            cmd = [
                sys.executable,
                "-B",
                str(Path(__file__).resolve().parents[1] / "bin/ork.py"),
                "--home",
                str(self.s.home),
                "integration",
                "allow",
                "R",
                failed["id"],
            ]
            result = subprocess.run(cmd, check=False, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["repairs_left"], 1)
        self.assertEqual(self.s.revision(), before + 1)
        self.assertFalse(list(integration.pending(self.s)))
        allowed = integration.advance(self.s, "R")
        self.assertTrue(allowed.pop("repair_granted_at"))
        self.assertEqual(allowed, dict(failed, repairs_left=1))
        task = self.s.create("R", "api", "last", "fix", "write", paths=["final"])
        self.report(task, name="final")
        self.assertEqual(list(integration.pending(self.s)), ["R"])
        last = integration.advance(self.s, "R", background=False)
        self.assertEqual((last["state"], last["repairs_left"]), ("PASS", 0))
        self.assertEqual(last["parent"], failed["id"])
        self.assertEqual(last["additional_tasks"], [task["id"]])
        self.assertEqual(last["automatic"], failed["automatic"])
        self.assertFalse(integration.confirmed(self.s, "R"))
        for run in (failed, last):
            with self.assertRaises(ValueError):
                integration.allow(self.s, "R", run["id"])
        self.assertEqual(len(integration.status(self.s, "R")["runs"]), 4)

    def test_operator_can_unblock_already_reported_addition(self):
        from ork import dashboard

        failed = self.exhausted()
        task = self.s.create("R", "api", "last", "fix", "write", paths=["final"])
        self.report(task, name="final")
        self.assertFalse(list(integration.pending(self.s)))
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "FAIL")
        integration.allow(self.s, "R", failed["id"])
        self.assertEqual(list(integration.pending(self.s)), ["R"])
        self.assertEqual(integration.advance(self.s, "R", background=False)["state"], "PASS")

    def test_extra_round_rejects_changed_evidence_or_catalog(self):
        failed = self.exhausted()
        grant = self.s.one("SELECT checkout FROM grants ORDER BY rowid LIMIT 1")
        path = Path(grant["checkout"]) / "states"
        path.write_text("changed")
        with self.assertRaises(ValueError):
            integration.allow(self.s, "R", failed["id"])
        path.write_text("baru")
        self.approve_combined("api", "pass", revision=1)
        with self.assertRaisesRegex(ValueError, "Izin tes gabungan berubah"):
            integration.allow(self.s, "R", failed["id"])
        self.assertEqual(integration.latest(self.s, "R"), failed)

    def test_extra_round_rejects_unspent_budget_and_manual_runs(self):
        self.pair()
        self.approve_combined("api", "raise AssertionError()")
        self.approve_combined("ui", "pass")
        failed = integration.advance(self.s, "R", background=False)
        with self.assertRaises(ValueError):
            integration.allow(self.s, "R", failed["id"])
        manual = integration.run(self.s, "R", self.plan("raise AssertionError()"))
        with self.assertRaises(ValueError):
            integration.allow(self.s, "R", manual["id"])
        self.assertEqual(integration.latest(self.s, "R"), manual)

    def test_extra_round_rejects_replaced_report_even_with_identical_content(self):
        failed = self.exhausted()
        self.s.sql(
            "UPDATE reports SET id='replacement' WHERE id=?", (failed["tasks"][0]["report_id"],)
        )
        with self.assertRaises(ValueError):
            integration.allow(self.s, "R", failed["id"])
        self.assertEqual(integration.latest(self.s, "R"), failed)

    def test_extra_round_cannot_reopen_confirmed_result(self):
        failed = self.exhausted()
        jobs.confirm_integration(self.s, "R", "Separate suite passed")
        with self.assertRaisesRegex(ValueError, "sudah dikonfirmasi"):
            integration.allow(self.s, "R", failed["id"])
        self.assertTrue(integration.confirmed(self.s, "R"))

    def test_claudia_extends_only_latest_failure_once_with_diagnosis(self):
        from unittest.mock import patch

        from ork import hc, mcp

        failed = self.exhausted()
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            sid = hc.start(self.s, self.s.home, "test")["id"]
        action = "allow_integration_repair"
        actions = mcp.tools(self.s, sid)
        self.assertIn(action, actions)
        worker = self.s.task(failed["tasks"][0]["task_id"])["attempt_id"]
        self.assertNotIn(action, mcp.tools(self.s, worker))
        grant = actions[action][1]
        diagnosis = "Filter perlu klik Cari sebelum memeriksa judul"
        with self.assertRaises(ValueError):
            grant("R", failed["id"], "")
        with self.assertRaises(ValueError):
            grant("R", failed["parent"], diagnosis)
        before = self.s.revision()
        result = grant("R", failed["id"], diagnosis)
        self.assertEqual(result["repair_granted_by"], sid)
        self.assertEqual(result["repair_diagnosis"], diagnosis)
        self.assertEqual(result["repairs_left"], 1)
        self.assertEqual(grant("R", failed["id"], diagnosis), result)
        self.assertEqual(self.s.revision(), before + 1)
        self.assertFalse(self.s.rows("SELECT * FROM deliveries WHERE event_id>?", before))
        self.assertEqual(actions["run_integration"][1]("R"), result)
        task = self.s.create("R", "api", "last", "fix", "write", paths=["final"])
        self.report(task, name="final")
        last = integration.advance(self.s, "R", background=False)
        self.assertEqual((last["state"], last["repairs_left"]), ("PASS", 0))
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_diagnostic_revision_closes_follow_up_without_inbox_or_extra_paths(self):
        from unittest.mock import patch

        failed = self.exhausted()
        actions, events = self.review_investigation()
        (event,) = events
        diagnosis = "Log sesi dan menu belum dapat dibedakan, pertahankan semua asersi"
        target = failed["tasks"][0]
        actions["allow_integration_repair"]("R", failed["id"], diagnosis)
        with patch("ork.scheduler.drain"):
            repair = actions["heal_workflow"](
                request_id="R", run_id=failed["id"], stage=target["stage"], diagnosis=diagnosis
            )
        actions["ack_event"](event["id"], follow_up_id=repair["task_id"])
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))
        self.assertEqual(
            self.s.one("SELECT paths FROM grants WHERE task_id=?", repair["task_id"]),
            self.s.one("SELECT paths FROM grants WHERE task_id=?", target["task_id"]),
        )
        self.assertFalse(integration.confirmed(self.s, "R"))

    def delegated_run(self, *, same=True):
        from unittest.mock import patch

        from ork import hc, integration_review, mcp

        self.pair(same=same)
        self.approve_combined("api", "print('ok')")
        if not same:
            self.approve_combined("ui", "print('ui')")
        run = integration.advance(self.s, "R", background=False)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            sid = hc.start(self.s, self.s.home, "test")["id"]
        self.s.sql("UPDATE sessions SET registered=1,terminal='t1' WHERE id=?", (sid,))
        self.assertFalse(list(integration.pending(self.s)))
        self.assertFalse(integration_review.policy(self.s, "api")["enabled"])
        with self.assertRaisesRegex(ValueError, "tool_ref"):
            integration_review.policy(self.s, "api", enable="api:combined@2")
        integration_review.policy(self.s, "api", enable="api:combined@1")
        if not same:
            self.assertFalse(list(integration.pending(self.s)))
            integration_review.policy(self.s, "ui", enable="ui:combined@1")
        self.assertEqual(list(integration.pending(self.s)), ["R"])
        actions = mcp.tools(self.s, sid)
        with (
            patch("ork.mcp.authorize"),
            patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a) as launch,
        ):
            mcp.resume_queue(self.s, sid)
            mcp.resume_queue(self.s, sid)
            reviewed = actions["run_integration"][1]("R")
            self.assertEqual(launch.call_count, len(run["automatic"]))
        self.assertEqual(reviewed["id"], run["id"])
        self.assertFalse(list(integration.pending(self.s)))
        self.assertFalse(integration.confirmed(self.s, "R"))
        return reviewed, actions["accept_reviewed_integration"][1]

    def reviewer_report(self, run, alias="api", *, gaps=None, result="PASS"):
        from ork import mcp

        tid = run["reviewers"][alias]
        task = self.s.task(tid)
        sid = task["attempt_id"]
        self.assertNotIn("accept_reviewed_integration", mcp.tools(self.s, sid))
        agent = jobs.Agent(self.s, sid)
        data = agent.assignment()
        self.assertEqual((data["mode"], data["job"], data["paths"]), ("read", "REVIEW", []))
        proof = data["integration_review"]
        self.assertEqual(proof["run_id"], run["id"])
        self.assertEqual(proof["expected"], "Combined checks pass")
        self.assertEqual({t["project"] for t in proof["tasks"]}, {alias})
        self.assertEqual(proof["check"]["project"], alias)
        agent.ack(data["revision"])
        rid = "review-" + alias
        agent.submit_report(
            rid,
            "PASS",
            "hasil cocok",
            data["base_sha"],
            [],
            [{"name": "log", "result": "PASS"}, {"name": "tes", "result": result}],
            gaps or [],
            [],
        )
        return rid

    def test_delegated_pass_requires_each_review_and_claudia_once(self):
        from ork import dashboard

        run, accept = self.delegated_run(same=False)
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "REVIEWING")
        ids = [self.reviewer_report(run, alias) for alias in ("api", "ui")]
        args = ("R", run["id"], ids, "Dua laporan cocok dengan hasil gabungan")
        for alias, rid in zip(("api", "ui"), ids):
            with self.assertRaisesRegex(ValueError, "independen"):
                accept(*args)
            jobs.review(self.s, run["reviewers"][alias], rid, "Lulus")
        with self.assertRaisesRegex(ValueError, "ID laporan"):
            accept("R", run["id"], ids[:1], args[-1])
        with self.assertRaisesRegex(ValueError, "Sesi Claudia"):
            jobs.confirm_integration(
                self.s,
                "R",
                None,
                run_id=run["id"],
                coordinator="old",
                report_ids=ids,
                verdict=args[-1],
            )
        self.assertFalse(integration.confirmed(self.s, "R"))
        self.assertEqual(accept(*args), accept(*args))
        status = integration.status(self.s, "R")
        self.assertTrue(status["confirmed"])
        latest = status["runs"][-1]
        self.assertEqual(latest["confirmed_by"], self.s.lead()["id"])
        self.assertEqual(latest["review_reports"], dict(zip(("api", "ui"), ids)))
        self.assertEqual(len(self.s.rows("SELECT * FROM events WHERE kind='integration'")), 1)
        for t in run["tasks"]:
            self.assertEqual(self.s.task(t["task_id"])["state"], "review")
            jobs.review(self.s, t["task_id"], t["report_id"], "Uji dan review lulus")
        self.assertEqual((Path(self.s.project("api")["root"]) / "states").read_text(), "awal")

    def test_delegation_stops_on_reviewer_gaps_or_skips(self):
        from ork import dashboard

        run, accept = self.delegated_run(same=False)
        ids = [
            self.reviewer_report(run, gaps=["Cakupan masih kurang"]),
            self.reviewer_report(run, "ui", result="SKIP"),
        ]
        for alias, rid in zip(("api", "ui"), ids):
            jobs.review(self.s, run["reviewers"][alias], rid, "Temuan dicatat")
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "REVIEW_BLOCKED")
        self.assertTrue(all(not t["passed"] for t in integration.status(self.s, "R")["reviewers"]))
        with self.assertRaisesRegex(ValueError, "independen"):
            accept("R", run["id"], ids, "Ada catatan tersisa")
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_delegation_checks_revocation_evidence_and_catalog_again(self):
        from ork import integration_review

        run, accept = self.delegated_run()
        rid = self.reviewer_report(run)
        jobs.review(self.s, run["reviewers"]["api"], rid, "Lulus")
        args = ("R", run["id"], [rid], "Bukti telah cocok")
        integration_review.policy(self.s, "api", disable=True)
        with self.assertRaisesRegex(ValueError, "Aktifkan reviewer"):
            accept(*args)
        integration_review.policy(self.s, "api", enable="api:combined@1")
        writer = next(t["task_id"] for t in run["tasks"] if "states" in t["files"])
        path = (
            Path(self.s.one("SELECT checkout FROM grants WHERE task_id=?", writer)["checkout"])
            / "states"
        )
        path.write_text("drift")
        with self.assertRaises(ValueError):
            accept(*args)
        path.write_text("baru")
        self.approve_combined("api", "pass", revision=1)
        self.assertFalse(integration_review.policy(self.s, "api")["enabled"])
        self.assertFalse(integration.status(self.s, "R")["delegated"])
        with self.assertRaisesRegex(ValueError, "Izin tes"):
            accept(*args)
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_delegation_cannot_accept_manual_or_superseded_run(self):
        run, accept = self.delegated_run()
        rid = self.reviewer_report(run)
        jobs.review(self.s, run["reviewers"]["api"], rid, "Lulus")
        manual = integration.run(self.s, "R", {"api": [sys.executable, "-c", "pass"]})
        for result in (run, manual):
            with self.assertRaises(ValueError):
                accept("R", result["id"], [rid], "Hasil tes lulus")
        self.assertFalse(integration.confirmed(self.s, "R"))
        self.assertFalse(list(integration.pending(self.s)))

    def test_delegated_review_rejects_incomplete_run_and_changed_revision(self):
        import json

        run, accept = self.delegated_run()
        rid = self.reviewer_report(run)
        jobs.review(self.s, run["reviewers"]["api"], rid, "Lulus")
        args = ("R", run["id"], [rid], "Bukti telah cocok")
        self.s.sql("UPDATE integration_runs SET body=?", (json.dumps({**run, "checks": []}),))
        with self.assertRaisesRegex(ValueError, "tidak lengkap"):
            accept(*args)
        self.s.sql("UPDATE integration_runs SET body=?", (json.dumps(run),))
        self.s.sql("UPDATE tasks SET revision=revision+1 WHERE mode='write'")
        with self.assertRaisesRegex(ValueError, "revisi tugas"):
            accept(*args)
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_review_policy_does_not_grant_confirmation_of_failed_test(self):
        from ork import integration_review

        self.pair(same=True)
        self.approve_combined("api", "raise SystemExit(1)")
        integration_review.policy(self.s, "api", enable="api:combined@1")
        run = integration.advance(self.s, "R", background=False)
        self.assertEqual(run["state"], "FAIL")
        self.assertFalse(list(integration.pending(self.s)))
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_delegation_cli_pins_project_tool_and_can_be_disabled(self):
        import json
        import subprocess

        self.approve_combined("api", "pass")
        cmd = [
            sys.executable,
            "-B",
            str(Path(__file__).parents[1] / "bin/ork.py"),
            "--home",
            str(self.s.home),
            "integration",
            "reviewer",
            "api",
        ]

        def policy(*args):
            return json.loads(subprocess.check_output([*cmd, *args]))

        before = policy()
        self.assertEqual(before, {"project": "api", "enabled": False, "tool_ref": "api:combined@1"})
        self.assertTrue(policy("--enable", before["tool_ref"])["enabled"])
        self.assertTrue(policy()["enabled"])
        self.assertEqual(policy("--disable"), before)
        self.assertEqual(policy(), before)

    def test_delegation_status_can_read_while_another_writer_is_active(self):
        from contextlib import closing

        from ork import integration_review

        self.approve_combined("api", "pass")
        with closing(Store(self.s.home)) as reader, self.s.tx():
            reader.sql("PRAGMA busy_timeout=100")
            self.assertFalse(integration_review.policy(reader, "api")["enabled"])

    def execute_runner(self, queued):
        from ork import mcp

        self.assertEqual(queued["state"], "QUEUED")
        tid = queued["task_id"]
        task = self.s.task(tid)
        self.assertEqual(task["job"], "INTEGRATION")
        sid = task["attempt_id"]
        tools = mcp.tools(self.s, sid)
        for action in (
            "run_integration",
            "allow_integration_repair",
            "accept_reviewed_integration",
        ):
            self.assertNotIn(action, tools)
        schema, execute = tools["execute_integration"]
        self.assertEqual(schema["inputSchema"]["properties"], {})
        with self.assertRaises(ValueError):
            execute()
        agent = jobs.Agent(self.s, sid)
        data = agent.assignment()
        self.assertEqual((data["mode"], data["paths"]), ("read", []))
        self.assertEqual(data["integration_runner"]["refs"], queued["refs"])
        agent.ack(data["revision"])
        with self.assertRaisesRegex(ValueError, "dicatat otomatis"):
            agent.submit_report(
                "fake",
                "PASS",
                "ok",
                data["base_sha"],
                [],
                [{"name": "ok", "result": "PASS"}],
                [],
                [],
            )
        result = execute()
        self.assertEqual(result["runner_task_id"], tid)
        self.assertEqual(result["runner_attempt_id"], sid)
        self.assertEqual(execute()["id"], result["id"])
        return result

    def runner_lead(self):
        from unittest.mock import patch

        from ork import hc, mcp

        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            sid = hc.start(self.s, self.s.home, "test")["id"]
        self.s.sql("UPDATE sessions SET registered=1,terminal='t1' WHERE id=?", (sid,))
        self.enterContext(patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a))
        self.enterContext(patch("ork.mcp.authorize"))
        return sid, {name: tool[1] for name, tool in mcp.tools(self.s, sid).items()}

    def wait_for_runner(self):
        import time

        end = time.monotonic() + 10
        while time.monotonic() < end:
            run = integration.latest(self.s, "R")
            if run["state"] != "RUNNING":
                return run
            time.sleep(0.02)
        self.fail("Agen tidak menyelesaikan tes gabungan")

    def test_runner_pass_goes_to_independent_review_before_lead_decision(self):
        from ork import dashboard, integration_review, limits, mcp

        limits.configure(self.s, {"max_workers": 5})
        self.pair()
        for alias in ("api", "ui"):
            self.approve_combined(alias, "assert Path('../ui/states').read_text()=='baru'")
            integration_review.policy(self.s, alias, enable=f"{alias}:combined@1")
        sid, lead = self.runner_lead()
        before = self.s.revision()
        queued = lead["run_integration"]("R")
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "RUNNER")
        self.assertEqual(lead["run_integration"]("R"), queued)
        self.execute_runner(queued)
        passed = self.wait_for_runner()
        self.assertEqual([c["project"] for c in passed["checks"]], ["api", "ui"])
        self.assertEqual(passed["state"], "PASS")
        self.assertEqual(self.s.task(queued["task_id"])["state"], "done")
        mcp.resume_queue(self.s, sid)
        run = integration.latest(self.s, "R")
        self.assertEqual(set(run["reviewers"]), {"api", "ui"})
        self.assertNotIn(queued["task_id"], run["reviewers"].values())
        self.assertFalse(
            self.s.rows("SELECT * FROM deliveries WHERE target=? AND event_id>?", sid, before)
        )
        reports = []
        for alias, tid in run["reviewers"].items():
            report = self.reviewer_report(run, alias)
            reports.append(report)
            jobs.review(self.s, tid, report, "Bukti sesuai")
        self.assertFalse(integration.confirmed(self.s, "R"))
        lead["accept_reviewed_integration"]("R", run["id"], reports, "Bukti dua proyek sesuai")
        self.assertTrue(integration.confirmed(self.s, "R"))

    def test_runner_failure_alerts_lead_then_retests_with_one_new_agent(self):
        from ork import limits, workflow

        limits.configure(self.s, {"max_workers": 6})
        self.pair(same=True)
        self.approve_combined("api", "assert Path('final').is_file()")
        sid, lead = self.runner_lead()
        queued = lead["run_integration"]("R")
        self.execute_runner(queued)
        failed = self.wait_for_runner()
        self.assertEqual(failed["state"], "FAIL")
        self.assertEqual(
            len(
                self.s.rows(
                    """SELECT d.* FROM deliveries d JOIN events e ON e.id=d.event_id
               WHERE d.target=? AND e.kind='integration_result'""",
                    sid,
                )
            ),
            1,
        )
        self.assertEqual(lead["run_integration"]("R"), failed)
        with self.s.tx():
            flow = workflow.from_tasks(self.s, "R")
        self.assertNotIn(queued["task_id"], flow["tasks"].values())
        extra = self.s.create("R", "api", "last", "fix", "write", paths=["final"])
        self.report(extra, name="final")
        retry = lead["retest_integration"](request_id="R", run_id=failed["id"])
        self.assertNotEqual(retry["task_id"], queued["task_id"])
        self.assertEqual(retry, lead["run_integration"]("R"))
        self.execute_runner(retry)
        run = self.wait_for_runner()
        self.assertEqual(
            (run["parent"], run["state"], run["repairs_left"]), (failed["id"], "PASS", 1)
        )
        self.assertEqual(run["automatic"], failed["automatic"])

    def test_runner_refuses_swapped_catalog_and_unbound_worker(self):
        from ork import dashboard, mcp

        self.pair(same=True)
        self.approve_combined("api", "pass")
        fake = self.s.create("R", "api", "fake", "Test", job="INTEGRATION")
        sid = self.s.reserve(fake["id"], 1)["id"]
        self.assertNotIn("execute_integration", mcp.tools(self.s, sid))
        lead_id, lead = self.runner_lead()
        queued = lead["run_integration"]("R")
        attempt = self.s.task(queued["task_id"])["attempt_id"]
        jobs.Agent(self.s, attempt).ack(1)
        self.approve_combined("api", "print('changed')", revision=1)
        with self.assertRaisesRegex(ValueError, "Izin katalog"):
            mcp.tools(self.s, attempt)["execute_integration"][1]()
        self.assertIsNone(integration.latest(self.s, "R"))
        self.assertEqual(dashboard.panel(self.s)["integrations"]["R"]["state"], "RUNNER_BLOCKED")
        self.assertTrue(
            self.s.one(
                """SELECT e.id FROM events e JOIN deliveries d ON d.event_id=e.id
               WHERE e.kind='blocked' AND d.target=? AND e.task_id=?""",
                lead_id,
                queued["task_id"],
            )
        )

    def test_runner_waits_for_capacity_without_using_lead_or_duplicate(self):
        from ork import limits, mcp

        self.pair(same=True)
        self.approve_combined("api", "pass")
        limits.configure(self.s, {"max_workers": 2})
        sid, lead = self.runner_lead()
        queued = lead["run_integration"]("R")
        self.assertEqual(queued["task_state"], "queued")
        mcp.resume_queue(self.s, sid)
        self.assertEqual(lead["run_integration"]("R"), queued)
        self.assertIsNone(integration.latest(self.s, "R"))
        self.assertEqual(len(self.s.rows("SELECT id FROM tasks WHERE job='INTEGRATION'")), 1)
        self.assertIsNone(self.s.task(queued["task_id"])["attempt_id"])
