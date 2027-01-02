"""The orchestrator interprets prose. Ork binds that assessment to both reports."""

from pathlib import Path
from unittest.mock import patch

from ork import dashboard, evidence, hc, inbox, jobs, mcp, semantics, timeline
from ork.operations import request_metrics
from tests.test_inbox import DECISION
from tests.test_store import Base

EARLY = "Batas 120. Saat t=120 sudah kedaluwarsa."
LATE = "Batas 120. Akses ditutup setelah detik 120."


class Semantics(Base):
    def setUp(self):
        super().setUp()
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            self.sid = hc.start(self.s, self.home, "")["id"]
        self.actions = {k: v[1] for k, v in mcp.tools(self.s, self.sid).items()}
        self.launch = self.enterContext(patch("ork.hc.launch_worker", side_effect=lambda s, a: a))

    def worker(self, project, *, request="R", write=False, review=False):
        task = self.actions["create_task"](
            request,
            project,
            project,
            "Periksa durasi",
            mode="write" if write else "read",
            paths=["states.json"] if write else None,
            code_review=review if write else None,
        )
        session = self.s.reserve(task["id"], 1)
        agent = jobs.Agent(self.s, session["id"])
        agent.ack(1)
        return agent

    def submit(self, agent, rid, text, outcome="PASS"):
        a = agent.assignment()
        files = []
        if a["mode"] == "write":
            files = ["states.json"]
            Path(self.s.binding(agent.sid)["root"], files[0]).write_text(text)
        return agent.submit_report(
            rid,
            outcome,
            text,
            a["base_sha"],
            [],
            [{"name": "Contoh batas", "result": "PASS"}],
            [],
            files,
        )

    def pairs(self):
        return self.actions["semantic_pairs"]("R")

    def assessment(self, verdict):
        pair = self.pairs()[0]

        def quote(which):
            return self.actions["report"](pair[which + "_task"], pair[which + "_report"])["summary"]

        return {
            "pair_id": pair["pair_id"],
            "first_quote": quote("first"),
            "second_quote": quote("second"),
            "verdict": verdict,
            "reason": "Periksa akses tepat pada detik 120.",
        }

    def test_prose_only_pairs_persist_and_protect_both_reviews(self):
        a = self.worker("api")
        b = self.worker("ui")
        other = self.worker("api", request="other")
        self.assertNotIn("contract_keys", a.assignment())
        self.assertNotIn("assess_semantics", mcp.tools(self.s, a.sid))
        self.submit(a, "left", EARLY)
        self.submit(other, "foreign", EARLY)
        self.assertEqual(self.pairs(), [])
        self.submit(b, "right", LATE, "ISSUES")
        self.submit(b, "right", LATE, "ISSUES")
        (pair,) = self.pairs()
        for task in dashboard.status(self.s)["tasks"]:
            if task["request_id"] == "R":
                self.assertEqual(task["semantic_pairs"], [pair])
                with self.assertRaisesRegex(ValueError, "pending"):
                    jobs.review(self.s, task["id"], task["report_id"], "early")
        args = self.assessment("conflict")
        assess = self.actions["assess_semantics"]
        with self.assertRaises(ValueError):
            semantics.assess(self.s, a.sid, **args)
        for overrides in [
            {"verdict": "ok"},
            {"first_quote": "tidak ada"},
            {"pair_id": True},
            {"reason": ""},
        ]:
            with self.assertRaises(ValueError):
                assess(**(args | overrides))
        self.assertEqual(assess(**args), assess(**args))
        self.assertEqual(self.pairs()[0]["verdict"], "conflict")
        with self.assertRaises(ValueError):
            assess(**(args | {"verdict": "compatible"}))
        for task, report in ((a, "left"), (b, "right")):
            with self.assertRaisesRegex(ValueError, "conflict"):
                jobs.review(self.s, task.assignment()["task_id"], report, "wrong")
        kinds = [e for e in timeline.read(self.s, "R") if e["kind"].startswith("semantic_")]
        self.assertEqual([e["kind"] for e in kinds], ["semantic_pending", "semantic_conflict"])
        self.assertEqual(kinds[-1]["detail"]["first_quote"], args["first_quote"])
        self.assertEqual(request_metrics(self.s, "R")["coordination"]["semantic_conflicts"], 1)
        self.assertEqual(request_metrics(self.s, "other")["coordination"]["semantic_pairs"], 0)

    def test_keyless_conflict_after_review_reopens_only_exact_author(self):
        a = self.worker("api", write=True)
        b = self.worker("ui", write=True, review=True)
        self.submit(a, "api", EARLY)
        self.submit(b, "ui", LATE)
        target = b.assignment()["task_id"]

        def approve(rid):
            reviewer = jobs.Agent(self.s, self.launch.call_args.args[1]["id"])
            reviewer.ack(1)
            self.submit(reviewer, rid, "Sesuai spesifikasi paket lokal.")

        self.s.sql("UPDATE sessions SET registered=1 WHERE id=?", (b.sid,))
        self.enterContext(patch("ork.hc.active", return_value={"status": {"state": "idle"}}))
        self.enterContext(patch("ork.hc.deliver"))
        args = {
            "task_id": target,
            "attempt_id": b.sid,
            "report_id": "ui",
            "peer_task_id": a.assignment()["task_id"],
            "peer_report_id": "api",
            "evidence": EARLY,
            "correction": "Tutup tepat di batas.",
        }
        resolve = self.actions["resolve_conflict"]
        with self.assertRaisesRegex(ValueError, "assess_semantics"):
            resolve(**args)
        assessment = self.assessment("conflict")
        self.actions["assess_semantics"](**assessment)
        with self.assertRaisesRegex(ValueError, "reviewer"):
            resolve(**args)
        approve("review1")

        def digest():
            return evidence.group_digest(self.s, evidence.write_group(self.s, "R"))

        with self.assertRaisesRegex(ValueError, "conflict"):
            digest()
        self.assertEqual(resolve(**args)["revision"], 2)
        self.assertEqual(self.pairs(), [])
        with self.assertRaisesRegex(ValueError, "pembanding"):
            evidence._write_result(self.s, self.s.task(args["peer_task_id"]))
        with self.assertRaisesRegex(ValueError, "tidak aktif"):
            self.actions["assess_semantics"](**assessment)
        b.ack(2)
        self.submit(b, "ui2", "Pada 119 masih berlaku, mulai 120 ditutup.")
        new = self.assessment("compatible")
        self.assertNotEqual(new["pair_id"], assessment["pair_id"])
        with self.assertRaisesRegex(ValueError, "pending"):
            digest()
        self.actions["assess_semantics"](**new)
        with self.assertRaisesRegex(ValueError, "reviewer"):
            digest()
        approve("review2")
        self.assertTrue(digest())
        self.assertEqual(self.pairs(), [])
        self.assertEqual(request_metrics(self.s, "R")["coordination"]["semantic_pairs"], 2)

    def test_uncertainty_needs_new_linked_evidence(self):
        a, b = self.worker("api"), self.worker("ui")
        self.submit(a, "limit", EARLY)
        self.submit(b, "limit-ui", "Tidak jelas apakah jam server dibulatkan.")
        assess = self.actions["assess_semantics"]
        args = self.assessment("uncertain")
        assess(**args)
        updated = args | {
            "verdict": "compatible",
            "reason": "Pembulatan tidak mengubah hasil pada batas.",
        }
        for invalid in ({}, {"support_report_id": "limit"}, {"decision_id": "unknown"}):
            with self.assertRaises(ValueError):
                assess(**updated, **invalid)
        self.actions["investigate_report"](
            task_id=a.assignment()["task_id"], report_id="limit", job="QA", brief="Uji pembulatan"
        )
        helper = jobs.Agent(self.s, self.launch.call_args.args[1]["id"])
        helper.ack(1)
        self.submit(helper, "probe", "Terbukti ditutup sejak detik 120 di kedua paket.")
        self.assertEqual(len(self.pairs()), 1)
        assess(**updated, support_report_id="probe")
        self.assertEqual(self.pairs(), [])
        jobs.review(self.s, a.assignment()["task_id"], "limit", "Sesuai")
        self.assertEqual(request_metrics(self.s, "R")["coordination"]["semantic_cleared"], 1)

    def test_acknowledged_product_choice_must_match_request(self):
        self.submit(self.worker("api"), "one", "Aturan bergantung pada keputusan produk.")
        self.submit(self.worker("ui"), "two", "Format ini dipakai hanya di halaman lama.")
        assess = self.actions["assess_semantics"]
        assess(**self.assessment("uncertain"))
        args = self.assessment("independent")
        for req in ("other", "R"):
            did = self.actions["request_decision"](**DECISION, request_id=req, category="business")[
                "id"
            ]
            inbox.answer(self.s, did, 1, "1")
            with self.assertRaises(ValueError):
                assess(**args, decision_id=did)
            self.actions["ack_decision"](decision_id=did, revision=2)
            if req == "other":
                with self.assertRaises(ValueError):
                    assess(**args, decision_id=did)
        assess(**args, decision_id=did)
        self.assertEqual(self.pairs(), [])

    def test_three_reports_form_three_pairs_and_cannot_skip_a_pair(self):
        a = self.worker("api")
        b = self.worker("ui")
        third = self.actions["create_task"]("R", "api", "audit", "Read", "read", job="QA")
        c = jobs.Agent(self.s, self.s.reserve(third["id"], 1)["id"])
        c.ack(1)
        for agent, rid, text in ((a, "first", "120"), (b, "second", "120"), (c, "third", "120")):
            self.submit(agent, rid, text)
        self.assertEqual(len(self.pairs()), 3)
        args = self.assessment("compatible")
        with self.assertRaises(ValueError):
            self.actions["assess_semantics"](**(args | {"first_quote": "12"}))
        self.actions["assess_semantics"](**args)
        with self.assertRaisesRegex(ValueError, "pending"):
            jobs.review(self.s, a.assignment()["task_id"], "first", "OK")
        for _ in range(2):
            self.actions["assess_semantics"](**self.assessment("compatible"))
        self.assertEqual(self.pairs(), [])
        jobs.review(self.s, a.assignment()["task_id"], "first", "OK")

    def test_code_evidence_is_scoped_to_live_snapshot_and_not_dashboard(self):
        a = self.worker("api", write=True)
        b = self.worker("ui", write=True)
        self.submit(a, "api", EARLY)
        self.submit(b, "ui", LATE)
        (pair,) = self.pairs()
        for side in ("first", "second"):
            (change,) = pair[side + "_changes"]
            expected = EARLY if pair[side + "_report"] == "api" else LATE
            self.assertIn("+" + expected, change["diff"])
            self.assertFalse(change["truncated"])
        self.assertNotIn("first_changes", str(dashboard.status(self.s)))
        Path(self.s.binding(b.sid)["root"], "states.json").write_text("tampered")
        (current,) = self.pairs()
        side = "first" if pair["first_report"] == "ui" else "second"
        self.assertIn("error", current[side + "_changes"])
        self.assertNotIn("tampered", str(current))
