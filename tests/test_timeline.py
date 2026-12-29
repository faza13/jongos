from ork import hc, jobs, messages, timeline
from tests.test_store import Base


class Timeline(Base):
    def worker(self, alias):
        t = self.task(alias, project=alias)
        actor = self.s.reserve(t["id"], 1)
        a = jobs.Agent(self.s, actor["id"])
        a.ack(1)
        return a, actor

    def test_cross_project_sender_progress_report_and_cursor(self):
        be, b = self.worker("api")
        _, f = self.worker("ui")
        self.s.create("R10", "ui", "x", "Other")
        before = self.s.revision()
        be.progress("edit", "Memeriksa kontrak", files=["api.go"], checks=["go test"])
        messages.send(self.s, b["id"], f["task_id"], "m1", "Apa statusnya?")
        be.submit_report(
            "r", "PASS", "ok", b["base_sha"], [], [{"name": "unit", "result": "PASS"}], [], []
        )
        out = timeline.read(self.s, "R1", after=before)
        self.assertEqual([e["id"] for e in out], sorted(e["id"] for e in out))
        self.assertEqual({e["project"] for e in out}, {"api"})
        self.assertEqual({e["task_id"] for e in out}, {b["task_id"]})
        self.assertEqual({e["worker"] for e in out}, {b["display_name"]})
        self.assertEqual(out[0]["files"], ["api.go"])
        self.assertEqual(out[0]["checks"], ["go test"])
        self.assertEqual(out[1]["message"], "Apa statusnya?")
        self.assertEqual(out[1]["target_task"], f["task_id"])
        self.assertIn("unit · PASS", [x for e in out for x in e["checks"]])
        self.assertEqual(timeline.read(self.s, "R1", after=out[-1]["id"]), [])
        self.assertNotIn("Other", str(timeline.read(self.s, "R1")))

    def test_retry_keeps_previous_session_and_request_events(self):
        a, b = self.worker("api")
        a.progress("tes", "Mulai tes")
        hc.retire(self.s, b)
        tid = b["task_id"]
        retry = hc.retry_read(self.s, tid, self.s.task(tid)["revision"])
        new = self.s.reserve(tid, retry["revision"])
        jobs.Agent(self.s, new["id"]).ack(1)
        self.assertEqual(new["display_name"], b["display_name"])
        starts = [e["attempt_id"] for e in timeline.read(self.s, "R1") if e["kind"] == "starting"]
        self.assertEqual(starts, [b["id"], new["id"]])
        self.s.event(None, "integration_result", "PASS", request_id="R1")
        events = timeline.read(self.s, "R1", latest=2)
        self.assertEqual(events[0]["worker"], b["display_name"])
        self.assertEqual(events[1]["worker"], "Ork")
        self.assertEqual(events[1]["request_id"], "R1")
        self.assertEqual(len(events), 2)

    def test_blocker_files_and_missing_samples(self):
        a, _b = self.worker("ui")
        with self.assertRaises(ValueError):
            a.progress("tes", "Cek", files=["../private"])
        a.request_decision("Simpan?", ["Ya", "Tidak"], "Ya")
        e = timeline.read(self.s, "R1")[-1]
        self.assertEqual(e["kind"], "needs_decision")
        self.assertEqual(e["summary"], "Simpan?")
        self.assertTrue(e["at"])
