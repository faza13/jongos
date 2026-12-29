import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ork import dashboard, hc, jobs, mcp, models, reviews, tracker
from tests.test_store import Base


def usage_record(model, thread, timestamp="2026-01-02T03:04:05Z"):
    return (
        json.dumps(
            {
                "type": "token_usage_record",
                "timestamp": timestamp,
                "payload": {
                    "model": model,
                    "thread_id": thread,
                    "usage": {"total_tokens": 10},
                    "other": "private",
                },
            }
        ).encode()
        + b"\n"
    )


class ModelSelection(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home)))
        self.cache = self.home / "models_cache.json"
        self.cache.write_text(
            json.dumps(
                {
                    "models": [
                        {"slug": "alpha", "visibility": "list"},
                        {"slug": "alpha", "visibility": "list"},
                        {"slug": "beta-1.2", "visibility": "list"},
                        {"slug": "--bad", "visibility": "list"},
                        {"slug": "hidden", "visibility": "hide"},
                        {"slug": "no-visibility"},
                        {"slug": "sk-proj-private", "visibility": "list"},
                        None,
                    ],
                    "identity": "private",
                }
            )
        )

    def cli(self, *args):
        return json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).parents[1] / "bin/ork.py"),
                    "--home",
                    str(self.home),
                    *args,
                ],
                text=True,
            )
        )

    def test_cli_catalog_expected_choice_and_reset(self):
        data = self.cli("models")
        self.assertEqual(data["available"], ["alpha", "beta-1.2"])
        self.assertEqual(data["roles"], dict.fromkeys(models.ROLES))
        self.assertNotIn("private", json.dumps(data))
        for invalid in ("hidden", "--bad", "no-visibility", "other"):
            with self.assertRaises(ValueError):
                models.configure(self.s, "worker", invalid)
        roles = self.cli("models", "set", "worker", "alpha", "--expected", "default")["roles"]
        self.assertEqual(roles, {**data["roles"], "worker": "alpha"})
        with self.assertRaisesRegex(ValueError, "berubah"):
            models.configure(self.s, "worker", None, expected="default")
        self.assertEqual(self.cli("models", "reset", "worker", "--expected", "alpha"), data)
        self.cache.write_text("broken")
        self.assertEqual(models.available(), [])
        self.cache.unlink()
        self.assertEqual(models.available(), [])
        self.cache.symlink_to(self.home / "state.sqlite3")
        self.assertEqual(models.available(), [])

    def test_launch_per_role_and_immutable_requested(self):
        for role, model in zip(
            models.ROLES, ["alpha", "beta-1.2", "alpha", "beta-1.2"], strict=True
        ):
            models.configure(self.s, role, model)
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        for role, job in (
            ("planner", None),
            ("worker", "BE"),
            ("reviewer", "REVIEW"),
            ("qa", "QA"),
        ):
            session = lead if not job else self.s.reserve(self.task(job, job=job)["id"], 1)
            with (
                patch("ork.hc.call") as call,
                patch("ork.hc.flags", return_value=[]),
                patch("ork.hc.attach", return_value=session),
                patch("ork.hc._name_tab"),
            ):
                hc.launch(self.s, session)
            args = call.call_args_list[0].args
            model = models.status(self.s)["roles"][role]
            self.assertEqual(args[args.index("--model") + 1], model)
            models.configure(self.s, role, None)
            if job:
                result = self.cli("models", "history", session["task_id"])
                self.assertEqual(len(result), 1)
                self.assertEqual((result[0]["role"], result[0]["requested"]), (role, model))
                self.assertIsNone(result[0]["actual"])
        worker = self.s.reserve(self.task("default")["id"], 1)
        self.assertEqual(models.launch_options(self.s, worker), [])

    def test_catalog_loss_does_not_launch_or_silently_choose_another_model(self):
        models.configure(self.s, "worker", "alpha")
        task = self.task()
        self.cache.unlink()
        with (
            patch("ork.hc.call") as call,
            patch("ork.hc.flags", return_value=[]),
            self.assertRaisesRegex(ValueError, "Model tidak tersedia"),
        ):
            hc.dispatch(self.s, task["id"], 1)
        call.assert_not_called()
        self.assertEqual(self.s.task(task["id"])["state"], "queued")
        self.assertFalse(self.s.rows("SELECT id FROM sessions WHERE active"))

    def test_only_usage_for_verified_session_is_actual(self):
        models.configure(self.s, "qa", "alpha")
        tid = self.task("qa")["id"]
        session = self.s.reserve(tid, 1)
        models.launch_options(self.s, session)
        self.s.sql("UPDATE sessions SET created_ms=1700000000000 WHERE id=?", (session["id"],))
        thread = "00000000-0000-0000-0000-000000000001"
        path = self.home / f"rollout-test-{thread}.jsonl"
        header = {
            "type": "session_meta",
            "payload": {"source": "cli", "id": thread, "cwd": session["root"]},
        }
        path.write_bytes(
            json.dumps(header).encode()
            + b"\n"
            + usage_record("wrong-thread", "other")
            + usage_record("old", thread, "2020-01-01T00:00:00Z")
            + usage_record("bad model", thread)
            + b'{"type":"turn_context","payload":{"model":"guess"}}\n'
        )
        self.enterContext(patch("ork.tracker._logs", return_value={session["id"]: path}))
        self.enterContext(patch("ork.tracker._verified", return_value=[]))
        revision = self.s.revision()
        tracker.snapshot(self.s)
        self.assertIsNone(models.history(self.s, tid)[0]["actual"])
        with path.open("ab") as stream:
            stream.write(usage_record("beta-1.2", thread))
        tracker.snapshot(self.s)
        tracker.snapshot(self.s)
        self.assertEqual(self.s.revision(), revision)
        self.assertNotIn("private", json.dumps(self.s.rows("SELECT * FROM model_samples")))
        row = dashboard.status(self.s)["tasks"][0]["models"][0]
        self.assertEqual((row["requested"], row["actual"]), ("alpha", "beta-1.2"))
        self.assertEqual(row["observed_at"], "2026-01-02T03:04:05.000000+00:00")
        with path.open("ab") as stream:
            stream.write(usage_record("alpha", thread, "2026-01-02T03:04:06Z"))
        tracker.snapshot(self.s)
        hc.retire(self.s, session)
        self.assertEqual([r["actual"] for r in models.history(self.s, tid)], ["beta-1.2", "alpha"])

    def test_planner_link_direct_and_saved_plan_survive_later_model_changes(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        tools = mcp.tools(self.s, lead["id"])
        stage = {"project": "api", "brief": "Baca", "job": "BE", "depends_on": []}
        task = tools["create_task"][1](request_id="direct", slice_id="one", **stage)
        tools["plan_workflow"][1](
            request_id="draft", stages=[dict(id="one", **stage)], test_plan="Baca"
        )
        self.s.sql("INSERT INTO model_samples VALUES(?,?,?)", (lead["id"], "2001-01-01", "alpha"))
        self.s.sql("INSERT INTO model_samples VALUES(?,?,?)", (lead["id"], "2099-01-01", "later"))
        hc.retire(self.s, lead)
        draft = self.cli("workflow", "plan", "draft")
        flow = self.cli("workflow", "create", "--draft-json", json.dumps(draft))
        for tid in (flow["stages"][0]["task_id"], task["id"]):
            (row,) = models.history(self.s, tid)
            self.assertEqual(
                (row["role"], row["actual"], row["session_id"]), ("planner", "alpha", lead["id"])
            )
        self.assertFalse(models.history(self.s, self.task()["id"]))

    def test_captured_planner_model_requires_evidence_in_current_turn(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "")
        sid = lead["id"]
        self.s.sql("UPDATE sessions SET pid=65,created_ms=1700000000000 WHERE id=?", (sid,))
        thread = "00000000-0000-0000-0000-000000000002"
        path = self.home / f"rollout-test-{thread}.jsonl"
        header = {
            "type": "session_meta",
            "payload": {"source": "cli", "id": thread, "cwd": lead["root"]},
        }
        path.write_bytes(
            json.dumps(header).encode()
            + b"\n"
            + usage_record("previous", thread)
            + b'{"type":"turn_context","timestamp":"2026-01-02T03:04:06Z","payload":{"model":"guess"}}\n'
        )
        task = self.task(planner_id=sid)
        self.enterContext(patch("ork.tracker._verified", return_value=[lead]))
        with patch("ork.tracker._logs", return_value={sid: path, "another": path}):
            tracker.capture_model(self.s, sid)
            self.assertFalse(self.s.rows("SELECT * FROM model_samples"))
        with patch("ork.tracker._logs", side_effect=OSError("unavailable")):
            tracker.capture_model(self.s, sid)
        with patch("ork.tracker._logs", return_value={sid: path}):
            tracker.capture_model(self.s, sid)
            self.assertIsNone(models.history(self.s, task["id"])[0]["actual"])
            with path.open("ab") as stream:
                stream.write(usage_record("current", thread, "2026-01-02T03:04:07Z"))
            tracker.capture_model(self.s, sid)
            self.assertEqual(models.history(self.s, task["id"])[0]["actual"], "current")

    def test_independent_reviewer_appears_on_source_task(self):
        task = self.task("fix", mode="write", paths=["states.json"])
        reviews.enable(self.s, task["id"], 1)
        writer = self.s.reserve(task["id"], 1)
        agent = jobs.Agent(self.s, writer["id"])
        agent.ack(1)
        (Path(task["checkout"]) / "states.json").write_text("baru")
        with patch("ork.scheduler.hc.launch_worker", side_effect=lambda s, a: a):
            agent.submit_report(
                "r",
                "PASS",
                "ok",
                task["base_sha"],
                [],
                [{"name": "test", "result": "PASS"}],
                [],
                ["states.json"],
            )
        rows = models.history(self.s, task["id"])
        self.assertCountEqual([row["role"] for row in rows], ["worker", "reviewer"])
