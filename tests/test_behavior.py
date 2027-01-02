"""Actual approved commands, with no discrepancy in either worker report."""

import json
import sys
import unittest
from pathlib import Path

from ork import behavior, catalog, integration, integration_review, jobs, timeline
from ork.operations import request_metrics
from tests import test_runs

SPEC = {"targets": ["api/states", "ui/states"], "inputs": [0, 1, 2, 3, 4]}
PROGRAM = """
import os, json
root = Path(os.environ["ORK_INTEGRATION_ROOT"])
cases = json.loads(os.environ["ORK_BEHAVIOR_INPUTS"])
values = {}
for name in json.loads(os.environ["ORK_BEHAVIOR_TARGETS"]):
    offset = int((root / name).read_text() == 'broken')
    values[name] = [i + offset if i else 0 for i in cases]
print("suite OK")
print("ORK_BEHAVIOR " + json.dumps(values))
"""


class Automatic(unittest.TestCase):
    setUp = test_runs.Runs.setUp
    report = test_runs.Runs.report
    pair = test_runs.Runs.pair
    repair = test_runs.Runs.repair
    approve_combined = test_runs.Runs.approve_combined

    def approve(self, spec=SPEC, program=PROGRAM):
        tool = {
            "id": "combined",
            "required": True,
            "integration": True,
            "expected": "same",
            "argv": [sys.executable, "-c", "from pathlib import Path\n" + program],
            "timeout": 10,
            "behavior": spec,
        }
        catalog.approve(self.s, "api", {"project": "api", "revision": 0, "tools": [tool]})

    def test_mismatch_even_on_exit_zero_then_retest_with_identical_inputs(self):
        self.approve()
        self.approve_combined("ui", "pass")
        for i, alias in enumerate(("api", "ui")):
            task = self.s.create("R", alias, "t" + str(i), "edit", "write", paths=["states"])
            self.report(task, content="broken" if i else "baru")
        failed = integration.advance(self.s, "R", background=False)
        self.assertEqual(failed["state"], "FAIL")
        self.assertEqual([c["exit_code"] for c in failed["checks"]], [0, 0])
        self.assertEqual(failed["checks"][0]["output"], "suite OK")
        obs = failed["checks"][0]["behavior"]
        self.assertEqual(obs["cases"], 5)
        self.assertEqual(obs["mismatches"], 4)
        self.assertEqual(len(obs["examples"]), 3)
        self.assertEqual(
            obs["examples"][0],
            {"index": 1, "input": 1, "actual": {"api/states": 1, "ui/states": 2}},
        )
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R", None, run_id=failed["id"])
        passed = self.repair(failed, stage=obs["targets"]["ui/states"], automatic=True)
        self.assertEqual(passed["automatic"], failed["automatic"])
        self.assertTrue(integration_review.full_pass(passed))
        self.assertEqual(passed["checks"][0]["behavior"]["mismatches"], 0)
        events = [e["detail"] for e in timeline.read(self.s, "R") if e["kind"] == "behavior_check"]
        self.assertEqual([e["state"] for e in events], ["FAIL", "PASS"])
        metrics = request_metrics(self.s, "R")["coordination"]
        self.assertEqual((metrics["behavior_checks"], metrics["behavior_conflicts"]), (2, 1))
        passed["checks"][0].pop("behavior")
        self.assertFalse(integration_review.full_pass(passed))

    def test_same_project_and_two_real_writers(self):
        self.pair(same=True)
        self.approve(dict(SPEC, targets=["api/states", "api/other"]))
        run = integration.advance(self.s, "R", background=False)
        self.assertTrue(integration_review.full_pass(run))
        self.assertEqual(run["checks"][0]["behavior"]["cases"], 5)

    def test_irrelevant_targets_are_not_claimed_as_coverage(self):
        self.pair(same=True)
        self.approve(program="import os; assert 'ORK_BEHAVIOR_INPUTS' not in os.environ")
        run = integration.advance(self.s, "R", background=False)
        self.assertTrue(integration_review.full_pass(run))
        self.assertEqual(run["checks"][0]["behavior"]["state"], "INACTIVE")
        self.assertEqual(request_metrics(self.s, "R")["coordination"]["behavior_checks"], 0)

    def test_malformed_evidence_halts_integration(self):
        self.pair(same=True)
        self.approve(dict(SPEC, targets=["api/states", "api/other"]), 'print("ORK_BEHAVIOR {}")')
        run = integration.advance(self.s, "R", background=False)
        self.assertEqual(run["state"], "ERROR")
        self.assertIn("error", run["checks"][0]["behavior"])
        self.assertFalse(integration_review.full_pass(run))
        self.assertFalse(integration.confirmed(self.s, "R"))

    def test_missing_duplicate_truncated_or_sensitive_data_cannot_pass(self):
        active = {"targets": {"a": "t1", "b": "t2"}, "inputs": [42]}
        for output in (
            "",
            'ORK_BEHAVIOR {"a":[0],"b":[0]}\nORK_BEHAVIOR {}',
            'ORK_BEHAVIOR {"a":[0],"a":[0],"b":[0]}',
            'ORK_BEHAVIOR {"a":[1],"b":[1,2]}',
            'ORK_BEHAVIOR {"a":[NaN],"b":[0]}',
            'ORK_BEHAVIOR {"a":[{"secret":"not-shared"}],"b":[0]}',
            'ORK_BEHAVIOR {"a":[0],"b":[0]}' + " " * 65536,
        ):
            with self.subTest(output=output[:48]), self.assertRaises(ValueError):
                behavior.observe(active, output)

    def test_no_coercion_or_object_order_dependency(self):
        active = {"targets": {"a": "t1", "b": "t2"}, "inputs": [42, 43, 44]}
        out = {"a": [False, {"b": 1, "c": 2}, None], "b": [0, {"c": 2, "b": 1}, "null"]}
        result = behavior.observe(active, "ORK_BEHAVIOR " + json.dumps(out))
        self.assertEqual([e["index"] for e in result["examples"]], [0, 2])

    def test_catalog_boundaries(self):
        for spec in (
            None,
            dict(SPEC, inputs=[]),
            dict(SPEC, inputs=[0] * 129),
            dict(SPEC, targets=["api/a"] * 2),
            dict(SPEC, targets=["api/../ui", "ui/a"]),
            dict(SPEC, targets=["api/*", "ui/a"]),
            dict(SPEC, argv=["true"]),
        ):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                self.approve(spec)
        with self.assertRaises(ValueError):
            catalog._validate(
                {
                    "id": "unit",
                    "expected": "same",
                    "argv": ["true"],
                    "required": True,
                    "behavior": SPEC,
                }
            )

    def test_adapter_cannot_change_a_target_in_combined_copy(self):
        self.pair()
        self.approve(program=PROGRAM + "\nPath('states').write_text('unverified')")
        self.approve_combined("ui", "pass")
        run = integration.advance(self.s, "R", background=False)
        self.assertEqual(run["state"], "ERROR")
        self.assertIn("target perilaku berubah", run["error"])
        self.assertFalse(integration.confirmed(self.s, "R"))
        self.assertEqual(request_metrics(self.s, "R")["coordination"]["behavior_checks"], 0)

    def test_failed_command_does_not_claim_passing_behavior(self):
        self.pair()
        self.approve(program=PROGRAM + "\nraise SystemExit(7)")
        self.approve_combined("ui", "pass")
        run = integration.advance(self.s, "R", background=False)
        self.assertEqual(run["state"], "FAIL")
        self.assertEqual(run["checks"][0]["behavior"]["state"], "ERROR")
        self.assertFalse(integration_review.full_pass(run))

    def test_approval_change_invalidates_behavior_evidence(self):
        self.pair()
        self.approve()
        self.approve_combined("ui", "pass")
        run = integration.advance(self.s, "R", background=False)
        self.assertTrue(integration_review.full_pass(run))
        self.assertEqual(set(run["checks"][0]["behavior"]["files_sha256"]), set(SPEC["targets"]))
        catalog.approve(self.s, "api", {"project": "api", "revision": 1, "tools": []})
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R", None, run_id=run["id"])

    def test_ad_hoc_repair_still_requires_new_semantic_assessment(self):
        from unittest.mock import patch

        from ork import hc, mcp

        with patch("ork.hc.launch", side_effect=lambda store, session: session):
            sid = hc.start(self.s, self.s.home, "")["id"]
        tools = {k: v[1] for k, v in mcp.tools(self.s, sid).items()}
        self.approve()
        self.approve_combined("ui", "pass")
        for i, alias in enumerate(("api", "ui")):
            t = self.s.create(
                "R", alias, "t" + str(i), "edit", "write", paths=["states"], planner_id=sid
            )
            self.report(t, content="broken" if i else "baru")

        def compare():
            (pair,) = tools["semantic_pairs"]("R")
            tools["assess_semantics"](
                pair_id=pair["pair_id"],
                first_quote="ok",
                second_quote="ok",
                verdict="compatible",
                reason="Kedua laporan sama. Uji eksekusi terpisah.",
            )
            return pair["pair_id"]

        first = compare()
        failed = integration.advance(self.s, "R", background=False)
        target = failed["checks"][0]["behavior"]["targets"]["ui/states"]
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda store, session: session):
            repair = integration.heal(self.s, "R", failed["id"], target, "Perbaiki satu selisih.")
        task = self.s.task(repair["task_id"])
        agent = jobs.Agent(self.s, task["attempt_id"])
        agent.ack(1)
        assignment = agent.assignment()
        Path(self.s.binding(agent.sid)["root"], "states").write_text("fixed")
        agent.submit_report(
            "fixed",
            "PASS",
            "ok",
            assignment["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            [],
            ["states"],
        )
        with self.assertRaisesRegex(ValueError, "semantic_pairs"):
            integration.advance(self.s, "R", background=False)
        self.assertGreater(compare(), first)
        self.assertEqual(integration.advance(self.s, "R", background=False)["state"], "PASS")
