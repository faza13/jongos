import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

from ork import catalog, jobs, preflight, testplan, timeline, verify
from tests.test_store import Base

PYTHON = [sys.executable, "-B"]
SERVER = """
import http.server,os,urllib.parse,pathlib
class Handler(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200)
        self.send_header('X-Ork-Build',os.environ['ORK_QA_BUILD'])
        self.end_headers()
    def do_GET(self):
        flag=pathlib.Path('.cold')
        if not flag.exists():
            flag.touch()
            os._exit(75)
        self.do_HEAD()
http.server.HTTPServer(('127.0.0.1',urllib.parse.urlsplit(os.environ['ORK_QA_ORIGIN']).port),Handler).serve_forever()
"""
CLIENT = """
import os,sys,urllib.request,http.client,time
try:
    with urllib.request.urlopen(os.environ['ORK_QA_ORIGIN'],timeout=2) as r: assert r.status==200
except http.client.RemoteDisconnected:
    time.sleep(.1)
    sys.exit(75)
"""


class Preflight(Base):
    def setUp(self):
        super().setUp()
        self.app = self.home.parent / "shop"
        self.app.mkdir()
        self.s.register("shop", self.app, no_git=True)
        (self.app / "price.py").write_text("amount=7")
        (self.app / "check.py").write_text("from price import amount\nassert amount==7")
        self.tool = {
            "id": "price",
            "required": True,
            "expected": "Harga sesuai",
            "argv": PYTHON + ["check.py"],
        }

    def start(self, tools=None, paths=None):
        catalog.approve(
            self.s,
            "shop",
            {
                "project": "shop",
                "revision": 0,
                "tools": tools if tools is not None else [self.tool],
            },
        )
        task = self.task(project="shop", mode="write", paths=paths or ["price.py"])
        self.tid = task["id"]
        session = self.s.reserve(self.tid, 1)
        self.root = Path(session["root"])
        self.worker = jobs.Agent(self.s, session["id"])
        return self.worker

    def baseline(self):
        return self.worker.ack(1)["preflight"]["scenarios"]["price"]

    def test_baseline_not_evidence_and_ack_idempotent(self):
        self.start()
        first = self.baseline()
        self.assertEqual(first["state"], "PASS")
        self.assertEqual(verify.status(self.s, self.tid)["runs"], [])
        (self.root / "price.py").write_text("amount=8")
        self.assertEqual(self.baseline(), first)
        result = verify.run(self.s, self.tid, "price")
        self.assertEqual((result["state"], result["baseline_comparison"]), ("FAIL", "regression"))
        self.assertTrue(verify.status(self.s, self.tid)["blockers"])
        self.assertEqual(
            [
                e["detail"]["scenarios"]["price"]
                for e in timeline.read(self.s, "R1")
                if e["kind"] == "preflight"
            ],
            [first],
        )

    def test_new_failure_is_not_an_old_failure(self):
        (self.app / "test_price.py").write_text(
            "import unittest,price\nclass Price(unittest.TestCase):\n def test_low(self): self.assertGreater(price.amount,7)\n def test_high(self): self.assertLess(price.amount,9)"
        )
        self.tool["argv"] = PYTHON + ["-m", "unittest", "-v"]
        self.start()
        self.assertEqual(self.baseline()["state"], "FAIL")
        for value, state, comparison in [
            (6, "FAIL", "preexisting"),
            (9, "FAIL", "regression"),
            (8, "PASS", "fixed"),
        ]:
            (self.root / "price.py").write_text(f"amount={value}")
            result = verify.run(self.s, self.tid, "price")
            self.assertEqual((result["state"], result["baseline_comparison"]), (state, comparison))

    def test_manifest_only_never_executes_unapproved_candidates(self):
        (self.app / "package.json").write_text('{"scripts":{"test":"exit 1"}}')
        with patch("ork.probe_files.command") as run:
            result = self.start(
                [
                    dict(self.tool, preflight=False),
                    dict(self.tool, id="optional", required=False),
                    dict(self.tool, id="demo", simulation=True),
                ]
            ).ack(1)
            self.assertEqual(result["preflight"]["state"], "unmeasured")
            self.assertIn("node", result["preflight"]["runtimes"])
            run.assert_not_called()
        self.assertEqual(verify.run(self.s, self.tid, "price")["state"], "PASS")

    def test_stale_tool_and_already_edited_checkout(self):
        self.start()
        (self.root / "price.py").write_text("amount=9")
        with patch("ork.probe_files.command") as run:
            self.assertEqual(self.worker.ack(1)["preflight"]["state"], "unmeasured")
            run.assert_not_called()

    def test_revocation_blocks_preparation(self):
        self.tool["preflight"] = {"requires": ["dep"], "prepare": PYTHON + ["check.py"]}
        self.start()
        catalog.approve(self.s, "shop", {"project": "shop", "revision": 1, "tools": []})
        with patch("ork.probe_files.command") as run:
            self.assertEqual(self.baseline()["state"], "ERROR")
            run.assert_not_called()

    def test_invalid_policy(self):
        for cfg in (
            True,
            None,
            {"server": {}},
            {"server": {"argv": ["x"], "port": True}},
            {"prepare": ["x"]},
            {"requires": ["../x"]},
            {"config": ["/tmp/x"]},
            {"sqlite": ".git/CONFIG"},
            {"server": {"argv": ["x"], "host": "example.com"}},
            {"sqlite": "local", "prepare": []},
            {"config": ["./a"]},
        ):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                catalog._validate(dict(self.tool, preflight=cfg))
        for option in ({"simulation": True}, {"integration": True}, {"required": False}):
            with self.assertRaises(ValueError):
                catalog._validate(dict(self.tool, preflight={}, **option))

    def test_prepare_once_per_copy_and_invalidate_on_config_drift(self):
        (self.app / "config.json").write_text("{}")
        (self.app / "prepare.py").write_text(
            "import sqlite3,pathlib\nsqlite3.connect('sample.db').execute('create table data(id int)')\npathlib.Path('dep').touch(exist_ok=False)"
        )
        self.tool["preflight"] = {
            "requires": ["dep"],
            "config": ["config.json"],
            "sqlite": "sample.db",
            "prepare": PYTHON + ["prepare.py"],
        }
        self.start(paths=["config.json", "price.py"])
        self.assertNotIn("prepare.py", json.dumps(testplan.public(testplan.plan(self.s, self.tid))))
        first = self.baseline()
        self.assertEqual(first["state"], "PASS", first)
        self.assertEqual(first["environment"]["actions"], ["prepare"])
        self.assertEqual(
            verify.run(self.s, self.tid, "price")["environment"]["knowledge"], "matched"
        )
        (self.root / "config.json").write_text('{"v":2}')
        result = verify.run(self.s, self.tid, "price")
        self.assertEqual(result["environment"]["knowledge"], "invalidated")
        self.assertEqual(result["baseline_comparison"], "unmeasured")
        for root in (self.app, self.root):
            self.assertFalse((root / "sample.db").exists())
            self.assertFalse((root / "dep").exists())

    def test_bad_database_is_never_rebuilt(self):
        (self.app / "bad.db").write_bytes(b"x" * 150)
        self.tool["preflight"] = {"sqlite": "bad.db", "prepare": PYTHON + ["check.py"]}
        self.start()
        with patch("ork.probe_files.command") as run:
            self.assertEqual(self.baseline()["state"], "ERROR")
            run.assert_not_called()

    def test_prepare_cannot_replace_input(self):
        (self.app / "prepare.py").write_text(
            "from pathlib import Path\nPath('check.py').write_text('pass')\nPath('dep').touch()"
        )
        self.tool["preflight"] = {"requires": ["dep"], "prepare": PYTHON + ["prepare.py"]}
        self.start()
        self.assertEqual(self.baseline()["state"], "ERROR")
        self.assertEqual(verify.run(self.s, self.tid, "price")["state"], "ERROR")
        self.assertIn("assert", (self.root / "check.py").read_text())

    def server(self, port):
        (self.app / "server.py").write_text(SERVER)
        (self.app / "check.py").write_text(CLIENT)
        self.tool["preflight"] = {
            "server": {"argv": PYTHON + ["server.py"], "port": port, "timeout": 3}
        }

    def test_occupied_port_dead_server_and_cached_strategy(self):
        with socket.socket() as guard:
            guard.bind(("127.0.0.1", 0))
            guard.listen()
            self.server(guard.getsockname()[1])
            self.start()
            first = self.baseline()
            self.assertEqual(first["state"], "PASS", first)
            self.assertEqual(
                first["environment"]["actions"], ["port_busy", "restart_after_exit_75"]
            )
            self.assertEqual([a["exit_code"] for a in first["environment"]["attempts"]], [75, 0])
            second = verify.run(self.s, self.tid, "price")
            self.assertEqual(
                second["environment"]["actions"], ["reuse_dynamic_port", "restart_after_exit_75"]
            )
            self.assertEqual(second["baseline_comparison"], "stable")
            with socket.create_connection(guard.getsockname(), timeout=2):
                pass

    def test_no_retry_on_assertion_or_live_server(self):
        self.server(40919)
        (self.app / "check.py").write_text(
            CLIENT.replace("sys.exit(75)", "raise AssertionError('bug')")
        )
        (self.app / "other.py").write_text("raise SystemExit(75)")
        self.start([self.tool, dict(self.tool, id="other", argv=PYTHON + ["other.py"])])
        results = self.worker.ack(1)["preflight"]["scenarios"]
        for row in results.values():
            self.assertEqual(row["state"], "FAIL", row)
            self.assertEqual(len(row["environment"]["attempts"]), 1)

    def test_dead_twice_is_bounded(self):
        self.server(40919)
        (self.app / "server.py").write_text(SERVER.replace("if not flag.exists():", "if True:"))
        self.start()
        result = self.baseline()
        self.assertEqual(result["state"], "FAIL")
        self.assertEqual(len(result["environment"]["attempts"]), 2)
        self.assertEqual(preflight.classify(result, {"state": "FAIL"}), "unresolved")

    def test_invalid_config_or_missing_program_does_not_start_prepare(self):
        (self.app / "config.json").write_text('{"bad":')
        self.tool["preflight"] = {
            "config": ["config.json"],
            "requires": ["dep"],
            "prepare": PYTHON + ["check.py"],
        }
        self.start(
            [
                self.tool,
                dict(
                    self.tool,
                    id="runtime",
                    argv=["./missing"],
                    preflight={"requires": ["dep"], "prepare": PYTHON + ["check.py"]},
                ),
            ]
        )
        with patch("ork.probe_files.command") as run:
            result = self.worker.ack(1)["preflight"]
            self.assertEqual(result["state"], "unmeasured")
            self.assertIn("konfigurasi", result["scenarios"]["price"]["actual"])
            self.assertFalse(result["scenarios"]["runtime"]["environment"]["programs"]["test"])
            run.assert_not_called()

    def test_git_baseline_uses_clean_tree_and_no_git_metadata(self):
        tool = dict(
            self.tool,
            argv=PYTHON
            + [
                "-c",
                "from pathlib import Path; assert not Path('.git').exists() and Path('states.json').is_file()",
            ],
        )
        catalog.approve(self.s, "api", {"project": "api", "revision": 0, "tools": [tool]})
        task = self.task(project="api", mode="write", paths=["states.json"])
        session = self.s.reserve(task["id"], 1)
        result = jobs.Agent(self.s, session["id"]).ack(1)["preflight"]
        self.assertEqual(result["scenarios"]["price"]["state"], "PASS", result)
        self.assertEqual(verify.run(self.s, task["id"], "price")["baseline_comparison"], "stable")

    def test_no_retry_if_prepared_data_changes(self):
        self.server(40919)
        (self.app / "server.py").write_text(
            SERVER.replace("flag.touch()", "flag.touch();pathlib.Path('dep').write_text('changed')")
        )
        self.tool["preflight"].update(
            requires=["dep"],
            prepare=PYTHON + ["-c", "from pathlib import Path;Path('dep').touch()"],
        )
        self.start()
        result = self.baseline()
        self.assertEqual(result["state"], "ERROR", result)
        self.assertEqual(len(result["environment"]["attempts"]), 1)

    def test_wrong_build_never_runs_client_or_restarts(self):
        self.server(40919)
        self.tool["preflight"]["server"]["timeout"] = 1
        (self.app / "server.py").write_text(
            SERVER.replace("os.environ['ORK_QA_BUILD']", "'different'")
        )
        self.start()
        with patch("ork.probe_files.command") as run:
            result = self.baseline()
            self.assertEqual(result["state"], "ERROR")
            self.assertIn("X-Ork-Build", result["actual"])
            self.assertEqual(result["environment"]["attempts"], [])
            run.assert_not_called()

    def test_next_task_reuses_hint_but_runs_fresh_baseline(self):
        with socket.socket() as guard:
            guard.bind(("127.0.0.1", 0))
            guard.listen()
            self.server(guard.getsockname()[1])
            (self.app / "check.py").write_text("from price import amount\nassert amount==7")
            self.start()
            first = self.baseline()
            task = self.task(key="second", project="shop", mode="write", paths=["other.py"])
            actor = self.s.reserve(task["id"], 1)
            other = jobs.Agent(self.s, actor["id"]).ack(1)["preflight"]["scenarios"]["price"]
            self.assertEqual(first["environment"]["actions"], ["port_busy"])
            self.assertEqual(other["environment"]["actions"], ["reuse_dynamic_port"])
            self.assertEqual(other["environment"]["attempts"][0]["state"], "PASS")

    def test_read_ack_never_probes_the_project(self):
        catalog.approve(self.s, "shop", {"project": "shop", "revision": 0, "tools": [self.tool]})
        task = self.task(project="shop", mode="read")
        actor = self.s.reserve(task["id"], 1)
        with patch("ork.probe_files.command") as run:
            self.assertEqual(jobs.Agent(self.s, actor["id"]).ack(1), {"ack": 1})
            self.assertIsNone(preflight.read(self.s, task["id"]))
            run.assert_not_called()
