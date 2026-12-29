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
