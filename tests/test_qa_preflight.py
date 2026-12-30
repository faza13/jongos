"""Pemeriksaan server lokal sebelum langkah QA tambahan menjadi wajib."""

import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from ork import jobs, probes, qa, testplan, verify
from ork.store import Store


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.server.hits.append((self.command, self.headers["Host"], self.path))
        self.send_response(self.server.status)
        if self.server.status == 302:
            self.send_header("Location", "/redirect")
        if self.server.build:
            self.send_header("X-Ork-Build", self.server.build)
        self.end_headers()

    def do_GET(self):
        self.server.hits.append((self.command, self.headers["Host"], self.path))
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("X-Ork-Build", self.server.page_build)
        self.end_headers()
        self.wfile.write(b"<p>Contoh</p>")


class Preflight(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.s = Store(home / "data")
        self.addCleanup(self.s.close)
        (home / "ui").mkdir()
        self.s.register("ui", home / "ui", no_git=True)
        server = self.server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        server.hits = []
        server.status = 200
        server.build = server.page_build = None
        self.host = f"localhost:{server.server_port}"
        self.plan = {
            "url": f"http://{self.host}/daftar?q=1#hasil",
            "steps": [{"action": "expect_text", "selector": "p", "text": "Contoh"}],
        }

    def start(self):
        task = self.s.create("R1", "ui", "qa", "Coba", mode="write", job="QA", paths=["a"])
        self.tid = task["id"]
        jobs.Agent(self.s, self.s.reserve(self.tid, 1)["id"]).ack(1)
        self.server.build = self.server.page_build = probes.fingerprint(Path(task["checkout"]))

    def test_missing_wrong_redirect_and_error_do_not_register_a_new_check(self):
        self.start()
        original = self.server.build
        for status, build in [(200, None), (200, "0" * 64), (302, original), (405, original)]:
            with self.subTest(status=status, build=build):
                self.server.status, self.server.build = status, build
                with self.assertRaisesRegex(ValueError, "QA"):
                    qa.run(self.s, self.tid, self.plan)
        self.assertEqual(self.server.hits, [("HEAD", self.host, "/daftar?q=1")] * 4)
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])
        self.assertEqual(verify.status(self.s, self.tid)["criteria"], [])

    def test_no_connection_or_invalid_plan_does_not_create_a_run(self):
        self.start()
        with self.assertRaises(ValueError):
            qa.run(self.s, self.tid, {**self.plan, "steps": [{"action": "layout"}]})
        self.assertEqual(self.server.hits, [])
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaisesRegex(ValueError, "QA"):
            qa.run(self.s, self.tid, self.plan)
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])

    def test_change_during_head_does_not_register_a_check_for_another_build(self):
        self.start()
        original = qa.preflight

        def change(plan, content_hash):
            original(plan, content_hash)
            (verify._source(self.s, self.tid) / "a").write_text("Build baru")

        with (
            patch("ork.browser.preflight", side_effect=change),
            patch("ork.browser._browse") as browser,
            self.assertRaisesRegex(ValueError, "selama HEAD"),
        ):
            qa.run(self.s, self.tid, self.plan)
        browser.assert_not_called()
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])

    def test_report_during_head_does_not_gain_a_new_check(self):
        self.start()
        root = verify._source(self.s, self.tid)
        (root / "a").write_text("Isi laporan")
        self.server.build = probes.fingerprint(root)
        original = qa.preflight

        def submit(plan, content_hash):
            original(plan, content_hash)
            worker = jobs.Agent(self.s, self.s.task(self.tid)["attempt_id"])
            worker.submit_report(
                "laporan",
                "PASS",
                "Diperiksa",
                worker.assignment()["base_sha"],
                [],
                [{"name": "Uji", "result": "PASS"}],
                [],
                ["a"],
            )

        with (
            patch("ork.browser.preflight", side_effect=submit),
            patch("ork.browser._browse") as browser,
            self.assertRaisesRegex(ValueError, "selama HEAD"),
        ):
            qa.run(self.s, self.tid, self.plan)
        browser.assert_not_called()
        self.assertEqual(self.s.task(self.tid)["state"], "review")
        self.assertEqual(self.s.rows("SELECT * FROM verification_runs"), [])

    def test_reviewed_plan_does_not_depend_on_head(self):
        testplan.approve(
            self.s,
            "ui",
            [
                {
                    "id": "form",
                    "kind": "qa",
                    "plan": self.plan,
                    "required": True,
                    "expected": "Terlihat",
                    "reason": "Periksa",
                }
            ],
        )
        self.start()
        with patch("ork.browser._browse", return_value="Browser tidak tersedia"):
            self.assertEqual(qa.run(self.s, self.tid, self.plan)["state"], "FAIL")
        self.assertEqual(self.server.hits, [])
        self.assertTrue(verify.status(self.s, self.tid)["blockers"])

    def test_failed_actual_run_remains_required_and_retry_skips_head(self):
        self.start()
        with patch("ork.browser._browse", return_value="Browser tidak tersedia"):
            self.assertEqual(qa.run(self.s, self.tid, self.plan)["state"], "FAIL")
            self.server.status = 405
            self.assertEqual(qa.run(self.s, self.tid, self.plan)["state"], "FAIL")
        self.assertEqual(self.server.hits, [("HEAD", self.host, "/daftar?q=1")])
        self.assertEqual(len(self.s.rows("SELECT * FROM verification_runs")), 2)
        result = verify.status(self.s, self.tid)
        self.assertEqual(len(result["blockers"]), 1)
        self.assertTrue(result["criteria"][0]["required"])

    def test_real_browser_rechecks_build_after_successful_head(self):
        try:
            from playwright.sync_api import BrowserContext

            if not hasattr(BrowserContext, "route_web_socket"):
                self.skipTest("Playwright belum mendukung WebSocket.")
        except ImportError:
            self.skipTest("Playwright tidak tersedia.")
        self.start()
        self.server.page_build = "1" * 64
        bad = qa.run(self.s, self.tid, self.plan)
        self.assertEqual(bad["state"], "FAIL")
        self.assertTrue(bad["build_changed"])
        self.assertTrue(verify.status(self.s, self.tid)["blockers"])
        self.server.page_build = self.server.build
        good = qa.run(self.s, self.tid, self.plan)
        self.assertEqual(good["state"], "PASS", good)
        self.assertEqual(verify.status(self.s, self.tid)["blockers"], [])
