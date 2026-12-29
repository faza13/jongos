import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ork import catalog, folders, jobs, lab, lab_runtime, testplan, verify
from ork.store import Store, git

POLICY = {
    "metric": "api_latency",
    "unit": "ms",
    "direction": "lower",
    "threshold_pct": 10,
    "max_cv": 0.2,
    "warmup": 1,
    "samples": 3,
}


class Lab(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "sample"
        self.root.mkdir()
        self.home = self.root.parent / "data"
        self.s = Store(self.home)
        self.addCleanup(self.s.close)
        shutil.copy(Path(__file__).with_name("lab_adapter.py"), self.root / "app.py")
        (self.root / "status.txt").write_text("Belum tersimpan")
        feature = {
            "id": "save",
            "goal": "Simpan",
            "role": "operator",
            "data": ["Rani"],
            "prerequisites": ["Login"],
            "steps": ["Buka status"],
            "expected": "Tersimpan",
            "scenarios": ["save.status"],
            "sources": [{"path": "status.txt", "line": 1}],
        }
        (self.root / "ork-features.json").write_text(json.dumps({"features": [feature]}))
        self.plan = {
            "feature_id": "save",
            "scenario_id": "save.regression",
            "report": "BUG-1",
            "steps": [
                {"path": "/login", "post": {"name": "Rani"}, "expect": "Masuk"},
                {"path": "/status", "expect": "Tersimpan"},
            ],
            "observed": "Belum tersimpan",
            **{k: [sys.executable, "-I", "app.py", k] for k in ("migrate", "seed", "start")},
        }
        self.parser = argparse.ArgumentParser()
        lab.add_commands(self.parser.add_subparsers(dest="cmd", required=True))
        self.path = self.root.parent / "plan.json"
        self.path.write_text(json.dumps(self.plan))

    def prepare(self, repo=False):
        if repo:
            git(self.root, "init", "-q")
            git(self.root, "add", ".")
            git(
                self.root,
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "base",
            )
        self.s.register("example", self.root, no_git=not repo)
        task = self.s.create("R", "example", "edit", "Edit", "write", paths=["status.txt"])
        self.checkout = Path(task["checkout"])
        self.tid = task["id"]

    def cli(self, *args):
        return lab.handle(self.s, self.parser.parse_args(["lab", *args]))

    def cleaned(self, result):
        self.assertFalse(list(self.home.glob("lab-work-*")))
        with self.assertRaises(ProcessLookupError):
            os.kill(result["pid"], 0)
        self.assertEqual(Path(result["report_path"]).stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.cli("show", result["run_id"]), result)

    def test_reproduction_and_regression(self):
        self.prepare()
        source = folders.snapshot(self.root)
        preview = self.cli("draft", self.tid, "save", "BUG-1", "--scenario", "save.status")
        self.assertEqual(preview["data"], ["Rani"])
        with self.assertRaises(ValueError):
            self.cli("draft", self.tid, "save", "rm -rf .")
        self.assertEqual(len(self.s.rows("SELECT id FROM tasks")), 1)
        before = self.cli("run", self.tid, str(self.path), "--base")
        self.assertEqual(before["state"], "REPRODUCED", before)
        self.cleaned(before)
        self.assertEqual(self.cli("repeat", before["run_id"])["state"], "REPRODUCED")
        (self.checkout / "status.txt").write_text("Tersimpan")
        fixed = self.cli("run", self.tid, str(self.path))
        self.assertEqual(fixed["state"], "NOT_REPRODUCED", fixed)
        self.cleaned(fixed)
        from ork import verify

        ids = [before["run_id"], fixed["run_id"]]
        compared = verify.status(self.s, self.tid, ids)["comparison"]
        self.assertEqual([r["actual"] for r in compared], ["Belum tersimpan", "Tersimpan"])
        self.assertEqual([r["counts"]["FAIL"] for r in compared], [1, 0])
        review = [
            "review",
            before["run_id"],
            "application",
            "Periksa status",
            "--fixed",
            fixed["run_id"],
        ]
        blocked = self.cli(*review, "--test-path", "tests/new.py")
        self.assertEqual(blocked["proposed_paths"], ["tests/new.py"])
        self.assertFalse(lab.reviewed(self.s, "example"))
        self.cli(*review)
        self.assertIn(
            "save.regression", catalog.mapped(self.s, "example", self.root)[0]["scenarios"]
        )
        selected = testplan.preview(self.s, "example", "DEV", ["status.txt"], ["save.regression"])
        case = selected["scenarios"][0]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "case"
            shutil.copytree(self.checkout, path)
            self.assertEqual(
                lab.verify(self.s, self.tid, case["id"], path, tool_ref=case["tool_ref"])["state"],
                "PASS",
            )
            with self.assertRaises(ValueError):
                lab.verify(self.s, self.tid, case["id"], path, tool_ref="lab.stale")
        self.assertEqual(source, folders.snapshot(self.root))
        (self.checkout / "status.txt").write_text("Lain")
        with self.assertRaises(ValueError):
            self.cli("repeat", fixed["run_id"])
        Path(fixed["report_path"]).write_text("{}")
        with self.assertRaises(ValueError):
            self.cli("show", fixed["run_id"])
        self.assertIn("STALE", [item["state"] for item in lab.history(self.s, self.tid)])

    def test_new_worker_repeats_case_without_overwriting_plan(self):
        self.prepare()
        before = lab.run(self.s, self.tid, self.plan, base_only=True)
        (self.checkout / "status.txt").write_text("Tersimpan")
        after = lab.run(self.s, self.tid, self.plan)
        lab.review(self.s, before["run_id"], "application", "Status", fixed=after["run_id"])
        self.assertFalse(testplan.plan(self.s, self.tid)["scenarios"])
        task = self.s.create("Next", "example", "status", "Periksa", "write", paths=["status.txt"])
        sid = self.s.reserve(task["id"], 1)["id"]
        jobs.Agent(self.s, sid).ack(1)
        case = self.plan["scenario_id"]
        self.assertEqual(verify.run(self.s, task["id"], case, sid=sid)["state"], "FAIL")
        (Path(task["checkout"]) / "status.txt").write_text("Tersimpan")
        result = verify.run(self.s, task["id"], case, sid=sid)
        self.assertEqual(result["state"], "PASS", result)
        self.assertEqual(result["build_id"], result["content_hash"])
        self.assertIn(result["lab_report"], result["artifacts"])
        tools = {}
        lab.add_mcp(self.s, sid, lambda name, desc, fn, *args: tools.update({name: fn}))
        current = tools["lab_history"](task["id"], result["lab_run_id"])
        self.assertEqual(current["state"], "NOT_REPRODUCED")
        with self.assertRaises(ValueError):
            tools["lab_history"](self.tid)

    def test_changed_expectation_and_non_product_failure(self):
        self.prepare()
        failure = lab.run(self.s, self.tid, self.plan, base_only=True)
        (self.checkout / "status.txt").write_text("Lain")
        other = json.loads(json.dumps(self.plan))
        other["steps"][-1]["expect"] = "Lain"
        passed = lab.run(self.s, self.tid, other)
        self.assertEqual(passed["state"], "NOT_REPRODUCED")
        with self.assertRaises(ValueError):
            lab.review(self.s, failure["run_id"], "application", "Simpan", fixed=passed["run_id"])
        lab.review(self.s, failure["run_id"], "check", "Tes terlalu lemah")
        self.assertFalse(lab.regressions(self.s, "example"))

    def test_readonly_data_and_identity_failures_timeout_and_cancel(self):
        self.s.register("example", self.root, no_git=True)
        task = self.s.create("R", "example", "read", "Baca")
        for args, expected in ((["wrong"], "Identitas"), (["hang"], "Waktu habis")):
            result = lab.run(
                self.s, task["id"], dict(self.plan, start=self.plan["start"] + args, timeout=1)
            )
            self.assertEqual(result["state"], "BLOCKED", result)
            self.assertIn(expected, result["reason"])
            self.cleaned(result)
        self.plan.pop("seed")
        result = lab.run(self.s, task["id"], self.plan)
        self.assertIn("403", result["reason"])
        self.cleaned(result)
        with patch("ork.lab_runtime._request", side_effect=KeyboardInterrupt):
            result = lab.run(self.s, task["id"], self.plan)
            self.assertEqual(result["state"], "CANCELLED")
            self.cleaned(result)
        self.assertFalse(self.s.rows("SELECT * FROM grants"))

    def test_cli_cancellation_leaves_evidence_only(self):
        self.prepare()
        self.plan["start"].append("hang")
        self.path.write_text(json.dumps(self.plan))
        command = [
            sys.executable,
            "-I",
            "-B",
            str(Path(__file__).parents[1] / "bin/ork.py"),
            "--home",
            str(self.home),
            "lab",
            "run",
            self.tid,
            str(self.path),
        ]
        with subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        ) as process:
            try:
                deadline = time.monotonic() + 8
                while process.poll() is None and time.monotonic() < deadline:
                    if list(self.home.glob("lab-work-*/profile/started")):
                        break
                    time.sleep(0.05)
                process.terminate()
                out, error = process.communicate(timeout=5)
            finally:
                if process.poll() is None:
                    process.kill()
        self.assertEqual(process.returncode, 2, error)
        result = json.loads(out)
        self.assertEqual(result["state"], "CANCELLED", result)
        self.cleaned(result)

    def test_parallel_and_serial(self):
        self.prepare()

        def worker(single):
            with closing(Store(self.home)) as store:
                return lab.run(
                    store,
                    self.tid,
                    dict(self.plan, single_instance=single, start=self.plan["start"] + ["delay"]),
                )

        with ThreadPoolExecutor(2) as pool:
            for single in (False, True):
                a, b = pool.map(worker, [single] * 2)
                self.assertEqual(a["state"], "REPRODUCED", a)
                self.assertEqual(b["state"], "REPRODUCED", b)
                self.assertNotEqual(a["run_id"], b["run_id"])
                if single:
                    self.assertGreater(max(a["queue_ms"], b["queue_ms"]), 100)
                else:
                    self.assertNotEqual(a["port"], b["port"])
                self.cleaned(a)
                self.cleaned(b)

    def test_git_performance_comparison(self):
        (self.root / "status.txt").write_text("Tersimpan")
        self.prepare(repo=True)
        (self.checkout / "status.txt").write_text("Tersimpan\n")
        self.path.write_text(json.dumps(dict(self.plan, performance=POLICY)))
        comparison = self.cli("compare", self.tid, str(self.path))
        self.assertEqual(len(comparison["base"]["samples"]), 3, comparison)
        self.assertEqual(len(comparison["candidate"]["samples"]), 3)
        self.assertIn("delta_pct", comparison)
        self.assertEqual(len(comparison["candidate"]["trace"]["requests"]), 5)
        self.assertTrue(comparison["candidate"]["trace_uri"].endswith("#/trace"))
        self.assertNotEqual(comparison["base"]["build"], comparison["candidate"]["build"])
        self.assertFalse(git(self.root, "status", "--porcelain"))

    def test_policy_comparability(self):
        base = {
            "samples": [99, 100, 101],
            "state": "NOT_REPRODUCED",
            "machine": "one",
            "plan_hash": "hash",
            "base_sha": "base",
            "project": "example",
        }
        for change, expected in [
            ({"samples": [80, 80, 80]}, "FASTER"),
            ({"samples": [90, 90, 90]}, "FASTER"),
            ({"samples": [110, 110, 110]}, "REGRESSION"),
            ({"state": "BLOCKED"}, "INCONCLUSIVE"),
            ({"samples": [120, 120, 120]}, "REGRESSION"),
            ({"samples": [10, 100, 200]}, "INCONCLUSIVE"),
            ({"machine": "two"}, "INCONCLUSIVE"),
            ({"samples": [10]}, "INCONCLUSIVE"),
            ({"state": "REPRODUCED"}, "FAIL"),
        ]:
            self.assertEqual(
                lab_runtime.compare(base, dict(base, **change), POLICY)["state"], expected
            )
