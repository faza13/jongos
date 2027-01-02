"""Integration of worker evidence, request-level comparison and independent review."""

from pathlib import Path
from unittest.mock import patch

from ork import dashboard, evidence, hc, jobs, mcp, reviews, timeline
from ork.operations import request_metrics
from tests.test_store import Base


class ReportContracts(Base):
    def setUp(self):
        super().setUp()
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            self.lead = hc.start(self.s, self.home, "")["id"]
        self.tools = {k: t[1] for k, t in mcp.tools(self.s, self.lead).items()}
        self.launch = self.enterContext(patch("ork.hc.launch_worker", side_effect=lambda s, a: a))

    def create(self, project, **kw):
        args = {
            "project": project,
            "slice_id": project,
            "request_id": "R1",
            "brief": "Status",
            "mode": "write",
            "paths": ["states.json"],
            "code_review": False,
            "contract_keys": ["field"],
            "required_checks": ["suite"],
        }
        return self.tools["create_task"](**(args | kw))

    def start(self, task):
        attempt = self.s.reserve(task["id"], task["revision"])
        agent = jobs.Agent(self.s, attempt["id"])
        agent.ack(1)
        return agent

    def submit(self, agent, rid, value, **kw):
        a = agent.assignment()
        args = {
            "report_id": rid,
            "outcome": "PASS",
            "summary": "Status",
            "base_sha": a["base_sha"],
            "evidence": [],
            "checks": [{"name": "suite", "result": "PASS"}],
            "gaps": [],
            "changed_files": ["states.json"] if a["mode"] == "write" else [],
            "contracts": [{"key": "field", "value": value}] if value else [],
        }
        return agent.submit_report(**(args | kw))

    def test_partial_cannot_activate_consumers_or_reviewer(self):
        task = self.create("api", code_review=True)
        writer = self.start(task)
        tid = task["id"]
        self.assertEqual(writer.assignment()["required_checks"], ["suite"])
        self.assertEqual(writer.assignment()["contract_keys"], ["field"])
        Path(task["checkout"], "states.json").write_text("[]")
        smoke = [{"name": "smoke", "result": "PASS"}]
        for args in (
            {"gaps": []},
            {"checks": []},
            {"checks": [{"name": "smoke", "result": "SKIP"}]},
        ):
            with self.assertRaises(ValueError):
                self.submit(
                    writer,
                    "part",
                    None,
                    **({"outcome": "PARTIAL", "checks": smoke, "gaps": ["suite"]} | args),
                )
        for _ in range(2):
            result = self.submit(
                writer, "part", None, outcome="PARTIAL", checks=smoke, gaps=["suite"]
            )
            self.assertTrue(result["continue_work"])
        self.assertEqual(self.s.task(tid)["state"], "running")
        self.assertEqual(request_metrics(self.s, "R1")["coordination"]["partial_reports"], 1)
        with self.assertRaises(ValueError):
            self.tools["report"](tid)
        self.assertEqual(self.tools["report"](tid, "part")["outcome"], "PARTIAL")
        with self.assertRaises(ValueError):
            self.tools["report"]("other", "part")
        with self.assertRaises(ValueError):
            jobs.review_dependency(self.s, tid, "part", "too early")
        with self.assertRaises(ValueError):
            jobs.review(self.s, tid, "part", "too early")
        with self.assertRaisesRegex(ValueError, "wajib"):
            self.submit(writer, "final", "status", checks=smoke)
        for facts in ([], [{"key": "unknown", "value": "x"}], [{"key": "field", "value": "x"}] * 2):
            with self.assertRaises(ValueError):
                self.submit(writer, "final", None, contracts=facts)
        with self.assertRaisesRegex(ValueError, "gaps"):
            self.submit(writer, "final", "status", gaps=["Belum memeriksa format"])
        self.launch.assert_not_called()
        self.submit(writer, "final", "status")
        self.launch.assert_called_once()
        self.assertEqual(self.tools["report"](tid)["report_id"], "final")

    def test_two_verified_writers_reconcile_and_recheck(self):
        api = self.create("api")
        ui = self.create("ui", code_review=True)
        first = self.start(api)
        second = self.start(ui)
        for task in (api, ui):
            Path(task["checkout"], "states.json").write_text("[]")
        self.submit(first, "api1", "status")
        with self.assertRaisesRegex(ValueError, "pembanding"):
            jobs.review_dependency(self.s, api["id"], "api1", "early")
        for _ in range(2):
            self.submit(second, "ui1", "state")
        report = self.tools["report"](ui["id"])
        self.assertEqual(report["contracts"][0]["value"], "state")
        events = [e for e in timeline.read(self.s, "R1") if e["kind"] == "contract_conflict"]
        self.assertEqual(len(events), 1)
        item = events[0]["detail"]["conflicts"][0]
        self.assertEqual(
            (item["peer_report_id"], item["value"], item["peer_value"]), ("api1", "state", "status")
        )
        task = next(t for t in dashboard.status(self.s)["tasks"] if t["id"] == ui["id"])
        self.assertEqual(task["contract_conflicts"], [item])
        self.assertFalse(task["integration_group"])
        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (second.sid,))
        self.enterContext(patch("ork.hc.active", return_value={"status": {"state": "idle"}}))
        self.enterContext(patch("ork.hc.deliver"))
        resolve = self.tools["resolve_conflict"]
        args = {
            "task_id": ui["id"],
            "attempt_id": second.sid,
            "report_id": "ui1",
            "peer_task_id": api["id"],
            "peer_report_id": "api1",
            "evidence": "API status",
            "correction": "Baca status",
        }
        with self.assertRaisesRegex(ValueError, "reviewer"):
            resolve(**args)

        def approve(rid):
            agent = jobs.Agent(self.s, self.launch.call_args.args[1]["id"])
            agent.ack(1)
            self.submit(agent, rid, None)

        approve("r1")
        group = evidence.write_group(self.s, "R1")
        with self.assertRaisesRegex(ValueError, "Konflik kontrak"):
            evidence.group_digest(self.s, group)
        self.assertEqual(resolve(**args)["revision"], 2)
        second.ack(2)
        with self.assertRaises(ValueError):
            self.submit(second, "ui2", None)
        with self.assertRaisesRegex(ValueError, "pembanding"):
            evidence._write_result(self.s, self.s.task(api["id"]))
        Path(ui["checkout"], "states.json").write_text('["status"]')
        self.submit(second, "ui2", "status")
        (pair,) = self.tools["semantic_pairs"]("R1")
        with self.assertRaisesRegex(ValueError, "assess_semantics"):
            evidence.group_digest(self.s, evidence.write_group(self.s, "R1"))
        self.tools["assess_semantics"](
            pair_id=pair["pair_id"],
            first_quote="Status",
            second_quote="Status",
            verdict="compatible",
            reason="Keduanya membaca status.",
        )
        with self.assertRaisesRegex(ValueError, "reviewer"):
            evidence.group_digest(self.s, evidence.write_group(self.s, "R1"))
        approve("r2")
        self.assertTrue(evidence.group_digest(self.s, evidence.write_group(self.s, "R1")))
        self.assertEqual(len(reviews.status(self.s, ui["id"])["rounds"]), 2)
        counts = request_metrics(self.s, "R1")["coordination"]
        self.assertEqual((counts["conflict_alerts"], counts["conflict_revisions"]), (1, 1))
        self.assertEqual(request_metrics(self.s, "R2")["coordination"]["conflict_alerts"], 0)

    def test_policy_is_pinned_and_queued_child_can_start(self):
        task = self.create("api")
        self.assertEqual(self.create("api")["id"], task["id"])
        for overrides in (
            {"contract_keys": []},
            {"required_checks": ["other"]},
            {"contract_keys": ["x", "x"]},
        ):
            with self.assertRaises(ValueError):
                self.create("api", **overrides)
        child = self.create("ui", depends_on=[task["id"]])
        writer = self.start(task)
        Path(task["checkout"], "states.json").write_text("[]")
        self.submit(writer, "writer", "status")
        jobs.review_dependency(self.s, task["id"], "writer", "checked")
        consumer = self.start(child)
        self.assertTrue(consumer.assignment())
        Path(child["checkout"], "states.json").write_text('["old"]')
        self.submit(consumer, "dependent", "old")
        # The producer is pinned. Reading its bytes for correction must remain possible.
        self.assertTrue(consumer.assignment()["dependency_results"])
        with self.assertRaisesRegex(ValueError, "Konflik kontrak"):
            evidence.group_digest(self.s, evidence.write_group(self.s, "R1"))

    def test_same_smoke_cannot_be_promoted_without_a_plan(self):
        task = self.create("api", contract_keys=[], required_checks=[])
        agent = self.start(task)
        Path(task["checkout"], "states.json").write_text("[]")
        smoke = [{"name": "smoke", "result": "PASS"}]
        self.submit(agent, "stage", None, outcome="PARTIAL", checks=smoke, gaps=["full suite"])
        with self.assertRaisesRegex(ValueError, "PARTIAL"):
            self.submit(agent, "final", None, checks=smoke)
        self.submit(agent, "final", None)
        jobs.review(self.s, task["id"], "final", "OK")

    def test_queue_counts_latest_schedule_before_start(self):
        task = self.create("api")
        for kind, at in (("scheduled", 1), ("unscheduled", 3), ("scheduled", 6), ("starting", 10)):
            eid = self.s.event(task["id"], kind, kind)
            self.s.sql(
                "UPDATE events SET at=? WHERE id=?", (f"2027-01-02T00:00:{at:02}+00:00", eid)
            )
        stats = request_metrics(self.s, "R1")["coordination"]
        self.assertEqual((stats["scheduled_starts"], stats["queue_seconds"]), (1, 4))
        self.assertEqual(request_metrics(self.s, "R2")["coordination"]["scheduled_starts"], 0)

    def test_read_conflict_blocks_acceptance_but_not_another_request(self):
        left = self.task("observed", contract_keys=["field"])
        right = self.task("consumed", project="ui", contract_keys=["field"])
        other = self.s.create("R2", "api", "independent", "Compare", contract_keys=["field"])
        first, second, independent = map(self.start, (left, right, other))
        with self.assertRaisesRegex(ValueError, "PARTIAL"):
            self.submit(first, "stage", None, outcome="PARTIAL", gaps=["suite"])
        self.submit(first, "a", "Status")
        self.submit(independent, "b", "status")
        jobs.review(self.s, other["id"], "b", "OK")
        self.submit(second, "c", "status")
        for task, report in ((left, "a"), (right, "c")):
            with self.assertRaisesRegex(ValueError, "Konflik kontrak"):
                jobs.review(self.s, task["id"], report, "different case")
        self.assertEqual(request_metrics(self.s, "R2")["coordination"]["conflict_alerts"], 0)
        self.assertEqual(request_metrics(self.s, "R1")["coordination"]["conflict_alerts"], 1)

    def test_older_worker_cannot_omit_the_pinned_contract_at_acceptance(self):
        task = self.create("api")
        writer = self.start(task)
        Path(task["checkout"], "states.json").write_text("[]")
        self.submit(writer, "final", "status")
        self.s.sql("UPDATE reports SET body=json_remove(body,'$.contracts') WHERE id='final'")
        with self.assertRaisesRegex(ValueError, "contract_keys"):
            jobs.review(self.s, task["id"], "final", "unsafe")
        self.assertEqual(self.s.task(task["id"])["state"], "review")
