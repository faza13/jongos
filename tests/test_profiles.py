from unittest.mock import patch

from ork import hc, jobs, mcp, profiles, workflow
from tests.test_store import Base


class Profiles(Base):
    def test_review_assignment_and_replay(self):
        saved = profiles.save(self.s, "go", "Periksa kontrak API", ["architect"])
        self.assertEqual(saved["ref"], "go@1")
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = mcp.tools(self.s, hc.start(self.s, self.home, "rencana")["id"])
        self.assertEqual(lead["worker_profiles"][1](), [saved])
        args = {
            "request_id": "R1",
            "project": "api",
            "slice_id": "api",
            "brief": "Read states",
            "profile": "go@1",
        }
        task = lead["create_task"][1](**args)
        profiles.save(self.s, "go", "Instruksi baru", [], previous="go@1")
        self.assertEqual(task, lead["create_task"][1](**args))
        for ref in (None, "go@2"):
            with self.assertRaises(ValueError):
                self.task(profile=ref)
        with self.assertRaises(ValueError):
            self.task("stale", profile="go@1")
        sid = self.s.reserve(task["id"], 1)["id"]
        worker = mcp.tools(self.s, sid)
        self.assertNotIn("worker_profiles", worker)
        assignment = worker["assignment"][1]()
        self.assertEqual(assignment["profile"], saved)
        self.assertEqual(assignment["paths"], [])
        self.assertEqual(assignment["brief"], "Read states")

    def test_workflow_checks_ref_and_keeps_valid_task_after_delete(self):
        saved = profiles.save(self.s, "qa", "Periksa tampilan", [])
        draft = {
            "request_id": "R",
            "stages": [
                {
                    "id": "ui",
                    "job": "QA",
                    "project": "ui",
                    "brief": "uji",
                    "depends_on": [],
                    "profile": "qa@1",
                    "priority": 50,
                }
            ],
        }
        self.assertEqual(workflow.preview(self.s, draft)["stages"][0]["profile"], "qa@1")
        tid = workflow._create(self.s, draft)["stages"][0]["task_id"]
        profiles.delete(self.s, "qa@1")
        self.assertEqual(profiles.list_profiles(self.s), [])
        with self.assertRaises(ValueError):
            workflow.preview(self.s, draft)
        self.assertNotEqual(profiles.save(self.s, "qa", "Berbeda", [])["ref"], "qa@1")
        agent = jobs.Agent(self.s, self.s.reserve(tid, 1)["id"])
        self.assertEqual(agent.assignment()["profile"], saved)

    def test_bad_skills_and_stale_edits(self):
        for skills in (["../private"], "qa", ["a"] * 20):
            with self.assertRaises(ValueError):
                profiles.save(self.s, "web", "Tes", skills)
        profiles.save(self.s, "web", "Tes", [])
        with self.assertRaises(ValueError):
            profiles.save(self.s, "web", "Lainnya", [])
        with self.assertRaises(ValueError):
            profiles.delete(self.s, "web@4")
