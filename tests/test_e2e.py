"""Approved end-to-end checks use HTTP, browser output and a separate price rule."""

import json
import sys
import unittest
from copy import deepcopy
from unittest.mock import patch

from ork import catalog, e2e_plan, integration, integration_review, jobs, scenario_contracts
from ork.operations import request_metrics
from tests import test_qa, test_runs

CONFIG = {
    "frontend": "ui",
    "server": [sys.executable, "-B", "server.py"],
    "operation": "invoice",
    "page": "/",
    "submit": "#submit",
    "display": {"bill.rows[0].amount": "#price"},
    "rules": {"bill.rows[0].amount": "quantity * 15"},
}


def document():
    def obj(**props):
        return {"type": "object", "properties": props, "required": list(props)}

    def body(schema):
        return {"content": {"application/json": {"schema": schema}}}

    request = obj(quantity={"type": "integer", "minimum": 1, "maximum": 3})
    response = obj(
        bill=obj(
            rows={
                "type": "array",
                "minItems": 1,
                "maxItems": 1,
                "items": {"$ref": "#/components/schemas/Item"},
            }
        )
    )
    return {
        "openapi": "3.0.3",
        "paths": {
            "/bill": {
                "post": {
                    "operationId": "invoice",
                    "requestBody": body(request),
                    "responses": {"200": body(response)},
                }
            }
        },
        "components": {"schemas": {"Item": obj(amount={"type": "integer"})}},
    }


SERVER = """import os,json
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit
class Site(BaseHTTPRequestHandler):
    def send(self,data,content):
        self.send_response(200)
        self.send_header("X-Ork-Build",os.environ["ORK_QA_BUILD"])
        self.send_header("Content-Type",content)
        self.end_headers()
        if self.command!="HEAD":
            self.wfile.write(data.encode())
    def do_GET(self):
        self.send((Path(os.environ["ORK_INTEGRATION_ROOT"])/"ui/index.html").read_text(),"text/html")
    do_HEAD=do_GET
    def do_POST(self):
        quantity=json.loads(self.rfile.read(int(self.headers["Content-Length"])))["quantity"]
        value=quantity*15
        if Path("states").read_text()=="broken":
            if quantity==1:value="15"
            if quantity==2:value=29
        self.send(json.dumps({"bill":{"rows":[{"amount":value}]}}),"application/json")
ThreadingHTTPServer(("127.0.0.1",urlsplit(os.environ["ORK_QA_ORIGIN"]).port),Site).serve_forever()
"""
PAGE = """<input type="number" name="quantity"><button id="submit">Buy</button><output id="price"></output>
<script>
document.querySelector("button").onclick=async ()=>{
 const quantity=Number(document.querySelector("input").value);
 const resp=await fetch("/bill",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({quantity})});
 const amount=(await resp.json()).bill.rows[0].amount;
 document.querySelector("output").textContent=amount;
};
</script>"""


class Plans(unittest.TestCase):
    setUp = test_runs.Runs.setUp

    def test_rules_and_local_page_are_explicit(self):
        e2e_plan.validate(CONFIG)
        for bad in [
            {"page": "//host"},
            {"page": "/../config"},
            {"submit": "a b"},
            {"server": "node server.js"},
            {"display": {"bill[*]": "#price"}},
            {"rules": {}},
            {"rules": {"x": "quantity.__class__"}},
            {"rules": {"x": "abs(quantity)"}},
            {"rules": {"x": "quantity ** 20"}},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                e2e_plan.validate({**CONFIG, **bad})
        with self.assertRaisesRegex(ValueError, "tes gabungan"):
            catalog._validate(
                {
                    "id": "run",
                    "required": True,
                    "argv": ["false"],
                    "expected": "pass",
                    "e2e": CONFIG,
                }
            )

    def test_nested_references_and_array_bounds(self):
        root = self.s.home.parent / "api"
        doc = document()
        path = root / "openapi.json"
        path.write_text(json.dumps(doc))
        schema = scenario_contracts.operations(root, [])["invoice"]["response"]
        self.assertTrue(scenario_contracts.valid({"bill": {"rows": [{"amount": 15}]}}, schema))
        for rows, error in [
            ([], "$.bill.rows"),
            ([1, 2], "$.bill.rows"),
            ([{}], "$.bill.rows[0].amount"),
            ([{"amount": True}], "$.bill.rows[0].amount"),
            ([{"amount": 15, "extra": 0}], "$.bill.rows[0]"),
        ]:
            self.assertEqual(scenario_contracts.violation({"bill": {"rows": rows}}, schema), error)
        doc["components"]["schemas"]["Item"]["properties"]["amount"] = {
            "$ref": "#/components/schemas/Item"
        }
        path.write_text(json.dumps(doc))
        self.assertFalse(scenario_contracts.operations(root, []).get("invoice"))

    def test_plan_needs_both_writers_and_unchanged_schema(self):
        base = self.s.home.parent
        (base / "api/openapi.json").write_text(json.dumps(document()))
        tasks = [{"task_id": a, "project": a, "files": ["states"]} for a in ("api", "ui")]
        plan = e2e_plan.prepare(base, tasks, "api", CONFIG)
        self.assertEqual(len(plan["inputs"]), 3)
        for formula in ("quantity // 0", "quantity + other", "quantity == 1", "quantity * 'a'"):
            with self.assertRaises(ValueError):
                e2e_plan.prepare(
                    base, tasks, "api", dict(CONFIG, rules={"bill.rows[0].amount": formula})
                )
        with self.assertRaises(ValueError):
            e2e_plan.prepare(base, tasks[:1], "api", CONFIG)
        tasks[0]["files"].append("openapi.json")
        with self.assertRaises(ValueError):
            e2e_plan.prepare(base, tasks, "api", CONFIG)

    def test_price_threshold_and_enum(self):
        node = e2e_plan._parse("quantity * 10 + (5 if zone == 'west' else 0)")
        self.assertEqual(e2e_plan._value(node, {"quantity": 3, "zone": "west"}), 35)
        self.assertEqual(e2e_plan._value(node, {"quantity": 3, "zone": "east"}), 30)


class EndToEnd(unittest.TestCase):
    setUpClass = classmethod(test_qa.Browser.setUpClass.__func__)
    setUp = test_runs.Runs.setUp
    report = test_runs.Runs.report
    repair = test_runs.Runs.repair
    approve_combined = test_runs.Runs.approve_combined

    def run_pair(self, page=PAGE, server=SERVER, mode="ok"):
        base = self.s.home.parent
        (base / "api/openapi.json").write_text(json.dumps(document()))
        (base / "api/server.py").write_text(server)
        (base / "ui/index.html").write_text(page)
        tool = {
            "id": "suite",
            "argv": [sys.executable, "-c", "pass"],
            "integration": True,
            "required": True,
            "timeout": 45,
            "expected": "Local tests",
            "e2e": CONFIG,
        }
        catalog.approve(self.s, "api", {"project": "api", "tools": [tool], "revision": 0})
        self.approve_combined("ui", "pass")
        for alias in ("api", "ui"):
            task = self.s.create("R", alias, alias, "edit", "write", paths=["states"])
            self.report(task, mode if alias == "api" else "ready")
        return integration.advance(self.s, "R", background=False)

    def test_http_contract_and_business_rule_then_scoped_repair(self):
        failed = self.run_pair(mode="broken")
        self.assertEqual(failed["state"], "FAIL", failed)
        self.assertEqual([c["state"] for c in failed["checks"]], ["PASS", "PASS"])
        observation = failed["e2e"]["api"]
        self.assertEqual({e["kind"] for e in observation["examples"]}, {"schema", "business"})
        with self.assertRaises(ValueError):
            jobs.confirm_integration(self.s, "R", None, run_id=failed["id"])
        passed = self.repair(failed, stage=observation["targets"]["api/states"], automatic=True)
        self.assertTrue(integration_review.full_pass(passed), passed)
        current = passed["e2e"]["api"]
        self.assertEqual(observation["plan_sha256"], current["plan_sha256"])
        self.assertNotEqual(observation["build_id"], current["build_id"])
        self.assertEqual(current["cases"], 3)
        self.assertEqual(request_metrics(self.s, "R")["coordination"]["e2e_checks"], 2)
        for key in ("inputs", "expected", "outputs_sha256", "build_id", "targets", "plan_sha256"):
            invalid = deepcopy(passed)
            del invalid["e2e"]["api"][key]
            self.assertFalse(integration_review.full_pass(invalid))
        del passed["e2e"]
        self.assertFalse(integration_review.full_pass(passed))
        self.assertFalse(list(self.s.home.glob("e2e-*")))

    def test_browser_detects_wrong_render(self):
        run = self.run_pair(
            page=PAGE.replace("textContent=amount", "textContent=quantity===3?0:amount")
        )
        self.assertEqual(run["state"], "FAIL", run)
        issue = run["e2e"]["api"]["examples"][0]
        self.assertEqual(
            (issue["kind"], issue["expected"], issue["actual"]), ("display", "45", "0")
        )

    def test_request_mismatch_blocks_even_if_render_matches_api(self):
        run = self.run_pair(page=PAGE.replace("{quantity}", "{quantity:1}"))
        self.assertEqual(run["state"], "FAIL", run)
        self.assertIn("request", {e["kind"] for e in run["e2e"]["api"]["examples"]})

    def test_unverified_response_build_blocks_confirmation(self):
        server = SERVER.replace(
            'os.environ["ORK_QA_BUILD"]',
            '"wrong" if self.command=="POST" else os.environ["ORK_QA_BUILD"]',
        )
        run = self.run_pair(server=server)
        self.assertEqual(run["state"], "ERROR", run)
        self.assertFalse(integration_review.full_pass(run))

    def test_external_browser_request_is_blocked(self):
        run = self.run_pair(page='<img src="http://127.0.0.1:1/offsite">' + PAGE)
        self.assertEqual(run["state"], "ERROR", run)
        self.assertIn("diblokir", run["error"])

    def test_manual_plan_does_not_start_server(self):
        with patch("ork.e2e_browser.run") as launch:
            for alias in ("api", "ui"):
                task = self.s.create("R", alias, alias, "edit", "write", paths=["states"])
                self.report(task)
            run = integration.run(
                self.s, "R", {a: [sys.executable, "-c", "pass"] for a in ("api", "ui")}
            )
        self.assertNotIn("e2e", run)
        launch.assert_not_called()

    def test_tampered_server_input_never_passes(self):
        changed = SERVER.replace(
            "        value=quantity*15",
            '        Path("states").write_text("tampered")\n        value=quantity*15',
        )
        run = self.run_pair(server=changed)
        self.assertEqual(run["state"], "ERROR", run)
        self.assertIn("input server berubah", run["error"])
        self.assertFalse(integration_review.full_pass(run))
        self.assertEqual((self.s.home.parent / "api/states").read_text(), "awal")
        self.assertFalse(list(self.s.home.glob("e2e-*")))

    def test_duplicate_json_keys_are_not_normalized_to_pass(self):
        duplicate = SERVER.replace(
            'self.send(json.dumps({"bill":{"rows":[{"amount":value}]}}),"application/json")',
            """self.send('{"bill":null,"bill":{"rows":[{"amount":%d}]}}' % value,"application/json")""",
        )
        run = self.run_pair(server=duplicate)
        self.assertEqual(run["state"], "FAIL", run)
        self.assertEqual(run["e2e"]["api"]["mismatches"], 3)
        self.assertEqual(run["e2e"]["api"]["examples"][0]["kind"], "schema")

    def test_http_error_instead_of_json(self):
        run = self.run_pair(
            server=SERVER.replace(
                "self.send_response(200)",
                'self.send_response(422 if self.command=="POST" else 200)',
            )
        )
        self.assertEqual(run["state"], "FAIL", run)
        issue = run["e2e"]["api"]["examples"][0]
        self.assertEqual((issue["kind"], issue["actual"]), ("http", 422))
