import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ork import (
    catalog,
    catalog_reports,
    discovery,
    graph,
    jobs,
    mcp,
    profiles,
    recurring,
    testplan,
    verify,
)
from tests.test_store import Base


def item(name="orders", path="main.py", scenario="orders.get"):
    return {
        "id": name,
        "goal": "Tampilkan pesanan",
        "entries": ["GET /orders/:param"],
        "role": "Pembeli",
        "prerequisites": ["Server lokal"],
        "data": ["Pesanan fiktif 7"],
        "steps": ["Buka pesanan"],
        "expected": "Data pesanan 7",
        "limits": ["Lingkungan lokal"],
        "scenarios": [scenario],
        "sources": [{"path": path, "line": 1}],
        "selectors": [],
    }


def save(root, *items):
    (root / discovery.FEATURES).write_text(json.dumps({"features": items}))


def command(script="check.py", **fields):
    return {
        "id": "orders.get",
        "expected": "Pesanan 7 muncul",
        "required": True,
        "argv": [sys.executable, "-I", script],
        "feature": "orders",
        **fields,
    }


class Catalog(Base):
    def setUp(self):
        super().setUp()
        self.app = self.api.parent / "sample"
        self.app.mkdir()
        self.s.register("sample", self.app, no_git=True)

    def cli(self, *args):
        return json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).parents[1] / "bin/ork.py"),
                    "--home",
                    str(self.home),
                    "catalog",
                    *args,
                ]
            )
        )

    def test_mixed_repo_and_non_git_are_inert(self):
        folder = self.api / "apps" / "web"
        folder.mkdir(parents=True)
        (folder / "package.json").write_text(
            '{"scripts":{\n"test":"touch bad","build":"echo secret"},\n"dependencies":{"vue":"*"}}'
        )
        (folder / "README.md").write_text("pnpm test:ui\nGunakan data fiktif.\n")
        (folder / "api.js").write_text("fetch('/orders/7')")
        be = self.api / "apps" / "api"
        be.mkdir(parents=True)
        (be / "pyproject.toml").write_text('[project]\ndependencies=["fastapi>=0.95"]')
        (be / "main.py").write_text('@router.get("/orders/{id}")\ndef show(): pass\n')
        (be / "test.sh").write_text("pytest\ntouch bad")
        hidden = be / ".env"
        hidden.write_text("pnpm run test:forbidden")
        (be / "secrets.md").write_text("pnpm run test:forbidden")
        (be / "README.md").symlink_to(hidden)
        os.link(hidden, be / "test.md")
        before = self.s.db.total_changes
        report = discovery.scan(self.api)[0]
        self.assertEqual({t["app"] for t in report["applications"]}, {"apps/api", "apps/web"})
        self.assertEqual({dep["name"] for dep in report["dependencies"]}, {"vue", "fastapi"})
        self.assertEqual(report["test_data"][0]["line"], 2)
        self.assertEqual(report["conflicts"][0]["app"], "apps/web")
        self.assertEqual(
            report["conflicts"][0]["choices"],
            [["pnpm", "run", "test"], ["pnpm", "run", "test:ui"]],
        )
        self.assertNotIn("forbidden", json.dumps(report))
        self.assertNotIn("touch", json.dumps(report))
        self.assertFalse(list(self.api.rglob("bad")))
        self.assertEqual(before, self.s.db.total_changes)
        empty = self.cli("scan", "sample")
        self.assertTrue(empty["missing"])
        self.assertFalse(empty["commands"])
        self.assertEqual(list(self.app.iterdir()), [])

    def test_node_scripts_use_pnpm_and_draft_each_test_once(self):
        scripts = dict.fromkeys(["test", "build", "dev", "start", "serve", "test:ui"], "touch bad")
        (self.app / "package.json").write_text(json.dumps({"scripts": scripts}))
        (self.app / "README.md").write_text("npm test\npnpm test\npnpm run test\n")
        (self.app / "check.sh").write_text("npm run test:ui\n")
        (self.app / "Makefile").write_text("web:\n\tnpm run build\n")
        report = self.cli("scan", "sample")
        commands = report["commands"]
        self.assertEqual(len(commands), len(scripts) + 5)
        self.assertEqual(
            {tuple(row["argv"]) for row in commands},
            {("pnpm", "run", script) for script in scripts},
        )
        self.assertNotIn("build", [conflict["purpose"] for conflict in report["conflicts"]])
        tools = self.cli("draft", "sample")["rules"]["tools"]
        self.assertCountEqual(
            [tool["argv"] for tool in tools],
            [["pnpm", "run", "test"], ["pnpm", "run", "test:ui"]],
        )
        self.assertFalse((self.app / "bad").exists())
        self.assertFalse(catalog.reviewed(self.s, "sample"))

    def test_draft_is_not_approval_and_preserves_edits(self):
        (self.app / "main.py").write_text('@app.get("/orders/{id}")\ndef show():pass\n')
        (self.app / "README.md").write_text("**Daftar → Pesanan**\npython3 -m unittest\n")
        (self.app / "test_orders.py").write_text("def test_order(): pass")
        draft = self.cli("draft", "sample")
        self.assertEqual(draft, self.cli("draft", "sample"))
        self.assertEqual(draft["paths"], [discovery.FEATURES, discovery.SKILL])
        self.assertFalse((self.app / discovery.SKILL).exists())
        self.assertFalse((self.app / discovery.FEATURES).exists())
        self.assertFalse(catalog.reviewed(self.s, "sample"))
        self.assertEqual(draft["rules"]["tools"][0]["argv"], ["python3", "-m", "unittest"])
        entries = draft["map"]["features"]
        self.assertEqual(
            {f["entries"][0] for f in entries},
            {"GET /orders/:param", "Daftar → Pesanan", "test_order"},
        )
        entries[0]["note"] = "Pertahankan hasil tinjauan"
        save(self.app, *entries)
        (self.app / discovery.SKILL).write_text("Panduan khusus")
        again = self.cli("draft", "sample")
        self.assertEqual(again["map"]["features"], entries)
        self.assertEqual(again["skill"], "Panduan khusus")
        self.assertEqual(self.cli("map", "sample", "--feature", entries[0]["id"]), entries[0])
        (self.app / discovery.FEATURES).unlink()
        (self.app / discovery.FEATURES).symlink_to(self.app / "README.md")
        with self.assertRaises(ValueError):
            catalog.features(self.app)

    def test_only_one_unfiltered_real_integration_command(self):
        tool = command(integration=True)
        for tools in (
            [tool, {**tool, "id": "second"}],
            [{**tool, "integration": "yes"}],
            [{**tool, "simulation": True}],
            [{**tool, "required": False}],
            [{**tool, "jobs": ["QA"]}],
            [{**tool, "paths": ["a.py"]}],
        ):
            with self.subTest(tools=tools), self.assertRaises(ValueError):
                catalog.approve(
                    self.s, "sample", {"project": "sample", "revision": 0, "tools": tools}
                )

    def test_tool_revision_alias_profile_and_checkouts(self):
        document = {
            "project": "sample",
            "revision": 0,
            "tools": [command(paths=["*.py"], jobs=["BE"])],
        }
        path = self.app.parent / "rules.json"
        path.write_text(json.dumps(document))
        preview = self.cli("approve", "sample", str(path), "--preview")
        self.assertEqual(preview["before"], [])
        self.assertEqual(preview["after"], document["tools"])
        self.assertFalse(catalog.reviewed(self.s, "sample"))
        self.assertEqual(self.cli("approve", "sample", str(path))["revision"], 1)
        tool = "sample:orders.get@1"
        profile = profiles.save(self.s, "api", "Periksa pesanan", [], tools=[tool])
        for alias in ("api", "ui"):
            with self.assertRaises(ValueError):
                self.task(project=alias, profile=profile["ref"])
        self.assertFalse(catalog.scenarios(self.s, "sample", "FE", ["main.py"]))
        self.assertFalse(catalog.scenarios(self.s, "sample", "BE", ["main.js"]))
        self.assertEqual(len(catalog.scenarios(self.s, "sample", "BE", ["x.py", "main.py"])), 1)
        save(self.app, item())
        task = self.task(
            project="sample",
            job="BE",
            profile=profile["ref"],
            mode="write",
            paths=[discovery.FEATURES, "main.py"],
        )
        session = self.s.reserve(task["id"], 1)
        checkout = Path(session["root"])
        save(checkout, dict(item(), goal="Hanya di salinan"))
        worker = mcp.tools(self.s, session["id"])
        assignment = worker["assignment"][1]()
        self.assertEqual(assignment["project_tools"]["tools"][0]["tool_ref"], tool)
        self.assertEqual(assignment["project_tools"]["features"][0]["goal"], "Hanya di salinan")
        read = worker["project_catalog"][1]
        self.assertEqual(read("map", feature_id="orders")["goal"], "Hanya di salinan")
        with self.assertRaises(ValueError):
            read("map", project="ui")
        with self.assertRaises(ValueError):
            read("approve")
        with self.assertRaises(ValueError):
            catalog.approve(self.s, "sample", document)
        catalog.approve(self.s, "sample", dict(document, revision=1))
        with self.assertRaises(ValueError):
            catalog.check_ref(self.s, "sample", tool)
        with self.assertRaises(ValueError):
            self.task("new", project="sample", profile=profile["ref"])
        self.assertIn("warning", worker["assignment"][1]()["project_tools"])
        self.assertEqual(testplan.plan(self.s, task["id"])["scenarios"][0]["tool_ref"], tool)
        self.assertIn("orders.get", testplan.plan(self.s, task["id"])["scenarios"][0]["reason"])

    def test_cannot_use_ambiguous_rules_or_removed_project(self):
        tool = command()
        for values in (
            [tool, tool],
            [dict(tool, case="x")],
            [dict(tool, argv=["node", "--test-name-pattern=x"])],
            [dict(tool, argv="echo")],
            [dict(tool, required=1)],
        ):
            with self.assertRaises(ValueError):
                catalog.approve(self.s, "api", {"project": "api", "revision": 0, "tools": values})
        catalog.approve(self.s, "api", {"project": "api", "revision": 0, "tools": [tool]})
        self.s.remove_project("api")
        self.s.register("api", self.api)
        self.assertFalse(catalog.reviewed(self.s, "api"))
        with self.assertRaises(ValueError):
            catalog.check_ref(self.s, "api", "api:orders.get@1")

    def test_worker_and_operator_replay_same_approved_command_without_side_effects(self):
        save(self.app, item())
        (self.app / "check.py").write_text(
            "from pathlib import Path\nassert Path('main.py').read_text() == '7'\nPath('out').touch()\n"
        )
        catalog.approve(
            self.s, "sample", {"project": "sample", "revision": 0, "tools": [command()]}
        )
        task = self.task(project="sample", mode="write", paths=["main.py"])
        session = self.s.reserve(task["id"], 1)
        worker = jobs.Agent(self.s, session["id"])
        worker.ack(1)
        root = Path(session["root"])
        (root / "main.py").write_text("7")
        first = mcp.tools(self.s, session["id"])["run_scenario"][1]("orders.get")
        second = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).parents[1] / "bin/ork.py"),
                    "--home",
                    str(self.home),
                    "verify",
                    "run",
                    task["id"],
                    "orders.get",
                ]
            )
        )
        self.assertEqual(first["state"], "PASS")
        self.assertEqual(second["state"], "PASS")
        self.assertEqual(first["content_hash"], second["content_hash"])
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertFalse((root / "out").exists())
        self.assertFalse((self.app / "main.py").exists())
        self.assertFalse(list(self.home.glob("probe-*")))
        self.assertTrue(Path(first["report_path"]).is_file())

    def test_impact_checkout_provider_caller_integration_and_no_plan_mutation(self):
        save(self.app, item())
        (self.ui / "client.ts").write_text('fetch("/orders/7")\nfetch("/orders/8")')
        save(self.ui, item("client", "client.ts", "orders.show"))
        catalog.approve(
            self.s,
            "sample",
            {"project": "sample", "revision": 0, "tools": [command(required=False)]},
        )
        task = self.task(project="sample", mode="write", paths=["main.py"])
        checkout = Path(task["checkout"])
        (checkout / "main.py").write_text('@router.get("/orders/{id}")\ndef show(): pass\n')
        root = self.cli("impact", "sample", "--path", "main.py", "--include", "ui")
        self.assertEqual(root["version"], "root")
        self.assertFalse(root["edges"])
        before = testplan.plan(self.s, task["id"])
        result = self.cli("impact", "sample", "--task", task["id"], "--include", "ui")
        self.assertEqual(result["version"], "checkout")
        self.assertEqual({s["id"] for s in result["suggestions"]}, {"orders.get", "orders.show"})
        self.assertEqual(len(result["suggestions"]), 2)
        self.assertIn("declares", {e["kind"] for e in result["edges"]})
        self.assertIn("calls", {e["kind"] for e in result["edges"]})
        self.assertIn("defines", {e["kind"] for e in result["edges"]})
        self.assertFalse((self.app / "main.py").exists())
        with patch.object(graph, "MAX_EDGES", 1):
            narrow = catalog_reports.impact(self.s, "sample", task_id=task["id"], projects=["ui"])
        self.assertTrue(narrow["truncated"])
        self.assertTrue(narrow["wider_suite"])
        self.assertEqual(before, testplan.plan(self.s, task["id"]))

    def test_combined_version_and_cleanup(self):
        for i in range(2):
            path = f"route{i}.py"
            task = self.task(f"t{i}", project="sample", mode="write", paths=[path])
            session = self.s.reserve(task["id"], 1)
            worker = jobs.Agent(self.s, session["id"])
            worker.ack(1)
            (Path(task["checkout"]) / path).write_text(f'@app.get("/route{i}")\ndef f(): pass\n')
            worker.submit_report(
                f"r{i}",
                "PASS",
                "ok",
                session["base_sha"],
                [],
                [{"name": "unit", "result": "PASS"}],
                [],
                [path],
            )
        result = self.cli("impact", "sample", "--request", "R1")
        self.assertEqual(result["version"], "integration")
        self.assertEqual(sorted(result["changes"]["sample"]), ["route0.py", "route1.py"])
        self.assertEqual(len([e for e in result["edges"] if e["kind"] == "defines"]), 2)
        self.assertEqual(list(self.app.iterdir()), [])
        self.assertFalse(self.s.rows("SELECT * FROM integrations"))

    def test_audit_preserves_failures_and_schedule_only_reports(self):
        feature = dict(
            item(),
            entries=["Pesanan → Lama"],
            selectors=["#save"],
            sources=[
                {"path": "README.md", "line": 1, "test": "test_removed"},
                {"path": "missing.py", "line": 1},
            ],
        )
        save(self.app, feature, feature, dict(item("cart", "cart.py", "missing")))
        (self.app / "README.md").write_text("**Pesanan → Baru**")
        (self.app / "form.html").write_text('<button id="submit">Simpan</button>')
        (self.app / discovery.SKILL).write_text("[Lama](lama.md) sample:orders.get@2")
        (self.app / "check.py").write_text("raise SystemExit(2)")
        catalog.approve(
            self.s, "sample", {"project": "sample", "revision": 0, "tools": [command()]}
        )
        task = self.task(project="sample", mode="write", paths=["main.py"])
        session = self.s.reserve(task["id"], 1)
        jobs.Agent(self.s, session["id"]).ack(1)
        run = verify.run(self.s, task["id"], "orders.get")
        self.assertEqual(run["state"], "FAIL")
        report = self.cli("audit", "sample")
        self.assertEqual(
            {i["kind"] for i in report["skill_findings"]}, {"broken_link", "stale_tool"}
        )
        self.assertTrue(report["features"][0]["direct_tested"])
        self.assertTrue(report["unmapped"])
        self.assertEqual(
            {issue["kind"] for f in report["features"] for issue in f["findings"]},
            {
                "duplicate_id",
                "duplicate_entry",
                "duplicate_scenario",
                "missing_scenario",
                "regression",
                "menu_changed",
                "missing_test",
                "broken_source",
                "selector_missing",
            },
        )
        (self.app / "README.md").write_text("Pesanan → Lama")
        with patch("ork.recurring.time.time", return_value=1000):
            recurring.create(self.s, "audit", "sample", "Audit", 1, catalog=True)
        with patch("ork.recurring.time.time", return_value=1060):
            self.assertIsNone(recurring.tick(self.s)[0]["task_id"])
            self.assertFalse(recurring.tick(self.s))
        result = recurring.history(self.s, "audit")[0]["report"]
        issues = {i["kind"] for i in result["features"][0]["findings"]}
        self.assertNotIn("menu_changed", issues)
        self.assertIn("regression", issues)
        self.assertEqual(len(self.s.rows("SELECT * FROM tasks")), 1)
        self.assertEqual(len(self.s.rows("SELECT * FROM verification_runs")), 1)

    def test_cancellation_cannot_clear_regression_and_retest_requires_evidence(self):
        save(self.app, item())
        (self.app / "check.py").write_text(
            "from pathlib import Path\nassert Path('main.py').read_text()=='ready'"
        )
        catalog.approve(
            self.s, "sample", {"project": "sample", "revision": 0, "tools": [command()]}
        )
        task = self.task(project="sample", mode="write", paths=["main.py"])
        session = self.s.reserve(task["id"], 1)
        jobs.Agent(self.s, session["id"]).ack(1)
        path = Path(session["root"]) / "main.py"
        path.write_text("broken")
        self.assertEqual(verify.run(self.s, task["id"], "orders.get")["state"], "FAIL")
        with patch("ork.probes.execute", side_effect=KeyboardInterrupt):
            self.assertEqual(verify.run(self.s, task["id"], "orders.get")["state"], "CANCELLED")

        def findings():
            report = catalog_reports.audit(self.s, "sample", self.app)
            return {f["kind"] for f in report["features"][0]["findings"]}

        self.assertTrue({"regression", "blocked"} <= findings())
        save(self.app, item(scenario="renamed"))
        detached = catalog_reports.audit(self.s, "sample", self.app)["unmapped_regressions"]
        self.assertEqual([row["scenario_id"] for row in detached], ["orders.get"])
        save(self.app, item())
        path.write_text("ready")
        success = verify.run(self.s, task["id"], "orders.get")
        self.assertEqual(success["state"], "PASS")
        save(self.app, item(scenario="renamed"))
        self.assertFalse(catalog_reports.audit(self.s, "sample", self.app)["unmapped_regressions"])
        save(self.app, item())
        self.assertNotIn("regression", findings())
        Path(success["report_path"]).unlink()
        self.assertTrue({"regression", "blocked"} <= findings())

    def test_ork_map_and_test_references(self):
        root = Path(__file__).parents[1]
        items = catalog.features(root)
        self.assertEqual(
            {i["scenarios"][0] for i in items},
            {
                "inbox.manual-sync",
                "review.content-change",
                "integration.repair",
                "handoff.same-scope",
            },
        )
        for entry in items:
            for ref in entry["sources"]:
                text = (root / ref["path"]).read_text()
                self.assertGreaterEqual(len(text.splitlines()), ref["line"])
                if ref.get("test"):
                    self.assertIn(ref["test"], text.splitlines()[ref["line"] - 1])
                elif ref["path"].startswith("ork/") and ref["path"].endswith(".py"):
                    self.assertRegex(text.splitlines()[ref["line"] - 1], r"^def \w+\(", ref)
