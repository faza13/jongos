from pathlib import Path

from ork import jobs
from ork.store import git
from tests.test_store import Base


class WriteDependencies(Base):
    def setUp(self):
        super().setUp()
        self.be = self.task("be", mode="write", paths=["states.json"])
        self.fe = self.task(
            "fe", project="ui", mode="write", paths=["states.json"], depends_on=[self.be["id"]]
        )

    def start(self, task):
        attempt = self.s.reserve(task["id"], task["revision"])
        agent = jobs.Agent(self.s, attempt["id"])
        agent.ack(1)
        return agent

    def report(self, task, agent, outcome="PASS", check="PASS"):
        name = task["paths"][0]
        path = Path(task["checkout"]) / name
        path.write_text('["completed","failed","cancelled"]')
        agent.submit_report(
            task["slice_id"],
            outcome,
            "Periksa status",
            task["base_sha"],
            [{"path": name, "line": 1, "finding": "cancelled"}],
            [{"name": "status", "result": check}],
            [],
            [name],
        )
        return path

    def approve(self, task):
        return jobs.review_dependency(self.s, task["id"], task["slice_id"], "Bukti diperiksa")

    def test_be_then_fe_still_requires_combined_test(self):
        be = self.report(self.be, self.start(self.be))
        with self.assertRaisesRegex(ValueError, "Tunggu dependensi"):
            self.start(self.fe)
        with self.assertRaisesRegex(ValueError, "tes gabungan"):
            jobs.review(self.s, self.be["id"], "be", "Belum lengkap")
        interim = self.approve(self.be)
        self.assertEqual(interim["state"], "review")
        revision = self.s.revision()
        self.assertEqual(self.approve(self.be), interim)
        self.assertEqual(self.s.revision(), revision)
        worker = self.start(self.fe)
        assignment = worker.assignment()
        self.assertEqual(assignment["paths"], ["states.json"])
        (result,) = assignment["dependency_results"]
        self.assertTrue(result["read_only"])
        self.assertEqual(result["report_id"], "be")
        self.assertEqual(result["task_id"], self.be["id"])
        self.assertEqual(result["base_sha"], self.be["base_sha"])
        self.assertEqual(result["changed_files"], ["states.json"])
        self.assertEqual(Path(result["checkout"]) / "states.json", be)
        fe = self.report(self.fe, worker)
        self.assertEqual(be.read_bytes(), fe.read_bytes())
        for task in (self.be, self.fe):
            with self.assertRaisesRegex(ValueError, "tes gabungan"):
                jobs.review(self.s, task["id"], task["slice_id"], "Belum lengkap")
        jobs.confirm_integration(self.s, "R1", "Isi states.json cocok")
        for task in (self.be, self.fe):
            reviewed = jobs.review(self.s, task["id"], task["slice_id"], "Sesuai")
            self.assertEqual(reviewed["state"], "done")
        for source in (self.api, self.ui):
            self.assertEqual(git(source, "status", "--porcelain"), "")

    def test_failed_check_or_issues_never_unlocks_a_worker(self):
        for i, (outcome, check) in enumerate(
            [("PASS", "FAIL"), ("PASS", "SKIP"), ("ISSUES", "PASS"), ("BLOCKED", "FAIL")]
        ):
            with self.subTest(outcome=outcome, check=check):
                task = self.task(f"be{i}", mode="write", paths=["states.json"])
                child = self.task(f"child{i}", depends_on=[task["id"]])
                agent = self.start(task)
                if outcome == "PASS":
                    with self.assertRaisesRegex(ValueError, "belum lulus"):
                        self.report(task, agent, outcome, check)
                    self.assertEqual(self.s.task(task["id"])["state"], "running")
                    self.report(task, agent, "ISSUES", check)
                else:
                    self.report(task, agent, outcome, check)
                with self.assertRaises(ValueError):
                    self.approve(task)
                with self.assertRaisesRegex(ValueError, "Tunggu dependensi"):
                    self.start(child)
        self.assertFalse(self.s.rows("SELECT * FROM dependency_reviews"))

    def test_interim_review_checks_scope_and_never_unlocks_other_requests(self):
        foreign = self.s.create("R2", "ui", "check", "Periksa", depends_on=[self.be["id"]])
        root = self.report(self.be, self.start(self.be)).parent
        for report_id in (None, "wrong"):
            with self.assertRaises(ValueError):
                jobs.review_dependency(self.s, self.be["id"], report_id, "Tidak cocok")
        extra = root / "extra"
        extra.write_text("di luar cakupan")
        with self.assertRaises(ValueError):
            self.approve(self.be)
        extra.unlink()
        self.approve(self.be)
        with self.assertRaisesRegex(ValueError, "Tunggu dependensi"):
            self.start(foreign)
        self.report(self.fe, self.start(self.fe))
        with self.assertRaises(ValueError):
            self.approve(self.fe)
        jobs.confirm_integration(self.s, "R1", "Tes lulus")
        jobs.review(self.s, self.be["id"], "be", "Sesuai")
        self.assertEqual(self.start(foreign).assignment()["dependency_results"], [])

    def test_cancelled_parent_cannot_be_omitted_to_finish_its_children(self):
        qa = self.task("qa", mode="write", paths=["qa.json"], depends_on=[self.fe["id"]])
        for task in (self.be, self.fe, qa):
            self.report(task, self.start(task))
            if task != qa:
                self.approve(task)
        with self.s.tx():
            self.s.change(self.be["id"], "cancelled", "Dibatalkan")
        with self.assertRaisesRegex(ValueError, "Tunggu dependensi"):
            jobs.confirm_integration(self.s, "R1", "Hasil tanpa BE")
        with self.s.tx():
            self.s.change(qa["id"], "cancelled", "Dibatalkan")
        with self.assertRaisesRegex(ValueError, "Tunggu dependensi"):
            jobs.review(self.s, self.fe["id"], "fe", "Satu tugas tersisa")

    def test_content_drift_blocks_dispatch_transitive_dependency_and_integration(self):
        qa = self.task("qa", depends_on=[self.fe["id"]])
        path = self.report(self.be, self.start(self.be))
        original = path.read_bytes()
        self.approve(self.be)
        path.write_text('["changed"]')
        with self.assertRaisesRegex(ValueError, "berubah"):
            self.start(self.fe)
        with self.assertRaisesRegex(ValueError, "berubah"):
            self.approve(self.be)
        path.write_bytes(original)
        worker = self.start(self.fe)
        self.report(self.fe, worker)
        self.approve(self.fe)
        path.write_text('["changed"]')
        with self.assertRaisesRegex(ValueError, "berubah"):
            worker.assignment()
        with self.assertRaisesRegex(ValueError, "berubah"):
            self.start(qa)
        with self.assertRaisesRegex(ValueError, "berubah"):
            jobs.confirm_integration(self.s, "R1", "Hasil lama")
        path.write_bytes(original)
        jobs.confirm_integration(self.s, "R1", "Tes lulus")
        path.write_text('["changed"]')
        with self.assertRaises(ValueError):
            jobs.review(self.s, self.fe["id"], "fe", "Hasil lama")
        self.assertEqual(self.s.task(self.fe["id"])["state"], "review")
