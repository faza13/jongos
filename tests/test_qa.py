import argparse
import json
import struct
import sys
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from ork import qa
from ork.store import Store


class QaTask(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.s = Store(self.root / "data")
        self.addCleanup(self.s.close)
        project = self.root / "ui"
        project.mkdir()
        self.s.register("ui", project, no_git=True)
        self.task = self.s.create("R1", "ui", "qa", "Uji formulir")
        self.tid = self.task["id"]
        self.plan = {"url": "http://127.0.0.1:8000/", "steps": [{"action": "layout"}]}

    def command(self, data):
        path = self.root / "plan.json"
        path.write_bytes(data)
        parser = argparse.ArgumentParser(prog="ork")
        qa.add_commands(parser.add_subparsers(dest="cmd"))
        return qa.handle(self.s, parser.parse_args(["qa", self.tid, str(path)]))

    def verify_report(self, report, state):
        self.assertEqual(report["state"], state, report)
        self.assertEqual(report["task_id"], self.tid)
        path = Path(report["report_path"])
        self.assertEqual(path.parent.parent, self.s.home)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(path.read_bytes()), report)
        for step in report["steps"]:
            self.assertTrue({"action", "expected", "actual", "state"} <= step.keys())
        for screenshot in report["screenshots"]:
            png = Path(screenshot)
            self.assertEqual(png.parent, path.parent)
            self.assertEqual(png.stat().st_mode & 0o777, 0o600)
            with png.open("rb") as image:
                header = image.read(24)
            self.assertTrue(header.startswith(b"\x89PNG\r\n\x1a\n"))
            viewport = report["viewport"]
            self.assertEqual(
                struct.unpack(">II", header[16:]), (viewport["width"], viewport["height"])
            )
        self.assertEqual(self.s.task(self.tid), self.task)


class Validation(QaTask):
    def test_unknown_task_and_non_loopback(self):
        with self.assertRaises(ValueError):
            qa.run(self.s, "unknown", self.plan)
        for url in (
            None,
            "http://example.invalid",
            "http://localhost.example.invalid",
            "http://localhost@evil.invalid",
            "http://user@127.0.0.1",
            "http://127.0.0.1:65536",
            "http://localhost:0",
            "http://localhost:/",
            "http://127.1",
            "http://127.0.0.1\\@evil.invalid",
            "http://[::1].invalid",
            "https://[::]",
            "file:///etc/hosts",
            "javascript:alert(1)",
            "http://0.0.0.0",
            "//localhost",
            "http://127.0.0.1\n:8000",
            "http://localhost/?token=abcdef",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                qa.run(self.s, self.tid, {**self.plan, "url": url})
        self.assertFalse(list(self.s.home.glob("qa-*")))

    def test_validate_all_steps_and_limits_before_opening_browser(self):
        fill = {"action": "fill", "selector": "#nama", "value": "Rani"}
        for fields in (
            {"steps": []},
            {"steps": [None]},
            {"steps": [fill] * 25},
            {"steps": "click"},
            {"steps": [{"action": ["fill"]}]},
            {"steps": [{"action": "evaluate", "js": "1"}]},
            {"steps": [fill, {"action": "click"}]},
            {"steps": [dict(fill, js="1")]},
            {"steps": [dict(fill, selector="css=button >> xpath=//p")]},
            {"steps": [dict(fill, value="x" * 1025)]},
            {"steps": [dict(fill, value="試" * 1024)] * 15},
            {"steps": [{"action": "screenshot", "path": "../test.png"}]},
            {"steps": [{"action": "screenshot"}] * 4},
            {"javascript": "alert(1)"},
            {"timeout_ms": 0},
            {"timeout_ms": 5001},
            {"timeout_ms": True},
            {"viewport": {"width": 320, "height": 99999}},
            {"viewport": {"width": 320}},
            {"viewport": ["bad"]},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                qa.run(self.s, self.tid, {**self.plan, **fields})
        self.assertFalse(list(self.s.home.glob("qa-*")))

    def test_cli_rejects_large_malformed_and_duplicate_json(self):
        for data in (b"\xff", b"[", b" " * 32769, b"[" * 2000, b'{"url":1,"url":2}'):
            with self.subTest(data=data[:10]), self.assertRaises(ValueError):
                self.command(data)

    def test_missing_playwright_is_local_failure(self):
        with patch.dict(sys.modules, {"playwright": None}):
            for url, origin in (
                ("http://localhost", "http://localhost:80"),
                ("https://[::1]/uji", "https://[::1]:443"),
            ):
                report = self.command(json.dumps(dict(self.plan, url=url)).encode())
                self.verify_report(report, "FAIL")
                self.assertEqual(report["origin"], origin)
                self.assertEqual(report["screenshots"], [])
                self.assertIn("Playwright", report["steps"][0]["actual"])


class Form(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.hits.append(self.path)
        if self.path in ("/redirect", "/other"):
            self.send_response(302)
            self.send_header("Location", "/" if self.path == "/redirect" else self.server.other)
            self.end_headers()
            return
        pages = {
            "/": """
                <form action="/save" method="post">
                  <input id="nama" name="nama" required>
                  <select name="role">
                    <option value="dev">Dev</option><option value="qa">QA</option>
                  </select>
                  <input type="checkbox" name="setuju" required>
                  <button>Simpan</button>
                </form>""",
            "/lebar": '<div style="width: 2100px">lebar</div>',
            "/asset": f'<img src="{self.server.other}">',
            "/socket": f'<script>new WebSocket("{self.server.other.replace("http:", "ws:")}")</script>',
            "/hasil": '<p id="hasil">Tersimpan</p>',
            "/cookie": f'<p id="cookie">{self.headers.get("Cookie", "Baru")}</p>',
        }
        self.send_response(200 if self.path in pages else 404)
        self.send_header("Content-Type", "text/html")
        if self.path == "/cookie":
            self.send_header("Set-Cookie", "pernah=ya; Path=/")
        self.end_headers()
        self.wfile.write(("<!doctype html>" + pages.get(self.path, "")).encode())

    def do_POST(self):
        self.server.hits.append(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(303)
        self.send_header("Location", "/hasil")
        self.end_headers()


class Browser(QaTask):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import BrowserContext, Error, sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright Python opsional tidak tersedia")
        if not hasattr(BrowserContext, "route_web_socket"):
            raise unittest.SkipTest("Playwright belum mendukung route_web_socket")
        with sync_playwright() as pw:
            for channel in (None, "chrome"):
                try:
                    pw.chromium.launch(channel=channel, timeout=10000).close()
                    return
                except Error as exc:
                    if (
                        "executable doesn't exist" not in str(exc).lower()
                        and "not found" not in str(exc).lower()
                    ):
                        raise
            raise unittest.SkipTest("Chromium dan Google Chrome lokal tidak tersedia")

    def server(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Form)
        server.other = ""
        server.hits = []
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        super().setUp()
        self.site = self.server()
        self.url = f"http://127.0.0.1:{self.site.server_port}"

    def test_local_form_and_private_evidence(self):
        plan = {
            "url": self.url + "/redirect",
            "viewport": {"width": 390, "height": 844},
            "steps": [
                {"action": "expect_visible", "selector": "#nama"},
                {"action": "fill", "selector": "#nama", "value": "Rani"},
                {"action": "select", "selector": "select", "value": "qa"},
                {"action": "check", "selector": 'input[name="setuju"]'},
                {"action": "expect_in_viewport", "selector": "button"},
                {"action": "screenshot"},
                {"action": "click", "selector": "button"},
                {"action": "expect_text", "selector": "#hasil", "text": " Tersimpan "},
            ],
        }
        report = self.command(json.dumps(plan).encode())
        self.verify_report(report, "PASS")
        self.assertIn(b"nama=Rani&role=qa&setuju=on", self.site.hits)
        self.assertIn("/hasil", self.site.hits)
        self.assertNotIn("Rani", json.dumps(report))
        self.assertEqual(len(report["screenshots"]), 2)
        self.assertEqual(report["steps"][-3]["actual"], "Tersimpan")
        self.assertEqual(report["steps"][-2]["action"], "layout")
        self.assertIn("390 px", report["steps"][-2]["actual"])
        self.assertFalse(report["blocked"])

    def test_new_context_per_run_on_localhost(self):
        plan = {
            "url": f"http://localhost:{self.site.server_port}/cookie",
            "steps": [{"action": "expect_text", "selector": "#cookie", "text": "Baru"}],
        }
        from ork import verify

        reports = [qa.run(self.s, self.tid, plan) for _ in range(2)]
        for report in reports:
            self.verify_report(report, "PASS")
        compared = verify.status(self.s, self.tid, [r["run_id"] for r in reports])["comparison"]
        self.assertEqual([r["counts"]["FAIL"] for r in compared], [0, 0])
        self.assertEqual(compared[0]["steps"][1]["actual"], "Baru")
        self.assertEqual(self.site.hits.count("/cookie"), 2)

    def test_failed_expectation_and_layout(self):
        paths = set()
        for path, step, actual in (
            (
                "/hasil",
                {"action": "expect_text", "selector": "#hasil", "text": "Gagal"},
                "Tersimpan",
            ),
            ("/lebar", {"action": "layout"}, "Lebar halaman"),
            ("/lebar", {"action": "expect_in_viewport", "selector": "div"}, "2100"),
            ("/", {"action": "click", "selector": "#hilang"}, "Batas waktu"),
        ):
            with self.subTest(path=path, step=step):
                report = qa.run(
                    self.s,
                    self.tid,
                    {
                        "url": self.url + path,
                        "steps": [step, {"action": "check", "selector": "body"}],
                        "timeout_ms": 600,
                    },
                )
                self.verify_report(report, "FAIL")
                self.assertEqual(report["steps"][1]["action"], step["action"])
                self.assertEqual(report["steps"][1]["state"], "FAIL")
                self.assertIn(actual, report["steps"][1]["actual"])
                if "text" in step:
                    self.assertEqual(report["steps"][1]["expected"], "Gagal")
                self.assertEqual(len(report["steps"]), 3)
                self.assertEqual(len(report["screenshots"]), 1)
                paths.add(report["report_path"])
        self.assertEqual(len(paths), 4)

    def test_off_origin_asset_redirect_and_websocket_never_arrive(self):
        other = self.server()
        self.site.other = f"http://127.0.0.1:{other.server_port}/keluar"
        for path in ("/asset", "/other", "/socket"):
            with self.subTest(path=path):
                report = qa.run(self.s, self.tid, dict(self.plan, url=self.url + path))
                self.verify_report(report, "FAIL")
                self.assertTrue(report["blocked"], report)
                self.assertEqual(report["steps"][-1]["action"], "network")
                self.assertIn(path, self.site.hits)
                self.assertEqual(other.hits, [])
