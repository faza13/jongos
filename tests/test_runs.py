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

    def repair(self, failed, background=False):
        from unittest.mock import patch

        with patch(
            "ork.scheduler.hc.launch_worker", side_effect=lambda s, attempt: attempt
        ) as launch:
            args = ("R", failed["id"], "api", "Nilai harus tetap konsisten")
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
        self.assertEqual(assignment["paths"], ["states"])
        session = self.s.binding(task["attempt_id"])
        (Path(session["root"]) / "states").write_text("fixed")
        agent.submit_report(
            task["id"],
            "PASS",
            "ok",
            session["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            ["states"],
        )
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
