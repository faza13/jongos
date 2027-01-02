"""Run reviewed commands, browser checks and single-task repairs against disposable projects."""

import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from ork import catalog, changes, hc, jobs, mcp, qa, reviews, scheduler, testplan, verify, workflow
from ork.store import Store
from tests.test_store import Base

ROOT = Path(__file__).resolve().parents[1]
CASE = "Inbox sync requires a click, runs once while busy and always reloads locally"


def command(
    name="states",
    code="from pathlib import Path; assert Path('states.json').read_text()=='ok'",
    **kw,
):
    return {
        "id": name,
        "required": True,
        "expected": "Status sesuai kontrak",
        "argv": [sys.executable, "-c", code],
        **kw,
    }


def browser_rule(url):
    return {
        "id": "form.save",
        "required": True,
        "kind": "qa",
        "expected": "Tersimpan",
        "reason": "Pengiriman formulir",
        "allow_manual": True,
        "plan": {
            "url": url,
            "timeout_ms": 500,
            "steps": [
                {"action": "click", "selector": "button"},
                {"action": "expect_text", "selector": "#hasil", "text": "Tersimpan"},
            ],
        },
    }


class Verification(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.home.parent / "folder"
        self.folder.mkdir()
        (self.folder / "states.json").write_text("lama")
        self.s.register("folder", self.folder, no_git=True)

    def cli(self, *argv, code=0):
        p = subprocess.run(
            [sys.executable, "-B", str(ROOT / "bin/ork.py"), "--home", str(self.home), *argv],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p.returncode, code, p.stderr)
        return json.loads(p.stdout)

    def approve(self, *tools, project="folder", revision=0):
        return catalog.approve(
            self.s, project, {"project": project, "revision": revision, "tools": list(tools)}
        )

    def start(self, project="folder", paths=None, ack=True, **kw):
        self.t = self.task(
            "write", project=project, mode="write", paths=paths or ["states.json"], **kw
        )
        self.tid = self.t["id"]
        self.root = Path(self.t["checkout"])
        self.writer = jobs.Agent(self.s, self.s.reserve(self.tid, 1)["id"])
        if ack:
            self.writer.ack(1)
        return self.tid

    def report(self, outcome="PASS", *, gap=True):
        return self.writer.submit_report(
            "edit",
            outcome,
            "Diperiksa",
            self.t["base_sha"],
            [],
            [{"name": "unit", "result": "PASS"}],
            ["QA terlewat"] if gap else [],
            ["states.json"],
        )

    def test_preview_scope_revision_and_no_execution_from_data(self):
        self.approve(command(paths=["*.json"], jobs=["DEV"]), command("extra", required=False))
        view = self.cli("verify", "preview", "folder", "--path", "states.json")
        self.assertEqual(view, self.cli("verify", "preview", "folder", "--path", "states.json"))
        self.assertEqual([t["id"] for t in view["scenarios"]], ["extra", "states"])
        self.assertNotIn("argv", view["scenarios"][0])
        for selection in [["fake"], ["states", "states"]]:
            with self.assertRaises(ValueError):
                self.start(scenarios=selection)
        self.assertFalse((self.home / "checkouts").exists())
        selected = testplan.preview(self.s, "folder", "DEV", ["states.json"], [])
        self.assertEqual(selected["excluded"], ["extra"])
        self.assertEqual(selected["scenarios"][0]["id"], "states")
        self.assertTrue(testplan.preview(self.s, "folder", "DOCS", ["x.md"], [])["limitation"])
        with self.assertRaises(ValueError):
            testplan.approve(self.s, "folder", [command()])
        self.approve(command(), revision=1)
        with self.assertRaises(ValueError):
            self.start(plan_hash=view["hash"])
        tid = self.start()
        frozen = verify.plan(self.s, tid)
        self.approve(command("replacement"), revision=2)
        self.assertEqual(frozen, verify.plan(self.s, tid))
        for name in ["states", "replacement"]:
            with self.assertRaises(ValueError):
                verify.run(self.s, tid, name)

    def test_git_ack_isolation_steer_submission_dependency_review_and_apply(self):
        self.approve(
            command(
                code="from pathlib import Path; Path('output').touch(); assert Path('states.json').read_text()=='ok'; print('pass'+'word=very'+'private')"
            ),
            project="api",
        )
        tid = self.start("api", ack=False)
        worker = mcp.tools(self.s, self.writer.sid)
        with self.assertRaises(ValueError):
            worker["run_scenario"][1]("states")
        self.writer.ack(1)
        path = self.root / "states.json"
        path.write_text("ok")
        first = worker["run_scenario"][1]("states")
        self.assertEqual(first["state"], "PASS")
        self.assertNotIn("veryprivate", json.dumps(first))
        for root in [self.root, self.api]:
            self.assertFalse((root / "output").exists())
        self.writer.progress("uji", "siap")
        self.assertFalse(verify.status(self.s, tid)["blockers"])
        self.s.sql("UPDATE sessions SET brief_rev=2 WHERE id=?", (self.writer.sid,))
        self.assertIn("STALE", verify.status(self.s, tid)["blockers"][0])
        self.writer.ack(2)
        with self.assertRaises(ValueError):
            self.report()
        second = self.cli("verify", "run", tid, "states")
        self.assertEqual(second["revision"], 2)
        path.write_text("berubah")
        with self.assertRaises(ValueError):
            self.report()
        self.assertEqual(self.cli("verify", "run", tid, "states", code=2)["state"], "FAIL")
        path.write_text("ok")
        with self.assertRaises(ValueError):
            self.report()
        valid = verify.run(self.s, tid, "states")
        view = worker["verification_status"][1](compare=[first["run_id"], valid["run_id"]])
        self.assertEqual([r["state"] for r in view["comparison"]], ["STALE", "PASS"])
        self.report()
        self.task("later", project="api", depends_on=[tid])
        path.write_text("lain")
        with self.assertRaises(ValueError):
            jobs.review_dependency(self.s, tid, "edit", "ok")
        with self.assertRaises(ValueError):
            jobs.review(self.s, tid, "edit", "ok")
        path.write_text("ok")
        jobs.review_dependency(self.s, tid, "edit", "ok")
        jobs.review(self.s, tid, "edit", "ok")
        before = self.cli("diff", tid)
        self.assertTrue(before["can_apply"])
        artifact = Path(valid["report_path"])
        self.assertEqual(artifact.stat().st_mode & 0o777, 0o600)
        self.s.sql("UPDATE sessions SET active=0 WHERE id=?", (self.writer.sid,))
        self.assertFalse(verify.status(self.s, tid)["blockers"])
        artifact.write_text("{}")
        self.assertIn("STALE", self.cli("diff", tid)["violations"][0])
        with self.assertRaises(ValueError):
            changes.handle(
                self.s,
                type(
                    "Options",
                    (),
                    {
                        "id": tid,
                        "group": False,
                        "apply": before["fingerprint"],
                        "reject": None,
                        "restore": None,
                        "rollback": False,
                    },
                )(),
            )
        self.assertNotEqual((self.api / "states.json").read_text(), "ok")

    def test_real_inbox_case_missing_skipped_and_broken_assertion(self):
        shutil.copytree(ROOT / "herdr", self.folder / "herdr")
        (self.folder / "tests").mkdir()
        original = (ROOT / "tests/panel.mjs").read_text()
        filename = "tests/panel.mjs"
        (self.folder / filename).write_text(original)
        tools = []
        for name, case in (("inbox.manual-sync", CASE), ("missing", "No such Inbox")):
            tools.append(
                {
                    "id": name,
                    "required": True,
                    "simulation": True,
                    "expected": "Satu sinkronisasi",
                    "argv": [
                        "node",
                        "--test",
                        "--test-reporter=tap",
                        "--test-name-pattern=" + case,
                        filename,
                    ],
                    "case": case,
                }
            )
        self.approve(*tools)
        tid = self.start(paths=[filename])
        correct = verify.run(self.s, tid, "inbox.manual-sync")
        self.assertEqual(
            (correct["state"], correct["counts"]["PASS"], correct["mode"]),
            ("PASS", 1, "simulation"),
        )
        missing = verify.run(self.s, tid, "missing")
        self.assertEqual(
            (missing["exit_code"], missing["state"], missing["cause"]), (0, "FAIL", "missing")
        )
        (self.root / filename).write_text(original.replace("test('" + CASE, "test.skip('" + CASE))
        self.assertEqual(verify.run(self.s, tid, "inbox.manual-sync")["state"], "SKIP")
        (self.root / filename).write_text(
            original.replace(
                "assert.deepEqual(calls, [sync, read])",
                "assert.deepEqual(calls, [sync, sync, read])",
            )
        )
        broken = verify.run(self.s, tid, "inbox.manual-sync")
        self.assertEqual((broken["state"], broken["cause"]), ("FAIL", "behavior"))
        self.assertEqual((self.folder / filename).read_text(), original)

    def test_manual_and_missing_artifact(self):
        testplan.approve(
            self.s,
            "folder",
            [
                {
                    "id": "colors",
                    "required": True,
                    "kind": "manual",
                    "reason": "Desain",
                    "expected": "Biru",
                }
            ],
        )
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        with self.assertRaises(ValueError):
            self.report()
        self.cli("verify", "manual", tid, "colors", "PASS", "Biru")
        current = verify.status(self.s, tid)
        self.assertFalse(current["blockers"])
        self.assertEqual(current["runs"][0]["mode"], "manual")
        lead = self.lead_tools()
        self.assertEqual(self.ask_recheck(lead, tid)["status"], "not_required")
        Path(current["runs"][0]["report_path"]).unlink()
        self.assertEqual(self.ask_recheck(lead, tid)["status"], "open")
        with self.assertRaises(ValueError):
            self.report()
        self.report("ISSUES")

    def test_environment_cancel_timeout_and_content_change_while_running(self):
        self.approve(
            dict(command("unavailable"), argv=["./unknown-program"]),
            command("timeout", "import time; time.sleep(5)", timeout=1),
            command("slow", "import time; time.sleep(0.5)"),
        )
        tid = self.start()
        verify.allow(self.s, tid, 1)
        for scenario, state in (("unavailable", "ERROR"), ("timeout", "TIMEOUT")):
            result = verify.run(self.s, tid, scenario)
            self.assertEqual(result["state"], state)
            with self.assertRaises(ValueError):
                verify.heal(self.s, tid, result["run_id"], "Jangan ubah lingkungan")

        def slow():
            with closing(Store(self.home)) as db:
                return verify.run(db, tid, "slow")

        for cancel in (True, False):
            with ThreadPoolExecutor(1) as pool:
                pending = pool.submit(slow)
                for _ in range(100):
                    current = verify.status(self.s, tid)["runs"][0]
                    if current["state"] == "RUNNING":
                        break
                    time.sleep(0.01)
                self.assertEqual(current["state"], "RUNNING")
                with self.assertRaises(ValueError):
                    self.report()
                if cancel:
                    verify.cancel(self.s, current["run_id"])
                else:
                    (self.root / "states.json").write_text("ok")
                self.assertEqual(pending.result()["state"], "CANCELLED" if cancel else "STALE")
        self.assertFalse(list(self.home.glob("probe-*")))
        self.report("BLOCKED")

    def test_repair_preserves_review_and_prevents_double_delivery(self):
        self.approve(command(timeout=4))
        tid = self.start()
        reviews.enable(self.s, tid, self.s.task(tid)["revision"])
        bad = verify.run(self.s, tid, "states")
        args = (tid, bad["run_id"], "Nilai status masih lama")
        with self.assertRaises(ValueError):
            verify.heal(self.s, *args)
        verify.allow(self.s, tid, 1)
        with self.assertRaises(ValueError):
            verify.heal(self.s, tid, bad["run_id"], "")
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "periksa")
        self.assertEqual(
            mcp.tools(self.s, lead["id"])["heal_task"][1](
                task_id=tid, run_id=bad["run_id"], diagnosis=args[-1]
            )["remaining"],
            0,
        )
        with closing(Store(self.home)) as db, self.assertRaises(ValueError):
            verify.heal(db, *args)
        self.writer.ack(2)
        (self.root / "states.json").write_text("ok")
        repaired = verify.run(self.s, tid, "states")
        self.assertEqual(
            (repaired["state"], repaired["parent"], repaired["timeout"]), ("PASS", bad["run_id"], 4)
        )
        self.assertEqual(repaired["paths"], ["states.json"])
        self.assertEqual(repaired["plan_hash"], bad["plan_hash"])
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            self.report(gap=False)
        self.assertEqual(self.s.task(tid)["state"], "review")
        peer = reviews.status(self.s, tid)["rounds"][0]["review_attempt_id"]
        inspector = mcp.tools(self.s, peer)
        with self.assertRaises(ValueError):
            inspector["run_scenario"][1]("states")
        inspector["ack"][1](1)
        self.assertEqual(inspector["verification_status"][1]()["task_id"], tid)
        repeat = inspector["run_scenario"][1]("states")
        self.assertEqual((repeat["state"], repeat["reviewer_attempt_id"]), ("PASS", peer))
        review_id = self.s.binding(peer)["task_id"]
        self.assertEqual(self.ask_recheck(inspector, review_id)["status"], "not_required")
        with self.assertRaises(ValueError):
            jobs.review(self.s, tid, "edit", "ok")
        self.assertEqual((self.folder / "states.json").read_text(), "lama")

    def test_repeated_behavior_failure_and_stale_diagnosis_stop(self):
        self.approve(command())
        tid = self.start()
        verify.allow(self.s, tid, 1)
        first = verify.run(self.s, tid, "states")
        path = self.root / "states.json"
        path.write_text("berubah")
        with self.assertRaises(ValueError):
            verify.heal(self.s, tid, first["run_id"], "Perbaiki nilai status")
        second = verify.run(self.s, tid, "states")
        verify.heal(self.s, tid, second["run_id"], "Perbaiki nilai status")
        self.writer.ack(2)
        again = verify.run(self.s, tid, "states")
        self.assertEqual(again["state"], "FAIL")
        with self.assertRaises(ValueError):
            verify.heal(self.s, tid, again["run_id"], "Perbaiki nilai status")
        self.assertEqual(verify.status(self.s, tid)["repairs"]["remaining"], 0)
        with self.assertRaises(ValueError):
            self.report()

    def test_qa_workflow_rejects_indirect_cycle_other_project_and_click_only(self):
        rule = browser_rule("http://127.0.0.1:9898/")
        click_only = {**rule, "plan": dict(rule["plan"], steps=rule["plan"]["steps"][:1])}
        with self.assertRaises(ValueError):
            testplan.approve(self.s, "folder", [click_only])
        testplan.approve(self.s, "folder", [rule])
        draft = {
            "request_id": "R1",
            "test_plan": "Uji penyimpanan",
            "stages": [
                {
                    "id": "writer",
                    "project": "folder",
                    "job": "FE",
                    "brief": "Edit",
                    "paths": ["states.json"],
                    "depends_on": [],
                },
                {
                    "id": "reader",
                    "project": "folder",
                    "job": "DEV",
                    "brief": "Baca",
                    "depends_on": ["writer"],
                },
                {
                    "id": "qa",
                    "project": "folder",
                    "job": "QA",
                    "brief": "Tes",
                    "qa_for": "writer",
                    "depends_on": ["writer"],
                },
            ],
        }
        raw = json.dumps(draft)
        view = self.cli("workflow", "preview", "--draft-json", raw)
        self.assertEqual(view["stages"][0]["verification"]["scenarios"][0]["id"], "form.save")
        for bad in [
            {"depends_on": ["writer", "reader"]},
            {"project": "ui"},
            {"paths": ["test"]},
            {"job": "DEV"},
        ]:
            invalid = json.loads(raw)
            invalid["stages"][2].update(bad)
            with self.assertRaises(ValueError):
                workflow.preview(self.s, invalid)
        tasks = self.cli("workflow", "create", "--draft-json", raw)["stages"]
        owner, reader, peer = [t["task_id"] for t in tasks]
        writer = jobs.Agent(self.s, self.s.reserve(owner, 1)["id"])
        writer.ack(1)
        with self.assertRaises(ValueError):
            self.s.reserve(peer, 1)
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            scheduler.schedule(self.s, peer, 1)
            scheduler.schedule(self.s, reader, 1)
            mcp.tools(self.s, writer.sid)["ready_for_qa"][1]()
        self.assertEqual(self.s.task(peer)["state"], "starting")
        self.assertEqual(self.s.task(reader)["state"], "queued")

    def test_unplanned_qa_failure_cannot_hide_behind_declared_pass(self):
        tid = self.start()
        with patch("ork.browser.preflight"), patch.dict(sys.modules, {"playwright": None}):
            check = qa.run(self.s, tid, browser_rule("http://127.0.0.1:8000/")["plan"])
        self.assertEqual(check["state"], "FAIL")
        with self.assertRaises(ValueError):
            self.report()
        self.report("BLOCKED")

    def test_required_qa_cannot_be_cancelled_alone(self):
        testplan.approve(self.s, "folder", [browser_rule("http://127.0.0.1:8000/")])
        tid = self.task("writer", project="folder", mode="write", paths=["states.json"])["id"]
        qa = self.task("qa", project="folder", job="QA", depends_on=[tid], qa_for=tid)
        for state in ("queued", "running"):
            self.assertEqual(self.s.task(tid)["state"], state)
            with self.assertRaisesRegex(ValueError, "QA wajib"):
                jobs.cancel(self.s, qa["id"], qa["revision"])
            self.assertEqual(self.s.task(qa["id"]), qa)
            if state == "queued":
                jobs.Agent(self.s, self.s.reserve(tid, 1)["id"]).ack(1)
        verify.ready(self.s, tid)
        self.assertEqual(testplan.qa_worker(self.s, tid)["qa_id"], qa["id"])
        jobs.cancel(self.s, tid, self.s.task(tid)["revision"])
        self.assertEqual(jobs.cancel(self.s, qa["id"], qa["revision"])["state"], "cancelled")

    def test_retry_only_never_started_cancelled_required_qa(self):
        testplan.approve(self.s, "folder", [browser_rule("http://127.0.0.1:8000/")])
        tid = self.task("writer", project="folder", mode="write", paths=["states.json"])["id"]
        qa = self.task("qa", project="folder", job="QA", depends_on=[tid], qa_for=tid)["id"]
        self.s.change(qa, "cancelled", "Data sebelum perbaikan")
        jobs.Agent(self.s, self.s.reserve(tid, 1)["id"]).ack(1)
        with self.assertRaises(ValueError):
            hc.retry_read(self.s, qa, 1)
        self.assertEqual(hc.retry_read(self.s, qa, 2)["state"], "queued")
        verify.ready(self.s, tid)
        self.assertEqual(
            verify.status(self.s, tid)["criteria"][0]["retry"], f"ork verify run {qa} form.save"
        )
        session = self.s.reserve(qa, 3)
        self.s.change(qa, "cancelled", "QA pernah berjalan")
        hc.retire(self.s, session)
        with self.assertRaises(ValueError):
            hc.retry_read(self.s, qa, self.s.task(qa)["revision"])

    def test_real_browser_qa_binding_build_and_result(self):
        try:
            from playwright.sync_api import BrowserContext

            if not hasattr(BrowserContext, "route_web_socket"):
                self.skipTest("Playwright belum mendukung WebSocket.")
        except ImportError:
            self.skipTest("Playwright tidak tersedia")

        class Form(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == "/save":
                    self.send_response(self.server.api_status)
                    self.send_header("X-Ork-Build", self.server.api_build)
                    self.end_headers()
                    self.wfile.write(self.server.message.encode())
                    return
                self.send_response(200)
                self.send_header("X-Ork-Build", self.server.build)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"""<button onclick="fetch('/save').then(r=>r.text()).then(t=>document.querySelector('p').textContent=t)">Simpan</button><p id="hasil"></p>"""
                )

        server = ThreadingHTTPServer(("127.0.0.1", 0), Form)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        rule = browser_rule(f"http://127.0.0.1:{server.server_port}/")
        testplan.approve(self.s, "folder", [rule])
        self.t = self.task("writer", project="folder", mode="write", paths=["states.json"])
        self.tid = tid = self.t["id"]
        peer = self.task("qa", project="folder", job="QA", depends_on=[tid], qa_for=tid)
        reader = self.task("later", project="folder", depends_on=[tid])
        self.writer = jobs.Agent(self.s, self.s.reserve(tid, 1)["id"])
        self.writer.ack(1)
        (Path(self.t["checkout"]) / "states.json").write_text("ok")
        info = verify.ready(self.s, tid)
        with self.assertRaisesRegex(ValueError, "QA wajib"):
            jobs.cancel(self.s, peer["id"], 1)
        aid = self.s.reserve(peer["id"], 1)["id"]
        agent = mcp.tools(self.s, aid)
        ref = agent["assignment"][1]()["dependency_results"][0]
        self.assertTrue(ref["read_only"])
        self.assertNotEqual(ref["checkout"], self.t["checkout"])
        with self.assertRaises(ValueError):
            self.s.reserve(reader["id"], 1)
        check = agent["run_scenario"][1]
        with self.assertRaises(ValueError):
            check("form.save")
        agent["ack"][1](1)
        server.message = "Tersimpan"
        server.build = "0" * 64
        server.api_build = "1" * 64
        server.api_status = 422
        self.assertEqual(check("form.save")["state"], "ERROR")
        server.build = info["content_hash"]
        self.assertEqual(check("form.save")["state"], "ERROR")
        server.api_build = server.build
        server.api_status = 200
        server.message = "Belum tersimpan"
        fail = check("form.save")
        self.assertEqual((fail["state"], fail["actual"]), ("FAIL", "Belum tersimpan"))
        self.assertTrue(Path(fail["screenshots"][0]).read_bytes().startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            verify.manual(self.s, tid, "form.save", "PASS", "Sesuai")
        verify.manual(self.s, tid, "form.save", "PASS", "Sesuai", "Browser lain")
        with self.assertRaises(ValueError):
            self.report()
        server.message = "Tersimpan"
        good = check("form.save")
        self.assertEqual(
            (good["state"], good["actual"], good["qa_attempt_id"]), ("PASS", "Tersimpan", aid)
        )
        self.assertEqual(good["task_id"], tid)
        self.assertEqual(self.ask_recheck(agent, peer["id"])["status"], "not_required")
        self.assertEqual(self.s.task(peer["id"])["state"], "running")
        self.report()
        jobs.review_dependency(self.s, tid, "edit", "Sesuai")
        self.s.reserve(reader["id"], 1)
        Path(good["screenshots"][0]).unlink()
        with self.assertRaises(ValueError):
            jobs.review(self.s, tid, "edit", "Sesuai")

    def test_unmeasured_report_still_pins_file_bytes(self):
        tid = self.start()
        path = self.root / "states.json"
        path.write_text("dilaporkan")
        self.report()
        path.write_text("berubah")
        with self.assertRaises(ValueError):
            jobs.review(self.s, tid, "edit", "teliti")
        self.assertEqual(self.s.task(tid)["state"], "review")

    def test_two_qa_pairs_keep_last_slot_and_separate_evidence(self):
        from ork import limits
        from ork.store import CapacityFull

        limits.configure(self.s, {"max_workers": 2})
        testplan.approve(self.s, "folder", [browser_rule("http://localhost:8500")])
        writers = []
        for name in ("A", "B"):
            t = self.s.create(name, "folder", "edit", "Edit", mode="write", paths=[name])
            self.s.create(
                name, "folder", "qa", "Tes", job="QA", depends_on=[t["id"]], qa_for=t["id"]
            )
            writers.append(t["id"])
        self.s.reserve(writers[0], 1)
        with self.assertRaises(CapacityFull):
            self.s.reserve(writers[1], 1)
        self.assertEqual(self.s.task(writers[1])["state"], "queued")

    def test_handoff_cannot_inherit_automatic_pass(self):
        from ork import handoff

        self.approve(command())
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        first = verify.run(self.s, tid, "states")
        self.assertEqual(first["state"], "PASS")
        self.report("BLOCKED")
        hc.retire(self.s, self.s.binding(self.writer.sid))
        preview = handoff.preview(self.s, tid, "Ulangi tes.")
        handoff.reserve(self.s, tid, "Ulangi tes.", preview["fingerprint"])
        replacement = self.s.task(tid)["attempt_id"]
        self.assertNotEqual(replacement, self.writer.sid)
        self.writer = jobs.Agent(self.s, replacement)
        self.writer.ack(1)
        self.assertEqual(verify.status(self.s, tid)["runs"][0]["state"], "STALE")
        with self.assertRaises(ValueError):
            self.writer.submit_report(
                "next",
                "PASS",
                "OK",
                self.t["base_sha"],
                [],
                [{"name": "test", "result": "PASS"}],
                [],
                ["states.json"],
            )
        self.assertEqual(verify.run(self.s, tid, "states")["state"], "PASS")

    def test_reviewer_can_retry_and_report_issues_after_failed_replay(self):
        switch = self.home.parent / "test_service"
        switch.write_text("up")
        self.approve(
            command(
                code=f"from pathlib import Path; assert Path({str(switch)!r}).read_text() == 'up'"
            )
        )
        tid = self.start()
        reviews.enable(self.s, tid, self.s.task(tid)["revision"])
        (self.root / "states.json").write_text("ok")
        self.assertEqual(verify.run(self.s, tid, "states")["state"], "PASS")
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            self.report()
        peer = reviews.status(self.s, tid)["rounds"][0]["review_attempt_id"]
        reviewer = jobs.Agent(self.s, peer)
        reviewer.ack(1)
        replay = mcp.tools(self.s, peer)["run_scenario"][1]
        switch.write_text("down")
        self.assertEqual(replay("states")["state"], "FAIL")
        assignment = reviewer.assignment()
        self.assertEqual(assignment["code_review"]["task_id"], tid)
        with self.assertRaises(ValueError):
            reviewer.submit_report(
                "false-pass",
                "PASS",
                "OK",
                assignment["base_sha"],
                [],
                [{"name": "unit", "result": "PASS"}],
                [],
                [],
            )
        switch.write_text("up")
        self.assertEqual(replay("states")["state"], "PASS")
        switch.write_text("down")
        self.assertEqual(replay("states")["state"], "FAIL")
        reviewer.submit_report(
            "issues",
            "ISSUES",
            "Gagal",
            assignment["base_sha"],
            [{"path": "states.json", "line": 1, "finding": "Status layanan salah"}],
            [{"name": "unit", "result": "FAIL"}],
            [],
            [],
        )
        self.assertEqual(self.s.task(tid)["state"], "running")
        self.assertTrue(self.writer.assignment()["code_review"]["findings"])

    def test_dead_executor_can_be_cancelled_before_retry(self):
        self.approve(command())
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        crashed = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                """
from ork import verify
from ork.store import Store
import sys, os
verify.probes.execute=lambda *args: os._exit(42)
verify.run(Store(sys.argv[1]), sys.argv[2], "states")
""",
                str(self.home),
                tid,
            ],
            check=False,
            cwd=ROOT,
        )
        self.assertEqual(crashed.returncode, 42)
        active = verify.status(self.s, tid)["runs"][0]
        self.assertEqual(active["state"], "RUNNING")
        verify.cancel(self.s, active["run_id"])
        self.assertEqual(verify.status(self.s, tid)["runs"][0]["state"], "CANCELLED")
        self.assertEqual(verify.run(self.s, tid, "states")["state"], "PASS")

    def test_unittest_skipped_and_empty_suite_are_not_success(self):
        target = "test_demo.Example.test_save"
        argv = [sys.executable, "-B", "-m", "unittest", "-v"]
        (self.folder / "test_demo.py").write_text(
            "import unittest\nclass Example(unittest.TestCase):\n @unittest.skip('Missing')\n def test_save(self): pass\n"
        )
        self.approve(
            dict(command("skipped"), argv=[*argv, target], case=target),
            dict(command("none"), argv=[*argv, "-k", "does_not_exist", "test_demo"]),
        )
        tid = self.start()
        self.assertEqual(verify.run(self.s, tid, "skipped")["state"], "SKIP")
        self.assertEqual(verify.run(self.s, tid, "none")["state"], "FAIL")
        with self.assertRaises(ValueError):
            self.report()
        self.assertEqual(self.ask_recheck(self.lead_tools(), tid)["status"], "open")

    def lead_tools(self):
        with patch.object(hc, "launch", side_effect=lambda s, a: a):
            return mcp.tools(self.s, hc.start(self.s, self.home, "")["id"])

    def ask_recheck(self, tools, tid):
        spec, ask = tools["request_decision"]
        self.assertIn("qa_recheck_task_id", spec["inputSchema"]["properties"])
        return ask(
            qa_recheck_task_id=tid,
            context="Laporan pengujian sudah tersedia.",
            question="Perlukah mengulang pemeriksaan tugas ini?",
            options=[
                {"label": "Ulangi", "explanation": "Uji lagi.", "example": "Ada laporan baru."},
                {"label": "Tunda", "explanation": "Tunggu.", "example": "Laporan tetap sama."},
            ],
            recommendation="1",
            recommendation_reason="Periksa konsistensi hasil.",
            impact="Pengujian ulang perlu waktu.",
        )

    def test_complete_checks_skip_only_qa_confirmation_for_worker_and_claudia(self):
        from tests.test_inbox import DECISION

        lead = self.lead_tools()
        self.approve(command(), command("extra", required=False))
        tid = self.start()
        worker = mcp.tools(self.s, self.writer.sid)
        (self.root / "states.json").write_text("ok")
        for scenario in ("states", "extra"):
            self.assertEqual(verify.run(self.s, tid, scenario)["state"], "PASS")
        with self.assertRaises(ValueError):
            self.ask_recheck(worker, self.task("other")["id"])
        revision = self.s.revision()
        self.assertEqual(self.ask_recheck(worker, tid)["status"], "not_required")
        self.assertEqual(self.s.revision(), revision)
        self.assertEqual(self.writer.assignment()["state"], "running")
        self.report(gap=False)
        self.assertEqual(self.ask_recheck(lead, tid)["status"], "not_required")
        request = self.s.task(tid)["request_id"]
        self.assertEqual(lead["request_metrics"][1](request_id=request)["inbox"]["total"], 0)
        self.assertFalse(self.s.rows("SELECT * FROM decisions"))
        self.assertEqual(self.s.task(tid)["state"], "review")
        self.assertEqual(lead["request_decision"][1](**DECISION)["status"], "open")
        jobs.review(self.s, tid, "edit", "Sesuai")
        self.assertEqual((self.folder / "states.json").read_text(), "lama")

    def test_claudia_retries_only_match_the_same_qa_target(self):
        lead = self.lead_tools()
        first, second = (self.task(key)["id"] for key in ("a", "b"))
        question = self.ask_recheck(lead, first)
        self.assertEqual(question, self.ask_recheck(lead, first))
        self.assertNotEqual(question, self.ask_recheck(lead, second))
        thread = lead["decision_thread"][1](decision_id=question["id"])
        self.assertEqual(thread["qa_recheck_task_id"], first)
        self.assertIsNone(thread["task_id"])
        self.approve(command())
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        verify.run(self.s, tid, "states")
        self.assertEqual(self.ask_recheck(lead, tid)["status"], "not_required")

    def test_qa_recheck_keeps_inbox_for_unmeasured_or_incomplete_results(self):
        tid = self.start()
        worker = mcp.tools(self.s, self.writer.sid)
        self.assertEqual(self.ask_recheck(worker, tid)["status"], "open")
        self.assertEqual(self.writer.assignment()["state"], "needs_decision")

    def test_qa_recheck_does_not_treat_empty_blockers_as_all_passed(self):
        self.approve(command(), command("extra", required=False))
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        verify.run(self.s, tid, "states")
        self.assertFalse(verify.status(self.s, tid)["blockers"])
        self.assertEqual(self.ask_recheck(self.lead_tools(), tid)["status"], "open")

    def test_qa_recheck_does_not_ignore_stale_results(self):
        self.approve(command())
        tid = self.start()
        path = self.root / "states.json"
        path.write_text("ok")
        verify.run(self.s, tid, "states")
        path.write_text("berubah")
        self.assertEqual(self.ask_recheck(self.lead_tools(), tid)["status"], "open")

    def test_qa_recheck_does_not_ignore_report_gaps(self):
        self.approve(command())
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        verify.run(self.s, tid, "states")
        self.report()  # Checks passed, but the writer reported a QA gap.
        self.assertEqual(self.ask_recheck(self.lead_tools(), tid)["status"], "open")

    def test_simulated_pass_is_not_direct_qa_evidence(self):
        self.approve(command(simulation=True))
        tid = self.start()
        (self.root / "states.json").write_text("ok")
        self.assertEqual(verify.run(self.s, tid, "states")["state"], "PASS")
        self.assertEqual(self.ask_recheck(self.lead_tools(), tid)["status"], "open")
