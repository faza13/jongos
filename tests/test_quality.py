import argparse
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ork import capacity, probes, quality, testplan
from ork.store import Store, encode
from tests.test_store import Base


def policy():
    return [
        {
            "kind": "import",
            "id": "layers",
            "scope": "domain/",
            "forbidden": "infra",
            "required": True,
            "source": "ADR-1",
        },
        {"kind": "lint", "id": "lint", "required": True},
        {"kind": "duplicate", "id": "helpers"},
    ]


class Architecture(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base, self.copy = root / "base", root / "copy"
        for directory in (self.base, self.copy):
            (directory / "domain").mkdir(parents=True)
            (directory / "domain/orders.py").write_text("import infra.db\n")
        self.module = self.copy / "domain/orders.py"

    def test_imports_and_lint_compared_by_occurrence_not_line(self):
        self.module.write_text(
            "\nimport infra.db\nimport infra.db\nfrom infra import users\n"
            'import infrastructure\nx = "# noqa"\nx = 1  # noqa: F841\n'
        )
        result = quality.architecture(self.base, self.copy, policy())
        self.assertEqual(result["status"], "FAIL")
        rows = sorted(result["findings"], key=lambda r: r["line"])
        self.assertEqual(
            [(row["line"], row["severity"]) for row in rows],
            [(2, "info"), (3, "error"), (4, "error"), (7, "error")],
        )
        self.assertEqual(rows[1]["source"], "ADR-1")
        self.assertEqual(rows[2]["subject"], "infra.users")
        self.assertTrue(all(row["advice"] for row in rows))
        self.module.write_text("from . import infra\n")
        selected = [{"kind": "import", "id": "local", "forbidden": "domain.infra"}]
        result = quality.architecture(self.base, self.copy, selected)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["findings"][0]["severity"], "warning")

    def test_duplicate_candidates_only_and_reasoned_exception(self):
        self.module.write_text(
            "import infra.db\nimport infra.auth\n"
            "def left(x):\n    n = x+1\n    return n\n"
            "def right(x):\n    n = x + 1\n    return n\n"
            "def similar(x):\n    n = x+2\n    return n\n"
        )
        before = self.module.read_bytes()
        selected = policy()
        ex = {"path": "domain/orders.py", "subject": "infra.auth", "reason": "Adaptor versi lama"}
        selected[0]["exceptions"] = [ex]
        result = quality.architecture(self.base, self.copy, selected)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(result["findings"]), 3)
        helper = next(f for f in result["findings"] if f["kind"] == "duplicate")
        self.assertEqual(helper["matches"]["subject"], "left")
        self.assertEqual(helper["subject"], "right")
        self.assertEqual(self.module.read_bytes(), before)
        self.assertIn("Adaptor versi lama", encode(result))
        with self.assertRaises(ValueError):
            quality.rules([dict(selected[-1], required=True)])
        ex["reason"] = " "
        with self.assertRaises(ValueError):
            quality.rules(selected)

    def test_incomplete_scan_does_not_pass(self):
        self.module.write_text("def broken(")
        self.assertEqual(quality.architecture(self.base, self.copy, policy())["status"], "ERROR")
        self.module.unlink()
        self.module.symlink_to(self.base / "domain/orders.py")
        self.assertEqual(quality.architecture(self.base, self.copy, policy())["status"], "ERROR")

    def test_approved_rule_executes_in_runner(self):
        store = Store(self.base.parent / "data")
        self.addCleanup(store.close)
        store.register("example", self.base, no_git=True)
        rule = {
            "kind": "architecture",
            "id": "design",
            "expected": "Tanpa temuan baru",
            "required": True,
            "reason": "Perubahan Python",
            "rules": policy(),
        }
        testplan.approve(store, "example", [rule])
        self.module.write_text("import infra.accounts\n")
        task = {"project": "example"}
        result = probes.execute(
            store,
            task,
            self.copy,
            rule,
            {"base_sha": store.project_base("example"), "paths": ["domain/orders.py"]},
        )
        self.assertEqual(result["state"], "FAIL")
        self.assertEqual(result["findings"][0]["rule"], "layers")


class Measurements(Base):
    counter = 0

    def fixture(self, key, day=1):
        task = self.task(key, job="BE")
        tid = task["id"]
        self.s.sql(
            "UPDATE events SET at=? WHERE kind='queued' AND task_id=?",
            (f"2026-12-{day:02d}T00:00:00+00:00", tid),
        )
        self.s.event(tid, "starting", "dequeued")
        self.s.sql(
            "UPDATE events SET at=? WHERE kind='starting' AND task_id=?",
            (f"2026-12-{day:02d}T00:00:02+00:00", tid),
        )
        self.s.sql(
            "INSERT OR REPLACE INTO verification_plans(task_id,body) VALUES(?,?)",
            (
                tid,
                encode(
                    {
                        "hash": "h",
                        "scenarios": [{"id": "sync", "kind": "command", "required": True}],
                    }
                ),
            ),
        )
        return tid

    def run_case(self, tid, state="FAIL", version=1, **options):
        self.counter += 1
        row = {
            "run_id": f"run-{self.counter}",
            "scenario_id": "sync",
            "state": state,
            "task_id": tid,
            "attempt_id": "a1",
            "project": "api",
            "feature": "inbox",
            "kind": "command",
            "mode": "simulation",
            "tool_ref": f"api:sync@{version}",
            "revision": 1,
            "plan_hash": "h",
            "content_hash": "c",
            "started_at": "2026-12-01T01:00:00+00:00",
            "finished_at": "2026-12-01T01:00:01+00:00",
            "duration_ms": 1000,
            "cause": "behavior" if state == "FAIL" else "",
            "actual": "secret=never_print",
            "log": "secret=never_print",
            **options,
        }
        self.s.sql(
            "INSERT INTO verification_runs(id,task_id,scenario,body) VALUES(?,?,?,?)",
            (row["run_id"], tid, row["scenario_id"], encode(row)),
        )

    def test_lead_report_linked_to_budget_no_worker_admin(self):
        from ork import budgets, hc, mcp

        task = self.task()
        session = self.s.reserve(task["id"], 1)
        budgets.set_limit(self.s, "project", "api", 5000)
        budgets.set_limit(self.s, "project", "ui", 5000)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        tools = mcp.tools(self.s, lead["id"])
        report = tools["quality_report"][1](project="api")
        self.assertEqual([r["key"] for r in report["lifetime_budgets"]], ["api"])
        self.assertEqual(report["groups"][0]["requests"], ["R1"])
        self.assertNotIn("quality_report", mcp.tools(self.s, session["id"]))

    def test_retries_not_distinct_tasks_and_proposal_opt_in(self):
        tid = self.fixture("a")
        for _ in range(5):
            self.run_case(tid)
        item = quality.report(self.s)["patterns"][0]
        self.assertEqual((item["tasks"], item["runs"], item["repeat_runs"]), (1, 5, 4))
        self.assertIsNone(item["proposal"])
        self.run_case(self.fixture("b", 2))
        view = quality.report(self.s)
        self.assertNotIn("never_print", encode(view))
        item = view["patterns"][0]
        self.assertEqual(item["duration_ms"]["sum"], 6000)
        self.assertEqual(item["tasks"], 2)
        self.assertTrue(item["proposal"]["reuse"])
        for decision in ("review", "reject"):
            quality.decide(self.s, item["proposal"]["id"], decision)
            self.assertEqual(
                quality.report(self.s)["patterns"][0]["proposal"]["decision"], decision
            )
        self.assertEqual(len(self.s.rows("SELECT * FROM tasks")), 2)
        self.assertFalse(self.s.rows("SELECT * FROM schedules"))
        self.assertEqual(len(self.s.rows("SELECT * FROM verification_runs")), 6)
        self.assertEqual(quality.report(self.s, until="2026-12-02")["patterns"][0]["tasks"], 1)

    def test_worker_change_does_not_duplicate_tasks_or_invent_tokens(self):
        tid = self.fixture("a")
        for sid in ("a1", "a2"):
            self.s.sql(
                "INSERT INTO sessions(id,task_id,root,active) VALUES(?,?,?,0)",
                (sid, tid, str(self.api)),
            )
            self.s.sql("INSERT INTO model_launches VALUES(?,?)", (sid, "requested"))
        self.s.sql("INSERT INTO model_samples VALUES('a1','2026-12-01','observed')")
        self.s.sql("INSERT INTO usage_totals VALUES('thread','a1',120,'{}','2026-12-01')")
        self.run_case(tid)
        self.run_case(tid, "PASS", attempt_id="a2")
        self.s.event(tid, "verification_repair", "retry")
        self.s.event(tid, "code_review_issues", "review")
        self.s.sql(
            "UPDATE events SET at='2026-12-01T02:00:00+00:00' WHERE kind='code_review_issues'"
        )
        first = quality.report(self.s)["groups"][0]
        self.assertEqual(first["tasks"], 1)
        self.assertEqual(first["first_pass"]["rate"], 0)
        self.assertEqual(first["repairs"]["sum"], 2)
        self.assertEqual(first["queue_ms"]["sum"], 2000)
        self.assertEqual(first["verification_ms"]["sum"], 2000)
        self.assertEqual(first["reopened"], [tid])
        self.assertIsNone(first["tokens"]["sum"])
        self.assertEqual(first["recorded_tokens_including_partial"], 120)
        self.assertEqual(first["sessions_without_latest_usage"], 1)
        self.assertEqual({x["actual"] for x in first["models"]}, {None, "observed"})
        self.assertEqual({x["requested"] for x in first["models"]}, {"requested"})
        self.s.sql("INSERT INTO usage_totals VALUES('thread2','a2',0,'{}','2026-12-01')")
        self.assertEqual(quality.report(self.s)["groups"][0]["tokens"]["mean"], 120)

    def test_reopening_must_follow_pass_even_within_one_second(self):
        tid = self.fixture("reopened")
        self.s.event(tid, "code_review_issues", "Periksa lagi")
        event = self.s.event(tid, "verification_result", "PASS")
        self.run_case(tid, "PASS", event_id=event)
        self.assertEqual(quality.report(self.s)["groups"][0]["reopened"], [])
        self.s.event(tid, "workflow_return", "Temuan setelah tes")
        self.assertEqual(quality.report(self.s)["groups"][0]["reopened"], [tid])

    def test_comparison_uses_matching_task_types_and_modes(self):
        self.run_case(self.fixture("before"))
        self.run_case(self.fixture("after", 2), "PASS", version=2)
        self.run_case(self.fixture("other", 3), "PASS", version=2, mode="direct")
        self.fixture("none", 4)
        view = quality.report(self.s, project="api", compare_at="2026-12-02")
        self.assertEqual(len(view["comparisons"]), 1)
        pair = view["comparisons"][0]
        self.assertEqual(pair["before"]["tool_versions"], ["api:sync@1"])
        self.assertEqual(pair["after"]["tool_versions"], ["api:sync@2"])
        self.assertEqual(pair["after"]["first_pass"]["rate"], 1)
        self.assertEqual(pair["after"]["tasks"], 1)
        self.assertIsNone(view["groups"][-1]["first_pass"]["rate"])
        self.assertIsNone(view["groups"][-1]["verification_ms"]["sum"])
        with self.assertRaises(ValueError):
            quality.report(self.s, since="2026-12-10", until="2026-12-02")

    def test_partial_or_manual_checks_not_automatic_first_pass(self):
        tid = self.fixture("one")
        self.run_case(tid, "PASS", mode="manual")
        self.assertIsNone(quality.report(self.s)["groups"][0]["first_pass"]["rate"])
        self.run_case(tid, "RUNNING", duration_ms=None)
        self.assertIsNone(quality.report(self.s)["groups"][0]["first_pass"]["rate"])


class Capacity(unittest.TestCase):
    def test_example_and_limits(self):
        parser = argparse.ArgumentParser()
        quality.add_commands(parser.add_subparsers())
        result = quality.handle(None, parser.parse_args(["quality", "capacity"]))
        self.assertEqual(result["decision"], "keep_local")
        self.assertFalse(result["remote_available"])
        self.assertEqual([r["elapsed_ms"] for r in result["runs"]], [17000, 20000, 17000])
        self.assertEqual(
            result["runs"][0]["wait_ms"],
            {"dependencies": 23000, "reviewer": 7000, "slots": 0, "user": 2000},
        )
        for limits in ([2], [1, 1], [1, 33], [True, 2]):
            with self.assertRaises(ValueError):
                capacity.compare(capacity.EXAMPLE, limits)
        with self.assertRaises(ValueError):
            capacity.compare([{"id": "a", "depends_on": ["a"], "work_ms": 5}], [1, 2])

    def test_slot_limited_suggests_local_trial_only(self):
        rows = [{"id": f"t{i}", "work_ms": 1000} for i in range(6)]
        result = capacity.compare(rows, [1, 2, 3])
        self.assertEqual(result["decision"], "trial_local")
        self.assertEqual([r["elapsed_ms"] for r in result["runs"]], [6000, 3000, 2000])
        self.assertFalse(result["remote_available"])
        self.assertIsNone(result["cost"])


class LocalTrial(Base):
    def test_two_workers_replay_cancel_and_wrong_version(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from threading import Barrier

        from ork import cli, jobs, limits, verify

        limits.configure(self.s, {"max_workers": 2})
        paths = ["domain/orders.py"]
        tasks = {}
        for alias in ("api", "ui"):
            testplan.approve(
                self.s,
                alias,
                [
                    {
                        "id": "design",
                        "expected": "Tidak ada pelanggaran",
                        "reason": "Perubahan Python",
                        "required": True,
                        "kind": "architecture",
                        "rules": policy(),
                    }
                ],
            )
            tasks[alias] = self.task(alias, project=alias, mode="write", paths=paths)

        barrier = Barrier(2, timeout=10)

        def work(alias):
            with closing(Store(self.home)) as store:
                tid = tasks[alias]["id"]
                session = store.reserve(tid, 1)
                jobs.Agent(store, session["id"]).ack(1)
                module = Path(session["root"]) / paths[0]
                module.parent.mkdir()
                module.write_text("import infra.orders\n" if alias == "api" else "import pathlib\n")
                barrier.wait()
                return verify.run(store, tid, "design", sid=session["id"])

        with ThreadPoolExecutor(max_workers=2) as workers:
            api, ui = workers.map(work, ["api", "ui"], timeout=20)
        self.assertEqual((api["state"], ui["state"]), ("FAIL", "PASS"))
        self.assertNotEqual(api["content_hash"], ui["content_hash"])
        self.assertNotEqual(api["report_path"], ui["report_path"])
        self.assertTrue(all(Path(row["report_path"]).exists() for row in [api, ui]))
        with self.assertRaisesRegex(ValueError, "design"):
            verify.require(self.s, self.s.task(api["task_id"]))
        verify.require(self.s, self.s.task(ui["task_id"]))
        self.assertEqual(quality.report(self.s, "api")["groups"][0]["first_pass"]["rate"], 0)
        self.assertEqual(quality.report(self.s, "ui")["groups"][0]["first_pass"]["rate"], 1)
        # The client connection was closed after submission. A repeated request
        # must recover the original ID, never reserve another slot.
        for alias in tasks:
            replay = self.task(alias, project=alias, mode="write", paths=paths)
            self.assertEqual(replay["id"], tasks[alias]["id"])
            with self.assertRaises(ValueError):
                self.s.reserve(replay["id"], 1)
        path = Path(tasks["ui"]["checkout"]) / paths[0]
        path.write_text("import random\n")
        with self.assertRaisesRegex(ValueError, "STALE"):
            verify.require(self.s, self.s.task(ui["task_id"]))
        task = self.s.task(api["task_id"])
        args = argparse.Namespace(cmd="cancel", id=task["id"], revision=task["revision"])
        with patch("ork.hc.call", side_effect=OSError("offline")) as core:
            self.assertTrue(cli.handle(self.s, args)["stop_pending"])
            core.assert_not_called()  # No terminal has been attached yet.
        self.assertEqual(limits.current(self.s)["active_workers"], 2)
        self.assertEqual(self.s.task(task["id"])["state"], "cancelled")
        with self.assertRaises(ValueError):
            cli.handle(self.s, args)
        self.assertEqual(self.s.task(ui["task_id"])["state"], "running")
        self.assertEqual(len(self.s.rows("SELECT * FROM tasks")), 2)
        self.assertEqual(len(self.s.rows("SELECT * FROM sessions")), 2)
        self.assertFalse((self.api / paths[0]).exists())
        self.assertFalse((self.ui / paths[0]).exists())
