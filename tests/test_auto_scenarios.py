"""Differential tests from ordinary source and unittest examples, with no adapter."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork import auto_scenarios, catalog, integration, integration_review, jobs, timeline
from ork.operations import request_metrics
from tests import test_runs

ARGV = [sys.executable, "-B", "-m", "unittest", "discover"]
TEST = """import unittest
from {fn} import {fn}

class Price(unittest.TestCase):
    def test_low(self):
        self.assertEqual({fn}(1, True), 1)
    def test_high(self):
        self.assertEqual({fn}(100, False), 100)
"""
CODE = """def {fn}(minutes, night):
    return minutes + ({fee} if night and minutes > 42 else 0)
"""


class Generated(unittest.TestCase):
    setUp = test_runs.Runs.setUp
    report = test_runs.Runs.report

    def setup_pair(self, *, same=False, wrong=True, argv=ARGV, second_test=TEST, second_code=CODE):
        targets = [("api", "price"), ("api" if same else "ui", "estimate")]
        for (alias, fn), test in zip(targets, [TEST, second_test], strict=True):
            root = Path(self.s.project(alias)["root"])
            (root / ("test_" + fn + ".py")).write_text(test.format(fn=fn))
        for alias in sorted({p for p, _ in targets}):
            tool = {
                "id": "local",
                "argv": argv,
                "required": True,
                "integration": True,
                "expected": "Suite passes",
            }
            catalog.approve(self.s, alias, {"project": alias, "revision": 0, "tools": [tool]})
        for i, (alias, fn) in enumerate(targets):
            name = fn + ".py"
            task = self.s.create("R", alias, fn, "edit", "write", paths=[name])
            self.report(
                task,
                (second_code if i else CODE).format(fn=fn, fee=7 if i and wrong else 6),
                name=name,
            )

    def run_checks(self):
        return integration.advance(self.s, "R", background=False)

    def test_hidden_boundary_then_scoped_repair_keeps_generated_inputs(self):
        self.setup_pair()
        failed = self.run_checks()
        self.assertEqual(failed["state"], "FAIL", failed)
        self.assertTrue(
            all(c["state"] == "PASS" and c["suite_size"] == 3 for c in failed["checks"])
        )
        self.assertTrue(
            all("behavior" not in r and r["argv"] == ARGV for r in failed["automatic"].values())
        )
        (observed,) = failed["generated_scenarios"]
        self.assertGreater(observed["mismatches"], 0)
        self.assertEqual(observed["seeds"], 2)
        for n in [41, 42, 43]:
            self.assertIn([n, True], observed["inputs"])
        self.assertEqual(
            observed["functions"], {"api/price.py": "price", "ui/estimate.py": "estimate"}
        )
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R", None, run_id=failed["id"])
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            fix = integration.heal(
                self.s, "R", failed["id"], observed["targets"]["ui/estimate.py"], "Match night fee"
            )
        t = self.s.task(fix["task_id"])
        agent = jobs.Agent(self.s, t["attempt_id"])
        agent.ack(1)
        src = Path(self.s.binding(agent.sid)["root"]) / "estimate.py"
        src.write_text(
            "def estimate(minutes, night):\n    return minutes + (6 if night and minutes >= 43 else 0)\n"
        )
        agent.submit_report(
            "corrected",
            "PASS",
            "suite",
            agent.assignment()["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            ["estimate.py"],
        )
        passed = self.run_checks()
        self.assertTrue(integration_review.full_pass(passed), passed)
        (new,) = passed["generated_scenarios"]
        self.assertEqual(new["inputs"], observed["inputs"])
        self.assertEqual(new["targets"]["ui/estimate.py"], fix["task_id"])
        self.assertNotEqual(observed["files_sha256"], new["files_sha256"])
        self.assertEqual(new["mismatches"], 0)
        stats = request_metrics(self.s, "R")["coordination"]
        self.assertEqual((stats["generated_checks"], stats["behavior_conflicts"]), (2, 1))
        self.assertEqual(
            [
                e["detail"]["state"]
                for e in timeline.read(self.s, "R")
                if e["kind"] == "behavior_check"
            ],
            ["FAIL", "PASS"],
        )
        self.assertFalse(list(self.s.home.parent.rglob("test_ork_*.py")))
        new.pop("outputs_sha256")
        self.assertFalse(integration_review.full_pass(passed))

    def test_same_alias_two_distinct_writers(self):
        self.setup_pair(same=True, wrong=False)
        result = self.run_checks()
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["generated_scenarios"][0]["state"], "PASS")
        self.assertEqual(result["checks"][0]["suite_size"], 5)

    def test_no_cross_check_for_unrelated_examples(self):
        self.setup_pair(
            second_test=TEST.replace(", 100)", ", 101)"),
            second_code=CODE.replace("return minutes", "return minutes + (minutes == 100)"),
        )
        run = self.run_checks()
        self.assertTrue(integration_review.full_pass(run))
        self.assertNotIn("generated_scenarios", run)

    def test_manual_and_explicit_patterns_not_broadened(self):
        self.setup_pair(argv=ARGV + ["-p", "test_*.py"])
        self.assertNotIn("generated_scenarios", self.run_checks())
        self.assertFalse(auto_scenarios._discovery(["python3", "-c", "pass"]))
        self.assertFalse(auto_scenarios._discovery(["python3", "-m", "unittest", "test_price"]))
        self.assertFalse(auto_scenarios._discovery(["sh", "-m", "unittest", "discover"]))

    def test_side_effecting_function_excluded(self):
        self.setup_pair(
            second_code="items = []\n"
            + CODE.replace("    return", "    items.append(minutes)\n    return")
        )
        run = self.run_checks()
        self.assertNotIn("generated_scenarios", run)
        self.assertEqual(run["state"], "PASS")

    def test_missing_evidence_cannot_clear_comparison(self):
        self.setup_pair()
        with patch("ork.auto_scenarios.collect", side_effect=ValueError("missing evidence")):
            run = self.run_checks()
        self.assertEqual(run["state"], "ERROR")
        self.assertFalse(integration_review.full_pass(run))
        self.assertFalse(integration.confirmed(self.s, "R"))
        with self.assertRaises(ValueError):
            auto_scenarios.pin([], run)

    def test_generation_bounded_and_deterministic(self):
        params = ("units", "days", "tier", "eligible")
        seeds = [[1, 0, "a", False], [500, 20, "b", True]]
        edges = {(p, k) for p in params[:2] for k in range(30)}
        cases = auto_scenarios._inputs(params, seeds, edges)
        self.assertEqual(cases, auto_scenarios._inputs(params, seeds, edges))
        self.assertEqual(len(cases), 128)
        self.assertEqual(len({tuple(row) for row in cases}), 128)
        self.assertTrue(
            all(1 <= u <= 500 and 0 <= d <= 20 and t in ("a", "b") for u, d, t, _ in cases)
        )

    def test_manual_plan_does_not_create_tests(self):
        self.setup_pair()
        run = integration.run(self.s, "R", {"api": ARGV, "ui": ARGV})
        self.assertNotIn("generated_scenarios", run)
        self.assertTrue(integration_review.full_pass(run))
        self.assertEqual([c["suite_size"] for c in run["checks"]], [2, 2])

    def test_constant_threshold_and_module_level_data(self):
        (Path(self.s.project("ui")["root"]) / "rates.py").write_text("FACTOR = 1\n")
        other = "LIMIT = 57\nimport rates\n" + CODE.replace(
            "minutes > 42", "minutes > LIMIT"
        ).replace(" + (", " + rates.FACTOR * (")
        self.setup_pair(second_code=other)
        root = self.s.home.parent
        # Inspect a disposable assembly without executing the fixture.
        with tempfile.TemporaryDirectory(dir=root) as directory:
            base = Path(directory)
            tasks = integration._assemble(self.s, self.s.rows("SELECT * FROM tasks"), base)
            commands = integration.approved(self.s, tasks)
            (plan,) = auto_scenarios.discover(base, tasks, commands)
            self.assertIn([58, True], plan["inputs"])
            commands["ui"]["behavior"] = {"targets": []}
            self.assertEqual(auto_scenarios.discover(base, tasks, commands), [])
            commands["ui"].pop("behavior")
            next(t for t in tasks if t["project"] == "api")["files"].append("test_price.py")
            self.assertEqual(auto_scenarios.discover(base, tasks, commands), [])

    def test_generated_script_integrity_and_output_controls(self):
        plan = {"functions": {"api/price.py": "price"}, "inputs": [[1, False]]}
        prepared = auto_scenarios.prepare(self.s.home.parent, "api", [plan])
        path = prepared[0]
        output = path.with_suffix(".json")
        for raw in ("{}", '{"0:api/price.py":[3],"0:api/price.py":[4]}', "x" * 65537):
            output.write_text(raw)
            with self.assertRaises(ValueError):
                auto_scenarios.collect(prepared)
        output.write_text('{"0:api/price.py":[3]}')
        self.assertEqual(auto_scenarios.collect(prepared), {"0:api/price.py": [3]})
        path.write_text("pass")
        with self.assertRaises(ValueError):
            auto_scenarios.collect(prepared)
