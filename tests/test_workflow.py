import argparse
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from ork import dashboard, jobs, limits, scheduler, workflow
from ork.store import Store


class Workflow(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.s = Store(root / "data")
        self.addCleanup(self.s.close)
        for alias in ("api", "ui"):
            project = root / alias
            project.mkdir()
            (project / "states.json").write_text("[]")
            self.s.register(alias, project, no_git=True)
        self.parser = argparse.ArgumentParser(prog="ork")
        workflow.add_commands(self.parser.add_subparsers(dest="cmd", required=True))
        self.launch = self.enterContext(
            patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, attempt: attempt)
        )

    def cli(self, *args, draft=None):
        command = self.parser.parse_args(["workflow", *map(str, args)])
        if draft is None:
            return workflow.handle(self.s, command)
        with patch("sys.stdin", io.StringIO(json.dumps(draft))):
            return workflow.handle(self.s, command)

    @staticmethod
    def stages(result):
        return {stage["id"]: stage for stage in result["stages"]}

    def feature(self):
        draft = self.cli("template", "feature", "R1", "api")
        stages = self.stages(draft)
        stages["fe"]["project"] = "ui"
        for key in ("be", "fe"):
            stages[key]["paths"] = ["states.json"]
        return draft

    def test_draft_conflict(self):
        draft = self.feature()
        self.stages(draft)["fe"].update(project="api", paths=["STATES.json", "new"])
        self.stages(draft)["docs"]["paths"] = ["new/guide.md"]
        view = self.cli("preview", draft=draft)
        self.assertEqual(len(view["conflicts"]), 2)
        self.assertIn("be", view["conflicts"][0])
        self.assertIn("fe", view["conflicts"][0])
        self.assertIn("new/guide.md", view["conflicts"][1])
        with self.assertRaisesRegex(ValueError, "Konflik"):
            self.cli("create", draft=draft)
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))
        self.assertFalse((self.s.home / "checkouts").exists())

    def test_active_conflict(self):
        draft = self.feature()
        first = self.s.create("one", "api", "a", "one", "write", paths=["states.json"])
        other = self.s.create("two", "api", "b", "two", "write", paths=["states.json"])
        self.s.reserve(first["id"], 1)
        self.assertIn(first["id"], self.cli("preview", draft=draft)["conflicts"][0])
        self.assertIn(other["id"], dashboard.status(self.s)["conflicts"][0])
        with self.assertRaisesRegex(ValueError, "states.json"):
            self.s.reserve(other["id"], 1)
        self.assertIsNone(self.s.task(other["id"])["attempt_id"])
        self.s.change(first["id"], "cancelled", "stop")
        self.s.reserve(other["id"], 1)

    def test_templates_are_editable_and_preview_has_no_side_effects(self):
        before = self.s.revision()
        names = [item["id"] for item in self.cli("templates")["templates"]]
        self.assertCountEqual(names, ["bugfix", "feature", "mr-review", "rca", "ui-audit"])
        for name in names:
            draft = self.cli("template", name, "R1", "api")
            self.assertTrue(all("paths" not in st for st in draft["stages"]))
            self.assertTrue(self.cli("preview", "-", draft=draft)["levels"])
        draft = self.feature()
        draft["stages"].reverse()
        self.stages(draft)["qa"].update(job="test", brief="Uji dua cabang", priority=0)
        path = self.s.home / "draft.json"
        path.write_text(json.dumps(draft))
        preview = self.cli("preview", path)
        self.assertCountEqual(preview["levels"][0], ["be", "fe"])
        self.assertEqual(preview["levels"][1:], [["qa"], ["review"], ["docs"]])
        stages = self.stages(preview)
        self.assertEqual(stages["qa"]["job"], "TEST")
        self.assertEqual(stages["qa"]["priority"], 0)
        self.assertEqual(stages["qa"]["mode"], "read")
        self.assertEqual(stages["fe"]["mode"], "write")
        self.assertEqual(stages["qa"]["blocked_by"], ["be", "fe"])
        self.assertTrue(stages["qa"]["blockers"])
        self.assertEqual(self.s.revision(), before)
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))
        self.assertFalse((self.s.home / "checkouts").exists())
        self.launch.assert_not_called()

    def test_invalid_input_rejected_before_any_task_or_copy(self):
        project = Path(self.s.project("api")["root"])
        (project / "dir").mkdir()
        (project / "link").symlink_to(project / "states.json")
        for change in [
            {"depends_on": ["unknown"]},
            {"depends_on": ["be", "be"]},
            {"depends_on": ["docs"]},
            {"depends_on": "qa"},
            {"depends_on": [{}]},
            {"id": "be"},
            {"job": None},
            {"brief": "  "},
            {"project": "unknown"},
            {"priority": True},
            {"priority": 101},
            {"priority": -1},
            {"mode": "write"},
            {"path": ["states.json"]},
            {"paths": None},
            {"paths": []},
            *({"paths": [p]} for p in ("dir", "link", "/x", "*.py", "../x", ".git/config", "")),
        ]:
            with self.subTest(change=change):
                draft = self.feature()
                self.stages(draft)["docs"].update(change)
                for cmd in ("preview", "create"):
                    with self.assertRaises(ValueError):
                        self.cli(cmd, draft=draft)
        draft = self.feature()
        self.stages(draft)["be"]["depends_on"] = ["review"]
        with self.assertRaises(ValueError):
            self.cli("create", draft=draft)
        for raw in ("[]", "{}", "{", '{"request_id":"R1","stages":[]}', '{"id":1,"id":2}'):
            with patch("sys.stdin", io.StringIO(raw)), self.assertRaises(ValueError):
                self.cli("create")
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))
        self.assertFalse((self.s.home / "checkouts").exists())
        self.launch.assert_not_called()

    def test_creation_reuses_tasks_and_rejects_other_drafts_or_manual_requests(self):
        draft = self.feature()
        draft["stages"].reverse()
        created = self.cli("create", draft=draft)
        rows = self.stages(created)
        self.assertEqual({row["state"] for row in rows.values()}, {"queued"})
        self.assertFalse(any(row["auto_dispatch"] for row in rows.values()))
        self.assertEqual(rows["qa"]["blocked_by"], ["be", "fe"])
        qa = self.s.task(rows["qa"]["task_id"])
        self.assertEqual(json.loads(qa["depends"]), [rows[k]["task_id"] for k in ("be", "fe")])
        self.assertEqual(len(self.s.rows("SELECT * FROM grants")), 2)
        before = self.s.revision()
        self.assertEqual(self.cli("create", draft=draft), created)
        self.assertEqual(self.cli("status", "R1"), created)
        self.assertEqual(self.s.revision(), before)
        self.stages(draft)["be"]["paths"] = ["other.json"]
        with self.assertRaises(ValueError):
            self.cli("create", draft=draft)
        draft["request_id"] = "manual"
        self.s.create("manual", "api", "be", "Tugas lain")
        with self.assertRaises(ValueError):
            self.cli("create", draft=draft)
        with self.assertRaises(ValueError):
            self.cli("start", "manual")
        self.assertEqual(len(self.s.rows("SELECT id FROM tasks")), 6)
        self.launch.assert_not_called()

    def test_start_preserves_priorities_pauses_and_other_manual_tasks(self):
        limits.configure(self.s, {"max_workers": 1})
        manual = self.s.create("manual", "ui", "other", "Periksa konfigurasi")
        draft = self.feature()
        self.stages(draft)["be"]["priority"] = 0
        self.stages(draft)["fe"]["priority"] = 100
        self.cli("create", draft=draft)
        rows = self.stages(self.cli("start", "R1"))
        self.assertEqual(rows["fe"]["state"], "starting")
        self.assertEqual(rows["be"]["priority"], 0)
        self.assertTrue(rows["be"]["auto_dispatch"])
        self.assertTrue(rows["be"]["blockers"])
        self.assertEqual(rows["qa"]["blocked_by"], ["be", "fe"])
        scheduler.schedule(self.s, rows["be"]["task_id"], rows["be"]["revision"], pause=True)
        before = self.s.revision()
        again = self.stages(self.cli("start", "R1"))
        self.assertFalse(again["be"]["auto_dispatch"])
        self.assertEqual(self.s.revision(), before)
        limits.configure(self.s, {"max_workers": 3})
        self.assertEqual(self.s.task(manual["id"]), manual)
        self.launch.assert_called_once()

    def test_preflight_failure_pauses_only_bad_stage_and_retry_does_not_reauthorize(self):
        draft = self.feature()
        self.cli("create", draft=draft)
        (Path(self.s.project("api")["root"]) / "states.json").write_text("[1]")
        status = self.cli("start", "R1")
        rows = self.stages(status)
        self.assertTrue(rows["be"]["queue_error"])
        self.assertIn(rows["be"]["queue_error"], rows["be"]["blockers"])
        self.assertFalse(rows["be"]["auto_dispatch"])
        self.assertEqual(rows["fe"]["state"], "starting")
        self.assertEqual(self.cli("start", "R1"), status)
        self.launch.assert_called_once()

    def test_failed_copy_rolls_back_tasks_and_events_before_retry(self):
        draft = self.feature()
        del self.stages(draft)["be"]["paths"]
        ui = Path(self.s.project("ui")["root"])
        (ui / "other").symlink_to(ui / "states.json")
        before = self.s.revision()
        with self.assertRaises(ValueError):
            self.cli("create", draft=draft)
        self.assertEqual(before, self.s.revision())
        self.assertFalse(self.s.rows("SELECT id FROM tasks"))
        with self.assertRaises(ValueError):
            self.cli("status", "R1")
        del self.stages(draft)["fe"]["paths"]
        self.assertEqual(len(self.cli("create", draft=draft)["stages"]), 5)
        self.launch.assert_not_called()

    def test_concurrent_start_launches_each_ready_task_once(self):
        self.cli("create", draft=self.feature())
        gate = Barrier(2)

        def start():
            peer = Store(self.s.home)
            try:
                command = self.parser.parse_args(["workflow", "start", "R1"])
                gate.wait(timeout=5)
                workflow.handle(peer, command)
            finally:
                peer.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = [pool.submit(start) for _ in range(2)]
            for run in runs:
                run.result()
        rows = self.stages(self.cli("status", "R1"))
        self.assertCountEqual(
            [call.args[1]["task_id"] for call in self.launch.call_args_list],
            [rows[k]["task_id"] for k in ("be", "fe")],
        )
        self.assertTrue(all(rows[k]["auto_dispatch"] for k in ("qa", "review", "docs")))

    def test_retry_after_interruption_and_unconfirmed_launch_keeps_reservation(self):
        draft = self.cli("template", "rca", "R1", "api")
        draft["stages"] = draft["stages"][:1]
        self.cli("create", draft=draft)
        with (
            patch("ork.scheduler.drain", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.cli("start", "R1")
        self.launch.assert_not_called()
        self.launch.side_effect = OSError("lost reply")
        status = self.cli("start", "R1")
        stage = status["stages"][0]
        self.assertEqual(stage["state"], "starting")
        self.assertTrue(stage["attempt_id"])
        self.assertIn("recover --preview", " ".join(stage["blockers"]))
        self.assertEqual(self.cli("start", "R1"), status)
        self.launch.assert_called_once()

    def report(self, stage, report_id, *, outcome="PASS", content=None):
        self.assertEqual(stage["state"], "starting")
        worker = jobs.Agent(self.s, stage["attempt_id"])
        assignment = worker.assignment()
        worker.ack(assignment["revision"])
        changed = []
        if content is not None:
            (name,) = assignment["paths"]
            (Path(stage["checkout"]) / name).write_text(content)
            changed.append(name)
        worker.submit_report(
            report_id,
            outcome,
            "Hasil " + report_id,
            assignment["base_sha"],
            [],
            [{"name": "Tes lokal", "result": "PASS"}],
            [],
            changed,
        )
        return assignment

    def test_parallel_writes_qa_review_return_to_be_and_docs(self):
        limits.configure(self.s, {"max_workers": 8})
        draft = self.feature()
        self.stages(draft)["docs"]["paths"] = ["guide.md"]
        self.cli("create", draft=draft)
        rows = self.stages(self.cli("start", "R1"))
        self.assertEqual(self.launch.call_count, 2)
        be, fe = rows["be"], rows["fe"]
        self.report(be, "be1", content='["old"]')
        self.report(fe, "fe1", content='["new"]')
        jobs.review_dependency(self.s, be["task_id"], "be1", "Periksa BE")
        status = self.stages(self.cli("status", "R1"))
        self.assertEqual(status["qa"]["blocked_by"], ["fe"])
        self.assertTrue(status["be"]["dependency_reviewed"])
        jobs.review_dependency(self.s, fe["task_id"], "fe1", "Periksa FE")
        rows = self.stages(self.cli("status", "R1"))
        first = rows["be"]
        command = ("revise", "R1", "be", first["task_id"], first["revision"], "Ganti old ke new")
        with self.assertRaises(ValueError):
            self.cli(*command)
        qa = self.report(rows["qa"], "qa1")
        self.assertEqual([d["report_id"] for d in qa["dependency_results"]], ["be1", "fe1"])
        jobs.review(self.s, rows["qa"]["task_id"], "qa1", "Bukti tercatat")
        rows = self.stages(self.cli("status", "R1"))
        self.report(rows["review"], "review1", outcome="ISSUES")
        before = self.cli("status", "R1")
        self.assertEqual(self.stages(before)["review"]["outcome"], "ISSUES")
        self.assertEqual(self.stages(before)["docs"]["blocked_by"], ["review"])
        with self.assertRaises(ValueError):
            self.cli("revise", "R1", "be", be["task_id"], be["revision"], "Revisi usang")
        self.assertEqual(self.cli("status", "R1"), before)

        result = self.cli(*command)
        self.assertEqual(self.cli(*command), result)
        self.assertEqual(self.cli("create", draft=draft), result)
        with self.assertRaises(ValueError):
            self.cli(*command[:-1], "Instruksi berbeda")
        new = self.stages(result)
        self.assertEqual(new["fe"], rows["fe"])
        self.assertEqual(set(result["returns"][0]["replaced"]), {"be", "qa", "review", "docs"})
        for name in ("be", "qa", "review", "docs"):
            self.assertNotEqual(new[name]["task_id"], rows[name]["task_id"])
            self.assertEqual(new[name]["state"], "queued")
            self.assertFalse(new[name]["auto_dispatch"])
            self.assertEqual(
                self.s.task(rows[name]["task_id"])["state"], "done" if name == "qa" else "cancelled"
            )
        self.assertEqual(self.launch.call_count, 4)
        self.assertEqual((Path(be["checkout"]) / "states.json").read_text(), '["old"]')
        self.assertNotEqual(be["checkout"], new["be"]["checkout"])
        self.assertIn("Ganti old ke new", new["be"]["brief"])
        self.assertEqual(new["qa"]["depends"], [new["be"]["task_id"], fe["task_id"]])

        rows = self.stages(self.cli("start", "R1"))
        revised = self.report(rows["be"], "be2", content='["new"]')
        self.assertEqual(revised["paths"], ["states.json"])
        jobs.review_dependency(self.s, new["be"]["task_id"], "be2", "Periksa revisi")
        rows = self.stages(self.cli("status", "R1"))
        qa = self.report(rows["qa"], "qa2")
        self.assertEqual([d["report_id"] for d in qa["dependency_results"]], ["be2", "fe1"])
        jobs.review(self.s, rows["qa"]["task_id"], "qa2", "Keduanya sesuai")
        rows = self.stages(self.cli("status", "R1"))
        review = self.report(rows["review"], "review2")
        self.assertEqual([d["report_id"] for d in review["dependency_results"]], ["be2", "fe1"])
        jobs.review(self.s, rows["review"]["task_id"], "review2", "Revisi lolos")
        rows = self.stages(self.cli("status", "R1"))
        self.report(rows["docs"], "docs2", content="Gunakan new")
        with self.assertRaisesRegex(ValueError, "tes gabungan"):
            jobs.review(self.s, new["be"]["task_id"], "be2", "Belum bisa")
        pending = self.stages(self.cli("status", "R1"))
        self.assertIn("tes gabungan", " ".join(pending["be"]["blockers"]))
        for name in ("be", "fe"):
            self.assertEqual((Path(new[name]["checkout"]) / "states.json").read_text(), '["new"]')
        jobs.confirm_integration(self.s, "R1", "BE dan FE memuat new seperti panduan")
        for name, report in (("be", "be2"), ("fe", "fe1"), ("docs", "docs2")):
            jobs.review(self.s, new[name]["task_id"], report, "Lulus")
        final = self.cli("status", "R1")
        self.assertEqual({st["state"] for st in final["stages"]}, {"done"})
        self.assertEqual(self.cli("start", "R1"), final)
        self.assertEqual(self.launch.call_count, 8)

    def test_revision_retains_review_and_waits_for_independent_reviewer(self):
        from ork import reviews

        item = self.stages(self.cli("create", draft=self.feature()))["be"]
        reviews.enable(self.s, item["task_id"], 1)
        be = self.stages(self.cli("start", "R1"))["be"]
        self.report(be, "be-original", content='["test"]')
        current = self.stages(self.cli("status", "R1"))["be"]
        command = ("revise", "R1", "be", current["task_id"], current["revision"], "Revisi")
        with self.assertRaises(ValueError):
            self.cli(*command)
        round = reviews.status(self.s, be["task_id"])["rounds"][0]
        self.assertIn(round["review_task_id"], " ".join(current["blockers"]))
        reviewer = jobs.Agent(self.s, round["review_attempt_id"])
        reviewer.ack(1)
        reviewer.submit_report(
            "checked",
            "PASS",
            "checked",
            reviewer.assignment()["base_sha"],
            [],
            [{"name": "Tes", "result": "PASS"}],
            [],
            [],
        )
        revised = self.stages(self.cli(*command))["be"]
        self.assertTrue(reviews.status(self.s, revised["task_id"])["enabled"])

    def test_all_schedules_visible_before_first_workflow_reservation(self):
        limits.configure(self.s, {"max_workers": 1})
        draft = self.feature()
        draft["stages"] = draft["stages"][:2]
        draft["stages"][0]["priority"] = 100
        draft["stages"][1].pop("paths")
        draft["stages"][1]["job"] = "REVIEW"
        self.cli("create", draft=draft)
        stages = self.stages(self.cli("start", "R1"))
        self.assertEqual(stages["fe"]["state"], "starting")
        self.assertEqual(stages["be"]["state"], "queued")
