"""Tes server lokal pada salinan gabungan DEV dan QA yang terpisah."""

import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

from ork import jobs, qa, qa_local, testplan, verify
from tests.test_store import Base

SERVER = """
import json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

root = Path(os.environ['ORK_TEST_ROOT'])
assert root == Path.cwd() and not (root / '.git').exists()
assert json.loads((root / 'states.json').read_text()) == ['FK-101']
assert (root / 'button.txt').read_text() == 'Lihat'
origin = urlsplit(os.environ['ORK_QA_ORIGIN'])

class Page(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200)
        if '--no-header' not in sys.argv:
            self.send_header('X-Ork-Build', os.environ['ORK_QA_BUILD'])
        self.send_header('Content-Type', 'text/html')
        self.end_headers()

    def do_GET(self):
        self.do_HEAD()
        self.wfile.write(b'''<div style="max-width:300px;overflow:auto">
          <table><tbody><tr><td style="min-width:800px">FK-101</td>
          <td><button id="action">Lihat</button></td></tr></tbody></table>
          </div>''')

ThreadingHTTPServer((origin.hostname, origin.port), Page).serve_forever()
"""


class LocalQA(Base):
    def start(self, task):
        agent = jobs.Agent(self.s, self.s.reserve(task["id"], task["revision"])["id"])
        agent.ack(1)
        return agent

    def setUp(self):
        super().setUp()
        dev = self.task("dev", mode="write", paths=["states.json"])
        task = self.task("qa", job="QA", mode="write", paths=["button.txt"], depends_on=[dev["id"]])
        self.dev_id = dev["id"]
        self.source = Path(dev["checkout"]) / "states.json"
        writer = self.start(dev)
        self.source.write_text('["FK-101"]')
        writer.submit_report(
            "dev-report",
            "PASS",
            "Kode diperiksa",
            dev["base_sha"],
            [],
            [{"name": "kode", "result": "PASS"}],
            [],
            ["states.json"],
        )
        jobs.review_dependency(self.s, dev["id"], "dev-report", "Diperiksa")
        self.start(task)
        self.tid = task["id"]
        self.root = Path(task["checkout"])
        (self.root / "button.txt").write_text("Lihat")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.config = {"argv": [sys.executable, "-I", "-B", "-c", SERVER], "timeout": 5}
        self.previous = {
            "url": f"http://127.0.0.1:{port}/admin",
            "viewport": {"width": 390, "height": 660},
            "timeout_ms": 1500,
            "steps": [
                {"action": "expect_text", "selector": "table", "text": "FK-101"},
                {"action": "expect_in_viewport", "selector": "#action"},
            ],
        }
        text, visible = self.previous["steps"]
        self.plan = dict(
            self.previous,
            steps=[
                dict(text, action="expect_cell", row=1, column=1),
                dict(visible, action="scroll_into_view"),
                visible,
            ],
        )

    def require_browser(self):
        try:
            from playwright.sync_api import BrowserContext

            if not hasattr(BrowserContext, "route_web_socket"):
                self.skipTest("Playwright belum mendukung WebSocket.")
        except ImportError:
            self.skipTest("Playwright tidak tersedia.")

    def legacy_failure(self):
        # Simulasikan respons browser sebelum pemeriksaan HEAD diperkenalkan.
        def no_build(plan, report):
            report.update(build_changed=True, build_id=None)
            report["steps"].append({"action": "open", "state": "FAIL", "actual": "Tanpa build"})

        with patch("ork.browser.preflight"), patch("ork.browser._browse", side_effect=no_build):
            failed = qa.run(self.s, self.tid, self.previous)
        self.assertEqual(failed["state"], "FAIL")
        self.assertTrue(verify.status(self.s, self.tid)["blockers"])
        return failed["run_id"]

    def fake_pass(self, plan, report):
        image = Path(report["report_path"]).with_name("simulasi.png")
        qa._save(image, b"simulasi")
        report["screenshots"].append(str(image))
        report["build_id"] = report["content_hash"]
        report["steps"].append({"action": "expect_cell", "state": "PASS", "actual": "FK-101"})

    def submit(self):
        worker = jobs.Agent(self.s, self.s.task(self.tid)["attempt_id"])
        worker.submit_report(
            "qa-report",
            "PASS",
            "Diperiksa",
            worker.assignment()["base_sha"],
            [],
            [{"name": "Uji", "result": "PASS"}],
            [],
            ["button.txt"],
        )

    def test_single_task_retry_cannot_replace_failed_server_run_even_in_old_history(self):
        with patch("ork.browser._browse", return_value="Browser tidak tersedia"):
            failed = qa_local.run(self.s, self.tid, self.plan, self.config)
        self.assertEqual(failed["state"], "ERROR")
        with self.assertRaisesRegex(ValueError, "--server"):
            qa.run(self.s, self.tid, self.plan)
        self.assertEqual(len(verify.status(self.s, self.tid)["runs"]), 1)
        # Simulasikan versi lama yang masih menerima PASS satu tugas sesudah uji gabungan.
        with (
            patch("ork.evidence._last_server", return_value=None),
            patch("ork.browser._browse", side_effect=self.fake_pass),
        ):
            result = qa.run(self.s, self.tid, self.plan)
        self.assertEqual(result["state"], "PASS")
        status = verify.status(self.s, self.tid)
        self.assertEqual(status["criteria"][0]["state"], "STALE")
        self.assertIn("--server SERVER.json", status["blockers"][0])
        self.assertFalse(verify.qa_recheck_complete(self.s, self.tid))
        with self.assertRaises(ValueError):
            verify.require(self.s, self.s.task(self.tid))
        with patch("ork.browser._browse", side_effect=self.fake_pass):
            self.assertEqual(
                qa_local.run(self.s, self.tid, self.plan, self.config)["state"], "PASS"
            )
        self.assertTrue(verify.qa_recheck_complete(self.s, self.tid))

    def test_reviewed_scenario_requires_server_from_start_of_measurement(self):
        testplan.approve(
            self.s,
            "api",
            [
                {
                    "id": "table",
                    "kind": "qa",
                    "required": True,
                    "plan": self.plan,
                    "expected": "FK-101",
                    "reason": "Periksa tabel",
                }
            ],
        )
        task = self.task(
            "table", job="QA", mode="write", paths=["label.txt"], depends_on=[self.dev_id]
        )
        self.start(task)
        tid = task["id"]
        (Path(task["checkout"]) / "label.txt").write_text("Lihat")
        config = {"argv": [sys.executable, "-c", SERVER.replace("button.txt", "label.txt")]}

        def observe(plan, report):
            criterion = verify.summary(self.s, self.s.task(tid))["criteria"][0]
            self.assertEqual(criterion["state"], "RUNNING")
            self.assertIn("--server", criterion["retry"])
            self.fake_pass(plan, report)

        with patch("ork.browser._browse", side_effect=observe):
            measured = qa_local.run(self.s, tid, self.plan, config)
        self.assertEqual(measured["state"], "PASS")
        with self.assertRaisesRegex(ValueError, "--server"):
            verify.run(self.s, tid, "table")
        with self.assertRaisesRegex(ValueError, "--server"):
            qa.run(self.s, tid, self.plan)
        self.assertEqual(len(verify.status(self.s, tid)["runs"]), 1)

    def test_only_existing_server_scenario_can_repeat_after_report_without_changing_decisions(self):
        with patch("ork.browser._browse", side_effect=self.fake_pass):
            with patch("ork.browser.preflight"):
                qa.run(self.s, self.tid, self.previous)
            qa_local.run(self.s, self.tid, self.plan, self.config)
            self.submit()
            for state in ("review", "done"):
                with self.subTest(state=state):
                    task = self.s.task(self.tid)
                    self.assertEqual(task["state"], state)
                    with self.assertRaisesRegex(ValueError, "hanya skenario"):
                        qa_local.run(self.s, self.tid, self.previous, self.config)
                    repeat = qa_local.run(self.s, self.tid, self.plan, self.config)
                    self.assertEqual(repeat["state"], "PASS")
                    self.assertEqual(self.s.task(self.tid), task)
                    if state == "review":
                        jobs.confirm_integration(self.s, "R1", "Uji gabungan simulasi")
                        jobs.review(self.s, self.tid, "qa-report", "Sesuai")
            (self.root / "button.txt").write_text("Berubah")
            with self.assertRaisesRegex(ValueError, "berubah"):
                qa_local.run(self.s, self.tid, self.plan, self.config)
            (self.root / "button.txt").write_text("Lihat")
            self.s.sql("INSERT INTO metadata VALUES(?,?)", ("diff:" + self.tid, "{}"))
            with self.assertRaisesRegex(ValueError, "Keputusan"):
                qa_local.run(self.s, self.tid, self.plan, self.config)

    def test_combined_build_and_refined_table_check_use_real_browser(self):
        self.require_browser()
        (self.root / "button.txt").write_text("Lama")
        old_id = self.legacy_failure()
        (self.root / "button.txt").write_text("Lihat")
        self.assertEqual(verify.status(self.s, self.tid)["criteria"][0]["state"], "STALE")
        run = qa_local.run(self.s, self.tid, self.plan, self.config, previous=self.previous)
        self.assertEqual(run["state"], "PASS", run)
        self.assertEqual(run["build_id"], run["server"]["build_hash"])
        self.assertNotEqual(run["build_id"], run["content_hash"])
        pin = self.s.one(
            "SELECT task_id,report_id,digest FROM dependency_reviews WHERE task_id=?", self.dev_id
        )
        self.assertEqual(run["server"]["dependencies"], [pin])
        self.assertEqual(
            [step["action"] for step in run["steps"][1:4]],
            ["expect_cell", "scroll_into_view", "expect_in_viewport"],
        )
        self.assertEqual(run["steps"][1]["actual"], "FK-101")
        self.assertTrue(Path(run["screenshots"][0]).read_bytes().startswith(b"\x89PNG"))
        status = verify.status(self.s, self.tid)
        self.assertEqual(status["blockers"], [])
        self.assertEqual(status["refinements"], {old_id: run["run_id"]})
        self.assertIn(
            "--server SERVER.json --refine-from LAMA.json", status["criteria"][0]["retry"]
        )
        self.assertEqual(run["refines"]["run_id"], old_id)
        self.assertEqual([c["state"] for c in status["criteria"]], ["PASS"])
        verify.require(self.s, self.s.task(self.tid))
        with self.assertRaisesRegex(ValueError, "--refine-from"):
            qa_local.run(self.s, self.tid, self.plan, self.config)
        self.assertEqual(len(verify.status(self.s, self.tid)["runs"]), 2)
        old = self.s.one("SELECT body FROM verification_runs WHERE id=?", old_id)
        self.assertEqual(json.loads(old["body"])["state"], "ERROR")
        self.assertFalse(list(self.s.home.glob("qa-local-*")))
        self.assertEqual(
            (self.root / "states.json").read_bytes(), (self.api / "states.json").read_bytes()
        )
        self.assertFalse((self.source.parent / "button.txt").exists())
        self.source.write_text('["FK-999"]')
        stale = verify.status(self.s, self.tid)
        self.assertFalse(stale.get("refinements"))
        for blocker in stale["blockers"]:
            self.assertIn("--server SERVER.json --refine-from LAMA.json", blocker)
        self.assertEqual(len(stale["blockers"]), 2)
        self.assertEqual([c["state"] for c in stale["criteria"]], ["STALE", "STALE"])
        with self.assertRaises(ValueError):
            verify.require(self.s, self.s.task(self.tid))

    def test_missing_header_does_not_create_run(self):
        config = {"argv": [*self.config["argv"], "--no-header"], "timeout": 1}
        with self.assertRaisesRegex(ValueError, "X-Ork-Build"):
            qa_local.run(self.s, self.tid, self.plan, config)
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])
        self.assertFalse(list(self.s.home.glob("qa-local-*")))

    def test_dependency_changed_before_server_start(self):
        self.source.write_text('["FK-999"]')
        with patch("ork.qa_local._server") as server, self.assertRaisesRegex(ValueError, "berubah"):
            qa_local.run(self.s, self.tid, self.plan, self.config)
        server.assert_not_called()
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])

    def test_refinement_rejects_changed_plan_and_preserves_original_blocker(self):
        self.legacy_failure()
        cell, scroll, visible = self.plan["steps"]
        changes = [
            {"url": self.plan["url"] + "/lain"},
            {"viewport": {"width": 900, "height": 660}},
            {"steps": [dict(cell, text="FK-999"), scroll, visible]},
            {"steps": [dict(cell, selector="#lain"), scroll, visible]},
            {"steps": [cell, dict(scroll, selector="#lain"), visible]},
            {"steps": [scroll, visible, cell]},
            {"steps": [cell]},
        ]
        with patch("ork.qa_local._server") as server:
            for fields in changes:
                with (
                    self.subTest(fields=fields),
                    self.assertRaisesRegex(ValueError, "rencana awal"),
                ):
                    qa_local.run(
                        self.s, self.tid, {**self.plan, **fields}, self.config, self.previous
                    )
        server.assert_not_called()
        self.assertEqual(len(self.s.rows("SELECT * FROM verification_runs")), 1)
        self.assertTrue(verify.status(self.s, self.tid)["blockers"])

    def test_cannot_refine_after_assertion_ran(self):
        self.require_browser()
        run = qa_local.run(self.s, self.tid, self.previous, self.config)
        self.assertEqual(run["state"], "FAIL", run)
        self.assertEqual(run["steps"][1]["action"], "expect_text")
        self.assertEqual(run["steps"][1]["state"], "FAIL")
        with self.assertRaisesRegex(ValueError, "pembukaan"):
            qa_local.run(self.s, self.tid, self.plan, self.config, self.previous)
        self.assertTrue(verify.status(self.s, self.tid)["blockers"])

    def test_launcher_may_add_build_output_but_cannot_change_sources(self):
        command = SERVER.replace(
            "class Page(",
            "(root/'states.json').write_text('changed')\nclass Page(",
        )
        with self.assertRaisesRegex(ValueError, "input server berubah"):
            qa_local.run(self.s, self.tid, self.plan, {"argv": [sys.executable, "-c", command]})
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])
        self.assertEqual(self.source.read_text(), '["FK-101"]')

    def test_report_submitted_while_server_warms_up_does_not_gain_requirement(self):
        original = verify._begin

        def report_first(*args, **kwargs):
            self.submit()
            return original(*args, **kwargs)

        with (
            patch("ork.verify._begin", side_effect=report_first),
            self.assertRaisesRegex(ValueError, "menyiapkan QA"),
        ):
            qa_local.run(self.s, self.tid, self.plan, self.config)
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])

    def test_scrolling_requires_assertion_and_cells_require_positive_coordinates(self):
        for steps in (
            self.plan["steps"][:2],
            [dict(self.plan["steps"][0], row=0)],
            [dict(self.plan["steps"][0], column=True)],
        ):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                qa_local.run(self.s, self.tid, dict(self.plan, steps=steps), self.config)
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])
