import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, jobs, mcp
from tests.test_store import Base


class BacklogIntegration(Base):
    def cli(self, *args, fail=False):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).parents[1] / "bin/ork.py"),
                "--home",
                str(self.s.home),
                *args,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, int(fail), result.stderr)
        return result.stderr if fail else json.loads(result.stdout)

    def test_git_integration_cli(self):
        for alias in ("api", "ui"):
            task = self.task(alias, project=alias, mode="write", paths=["states.json"])
            agent = jobs.Agent(self.s, self.s.reserve(task["id"], 1)["id"])
            agent.ack(1)
            (Path(task["checkout"]) / "states.json").write_text("baru")
            agent.submit_report(
                alias,
                "PASS",
                "ok",
                task["base_sha"],
                [],
                [{"name": "unit", "result": "PASS"}],
                [],
                ["states.json"],
            )
        command = [
            sys.executable,
            "-c",
            "from pathlib import Path; assert Path('states.json').read_text()=='baru' and not Path('.git').exists()",
        ]
        plan = self.s.home / "tes.json"
        plan.write_text(json.dumps({"api": command, "ui": command}))
        result = self.cli("integration", "run", "R1", str(plan))
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result, self.cli("integration", "status", "R1")["runs"][0])
        confirmed = self.cli("confirm-integration", "R1", "--run-id", result["id"])
        self.assertEqual(confirmed["digest"], result["digest"])
        self.assertNotEqual((self.api / "states.json").read_text(), "baru")

    def test_panel_draft_and_changed_schedule_do_not_dispatch_stale_tasks(self):
        template = self.cli("workflow", "template", "feature", "R1", "api")
        raw = json.dumps(template)
        preview = self.cli("workflow", "preview", "--draft-json", raw)
        self.assertEqual(preview["levels"][0], ["be", "fe"])
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))
        created = self.cli("workflow", "create", "--draft-json", raw)
        self.assertEqual(self.cli("dashboard")["workflows"], ["R1"])
        task = created["stages"][0]
        self.s.change(task["task_id"], "cancelled", "Tidak diperlukan")
        self.assertIn(
            "Alur berubah",
            self.cli("workflow", "start", "R1", "--expected", created["snapshot"], fail=True),
        )
        self.assertFalse(self.s.rows("SELECT * FROM schedules"))
        self.assertFalse(self.s.rows("SELECT * FROM sessions"))

    def test_same_file_new_bytes_after_single_final_review_do_not_pass_fresh_preview(self):
        task = self.task("fix", mode="write", paths=["states.json"])
        sid = self.s.reserve(task["id"], 1)["id"]
        agent = jobs.Agent(self.s, sid)
        agent.ack(1)
        path = Path(task["checkout"]) / "states.json"
        path.write_text("disetujui")
        agent.submit_report(
            "fix",
            "PASS",
            "baik",
            task["base_sha"],
            [],
            [{"name": "check", "result": "PASS"}],
            [],
            ["states.json"],
        )
        jobs.review(self.s, task["id"], "fix", "lulus")
        path.write_text("tidak diperiksa")
        view = self.cli("diff", task["id"])
        self.assertFalse(view["can_apply"])
        self.cli("diff", task["id"], "--apply", view["fingerprint"], fail=True)
        self.assertNotEqual((self.api / "states.json").read_text(), "tidak diperiksa")

    def test_review_request_has_single_owner_and_protects_scheduled_checkout(self):
        task = self.task("fix", mode="write", paths=["states.json"])
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        actions = mcp.tools(self.s, lead["id"])
        actions["enable_code_review"][1](task_id=task["id"], revision=1)
        admin = self.cli("code-review", "status", task["id"])
        self.assertEqual(actions["code_review_status"][1](task["id"]), admin)
        self.assertTrue(admin["enabled"])
        writer = self.s.reserve(task["id"], 1)
        worker = mcp.tools(self.s, writer["id"])
        self.assertNotIn("enable_code_review", worker)
        self.assertNotIn("code_review_status", worker)
        worker["ack"][1](revision=1)
        (Path(task["checkout"]) / "states.json").write_text("perubahan")
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            worker["submit_report"][1](
                "w1",
                "PASS",
                "tes",
                task["base_sha"],
                [],
                [{"name": "test", "result": "PASS"}],
                [],
                ["states.json"],
            )
        board = dashboard.status(self.s)
        target = next(t for t in board["tasks"] if t["id"] == task["id"])
        self.assertEqual(target["code_review"]["round"], 1)
        self.assertEqual(target["code_review"]["state"], "starting")
        self.assertFalse(self.cli("cleanup", "--preview")["checkouts"][0]["removable"])
        self.assertFalse(self.cli("diff", task["id"])["can_apply"])

    def test_claudia_draft_is_editable_without_grant_or_launch(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "Susun fitur")
        tools = mcp.tools(self.s, lead["id"])
        draft = {
            "request_id": "PLAN",
            "test_plan": "Periksa BE dan FE",
            "stages": [
                {
                    "id": "be",
                    "project": "api",
                    "job": "BE",
                    "brief": "Tambahkan",
                    "depends_on": [],
                    "paths": ["status"],
                },
                {
                    "id": "fe",
                    "project": "ui",
                    "job": "FE",
                    "brief": "Sesuaikan",
                    "depends_on": [],
                    "paths": ["status"],
                },
                {
                    "id": "qa",
                    "project": "ui",
                    "job": "QA",
                    "brief": "Verifikasi",
                    "depends_on": ["be", "fe"],
                },
            ],
        }
        view = tools["plan_workflow"][1](**draft)
        self.assertEqual(view["slot_estimate"]["peak"], 2)
        self.assertEqual(view["slot_estimate"]["by_level"], [2, 1])
        self.assertEqual(self.cli("dashboard")["plans"], ["PLAN"])
        saved = self.cli("workflow", "plan", "PLAN")
        self.assertEqual(saved["test_plan"], draft["test_plan"])
        self.assertFalse(self.s.rows("SELECT * FROM tasks"))
        self.assertFalse((self.s.home / "checkouts").exists())
        draft["test_plan"] = "Rencana diperbarui"
        tools["plan_workflow"][1](**draft)
        self.assertIn(
            "Draf Claudia berubah",
            self.cli("workflow", "create", "--draft-json", json.dumps(saved), fail=True),
        )
        saved = self.cli("workflow", "plan", "PLAN")
        saved["stages"][1]["depends_on"] = ["be"]
        saved["test_plan"] = "Bandingkan JSON"
        preview = self.cli("workflow", "preview", "--draft-json", json.dumps(saved))
        self.assertEqual(preview["slot_estimate"]["peak"], 1)
        result = self.cli("workflow", "create", "--draft-json", json.dumps(saved))
        self.assertEqual(result["test_plan"], saved["test_plan"])
        self.assertEqual(self.cli("dashboard")["plans"], [])
        self.assertFalse(self.s.rows("SELECT * FROM schedules"))
        self.assertFalse(self.s.rows("SELECT * FROM sessions WHERE task_id IS NOT NULL"))
        with self.assertRaises(ValueError):
            tools["plan_workflow"][1](**draft)

    def test_changed_git_head_after_failure_cannot_authorize_new_work(self):
        from ork import integration

        stages = []
        for alias in ("api", "ui"):
            stages.append(
                {
                    "id": alias,
                    "project": alias,
                    "job": "DEV",
                    "brief": "edit",
                    "depends_on": [],
                    "paths": ["states.json"],
                }
            )
        flow = self.cli(
            "workflow", "create", "--draft-json", json.dumps({"request_id": "R", "stages": stages})
        )
        for stage in flow["stages"]:
            session = self.s.reserve(stage["task_id"], 1)
            worker = jobs.Agent(self.s, session["id"])
            worker.ack(1)
            (Path(session["root"]) / "states.json").write_text("[]")
            worker.submit_report(
                stage["task_id"],
                "PASS",
                "unit",
                session["base_sha"],
                [],
                [{"name": "unit", "result": "PASS"}],
                [],
                ["states.json"],
            )
        plan = {alias: [sys.executable, "-c", "raise SystemExit(2)"] for alias in ("api", "ui")}
        path = self.s.home / "plan.json"
        path.write_text(json.dumps(plan))
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).parents[1] / "bin/ork.py"),
                "--home",
                str(self.s.home),
                "integration",
                "run",
                "R",
                str(path),
                "--max-repairs",
                "1",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        failed = json.loads(result.stdout)
        self.assertEqual(failed["state"], "FAIL")
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "--allow-empty",
                "-qm",
                "basis baru",
            ],
            cwd=self.api,
            check=True,
        )
        with self.assertRaisesRegex(ValueError, "Basis sumber"):
            integration.heal(self.s, "R", failed["id"], "api", "periksa lagi")
        self.assertEqual(len(self.s.rows("SELECT * FROM tasks")), 2)

    def test_release_proposal_is_not_consent(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "check")
        task = self.task()
        session = self.s.reserve(task["id"], 1)
        self.s.change(task["id"], "done", "ok")
        reply = mcp.tools(self.s, lead["id"])["release"][1](session["id"])
        self.assertTrue(reply["confirmation_required"])
        self.assertTrue(self.s.binding(session["id"])["active"])
