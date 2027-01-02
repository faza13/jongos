"""Static discovery and durable examples across real browser navigations."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from ork import catalog, e2e_plan, e2e_regressions, integration, integration_review, jobs, limits
from tests import test_qa, test_runs

FIRST = """<form method="post" action="/bill">
<input name="quantity" type="number"><button id="buy">Buy</button>
</form><output id="total" data-field="bill.amount"></output>
<a href="/pay.html" id="review">Review</a>
<script>
document.querySelector("form").onsubmit=async e=>{
 e.preventDefault();
 const quantity=Number(document.querySelector("input").value);
 const r=await fetch("/bill",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({quantity})});
 const amount=(await r.json()).bill.amount;
 sessionStorage.amount=amount;
 document.querySelector("output").textContent=amount;
};
</script>"""
SECOND = """<form method="post" action="/pay"><button id="submit">Pay</button></form>
<output id="paid"></output>
<script>
document.querySelector("form").onsubmit=async e=>{
 e.preventDefault();
 const amount=Number(sessionStorage.amount);
 const r=await fetch("/pay",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({amount})});
 document.querySelector("output").textContent=(await r.json()).paid;
};
</script>"""
SERVER = """import os,json
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit
class Site(BaseHTTPRequestHandler):
    def send(self,data,kind):
        self.send_response(200)
        self.send_header("X-Ork-Build",os.environ["ORK_QA_BUILD"])
        self.send_header("Content-Type",kind)
        self.end_headers()
        if self.command!="HEAD":
            self.wfile.write(data.encode())
    def do_GET(self):
        files={"/":"index.html","/pay.html":"pay.html","/review.html":"review.html","/confirm.html":"confirm.html"}
        root=Path(os.environ["ORK_INTEGRATION_ROOT"])/"ui"
        self.send((root/files[self.path]).read_text(),"text/html")
    do_HEAD=do_GET
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path=="/bill":
            result={"bill":{"amount":data["quantity"]*15}}
        else:
            paid=data["amount" if self.path=="/pay" else "paid"]
            if Path("states").read_text()=="legacy" and paid!=15:paid-=1
            result={"paid":paid}
        self.send(json.dumps(result),"application/json")
ThreadingHTTPServer(("127.0.0.1",urlsplit(os.environ["ORK_QA_ORIGIN"]).port),Site).serve_forever()
"""


def document():
    def obj(**props):
        return {"type": "object", "required": list(props), "properties": props}

    def body(schema):
        return {"content": {"application/json": {"schema": schema}}}

    def operation(name, inputs, outputs):
        return {
            "operationId": name,
            "requestBody": body(inputs),
            "responses": {"200": body(outputs)},
        }

    quantity = {"type": "integer", "minimum": 1, "maximum": 3}
    amount = {"type": "integer", "minimum": 1, "maximum": 45}
    bill = operation("invoice", obj(quantity=quantity), obj(bill=obj(amount=amount)))
    paths = {"/bill": {"post": bill}}
    for route in ("pay", "review", "confirm"):
        request = obj(amount=amount) if route == "pay" else obj(paid=amount)
        op = operation("payment" if route == "pay" else route, request, obj(paid=amount))
        op["x-ork-rules"] = {"paid": "quantity * 15"}
        paths["/" + route] = {"post": op}
    return {"openapi": "3.0.3", "paths": paths}


class Discovery(unittest.TestCase):
    approve_combined = test_runs.Runs.approve_combined

    def setUp(self):
        test_runs.Runs.setUp(self)
        self.root = self.s.home.parent
        self.approve_combined("api", "pass")
        self.approve_combined("ui", "pass")
        (self.root / "api/openapi.json").write_text(json.dumps(document()))
        (self.root / "api/server.py").write_text(SERVER)
        (self.root / "ui/index.html").write_text(FIRST)
        (self.root / "ui/pay.html").write_text(SECOND)

    def draft(self):
        return catalog.e2e_draft(self.s, "api", "ui")

    def test_draft_is_read_only_and_distinguishes_absent_business_rules(self):
        with patch("subprocess.Popen", side_effect=AssertionError):
            draft = self.draft()
            self.assertEqual(self.draft(), draft)
        self.assertEqual(draft["revision"], 1)
        config = draft["tools"][0]["e2e"]
        self.assertTrue(config["schema_only"])
        self.assertEqual(config["rules"], {})
        step = config["steps"][0]
        self.assertEqual(step["via"], "#review")
        self.assertEqual(step["carry"], {"amount": "bill.amount"})
        self.assertEqual(step["rules"], {"paid": "quantity * 15"})
        catalog.approve(self.s, "api", draft)
        with self.assertRaisesRegex(ValueError, "Pertahankan"):
            self.draft()

    def test_rejects_ambiguous_or_external_navigation_and_server(self):
        for html in [
            FIRST + FIRST,
            FIRST + '<a href="/more.html">More</a>',
            FIRST.replace("/pay.html", "https://example.org"),
            FIRST.replace('name="quantity"', 'name="amount"'),
        ]:
            (self.root / "ui/index.html").write_text(html)
            with self.assertRaises(ValueError):
                self.draft()
        (self.root / "ui/index.html").write_text(FIRST)
        (self.root / "api/server.js").write_text("throw Error()")
        with self.assertRaisesRegex(ValueError, "server"):
            self.draft()

    def test_rejects_wrong_carry_and_repeated_pages(self):
        config = self.draft()["tools"][0]["e2e"]
        tasks = [{"project": a, "task_id": a, "files": ["states"]} for a in ("api", "ui")]
        step = config["steps"][0]
        for carry in [{}, {"other": "bill"}, {"amount": "bill.rows[1].amount"}]:
            with self.assertRaises(ValueError):
                e2e_plan.prepare(
                    self.root, tasks, "api", dict(config, steps=[dict(step, carry=carry)])
                )
        for steps in [[step] * 4, [step, step], [dict(step, page="/")], [dict(step, via="*")]]:
            with self.assertRaises(ValueError):
                e2e_plan.validate(dict(config, steps=steps))


class Flow(unittest.TestCase):
    setUpClass = classmethod(test_qa.Browser.setUpClass.__func__)
    setUp = Discovery.setUp
    approve_combined = Discovery.approve_combined
    draft = Discovery.draft
    report = test_runs.Runs.report
    repair = test_runs.Runs.repair

    def begin(self, mode):
        draft = self.draft()
        self.config = draft["tools"][0]["e2e"]
        catalog.approve(self.s, "api", draft)
        for alias in ("api", "ui"):
            task = self.s.create("R", alias, alias, "edit", "write", paths=["states"])
            self.report(task, mode)
        return integration.advance(self.s, "R", background=False)

    def test_repair_promotes_all_failed_rows_only_after_confirmation(self):
        failed = self.begin("legacy")
        self.assertEqual(failed["state"], "FAIL", failed)
        data = failed["e2e"]["api"]
        self.assertEqual(data["mismatches"], 2)
        self.assertEqual(data["completed_steps"], 4)
        self.assertEqual(data["examples"][0]["step"], 2)
        self.assertEqual(data["examples"][0]["operation"], "payment")
        passed = self.repair(failed, stage=data["targets"]["api/states"], automatic=True)
        self.assertTrue(integration_review.full_pass(passed), passed)
        self.assertEqual(passed["e2e"]["api"]["completed_steps"], 6)
        changed = deepcopy(passed)
        changed["e2e"]["api"]["completed_steps"] -= 1
        self.assertFalse(integration_review.full_pass(changed))
        self.assertEqual(e2e_regressions.listing(self.s, "api"), [])
        jobs.confirm_integration(self.s, "R", None, run_id=passed["id"])
        cases = e2e_regressions.listing(self.s, "api")
        self.assertEqual({c["input"]["quantity"] for c in cases}, {2, 3})
        self.assertEqual({c["confirmed_run"] for c in cases}, {passed["id"]})
        with patch("ork.auto_scenarios._inputs", return_value=[[1], [2]]):
            plan = e2e_plan.prepare(self.root, passed["tasks"], "api", self.config)
        other = deepcopy(plan)
        e2e_regressions.attach(self.s, "api", self.config, plan)
        self.assertEqual(plan["inputs"], [{"quantity": n} for n in (1, 2, 3)])
        self.assertEqual(plan["steps"][0]["expected"][-1], {"paid": 45})
        self.assertEqual(set(plan["regressions"].values()), {1, 2})
        e2e_regressions.attach(self.s, "api", dict(self.config, submit="#different"), other)
        self.assertNotIn("regressions", other)
        limits.configure(self.s, {"max_workers": 6})
        for task in passed["tasks"]:
            jobs.review(self.s, task["task_id"], task["report_id"], "OK")
        for alias in ("api", "ui"):
            task = self.s.create("NEXT", alias, alias, "edit", "write", paths=["states"])
            self.report(task, "legacy")
        # The generator now covers only a passing row. Both saved failures must still run.
        with patch("ork.auto_scenarios._inputs", return_value=[[1]]):
            replay = integration.advance(self.s, "NEXT", background=False)
        self.assertEqual(replay["state"], "FAIL", replay)
        evidence = replay["e2e"]["api"]
        self.assertEqual(evidence["cases"], 3)
        self.assertEqual(set(evidence["regressions"]), {case["id"] for case in cases})
        self.assertEqual(set(evidence["regressions"].values()), set(evidence["failed_indexes"]))
        self.assertEqual(evidence["mismatches"], 2)

    def test_browser_does_not_inject_or_correct_second_payload(self):
        (self.root / "ui/pay.html").write_text(
            SECOND.replace("Number(sessionStorage.amount)", "15")
        )
        run = self.begin("ready")
        self.assertEqual(run["state"], "FAIL", run)
        data = run["e2e"]["api"]
        self.assertEqual(data["mismatches"], 2)
        self.assertIn(
            ("request", "payload", "/pay.html"),
            {(e["kind"], e["path"], e["page"]) for e in data["examples"]},
        )

    def test_four_pages_share_the_session_and_require_every_navigation(self):
        for current, following in [("pay", "review"), ("review", "confirm")]:
            page = self.root / f"ui/{current}.html"
            page.write_text(page.read_text() + f'<a id="next" href="/{following}.html">Next</a>')
            (self.root / f"ui/{following}.html").write_text(
                SECOND.replace("/pay", "/" + following).replace("{amount}", "{paid:amount}")
            )
        result = self.begin("ready")
        self.assertTrue(integration_review.full_pass(result), result)
        self.assertEqual(result["e2e"]["api"]["completed_steps"], 12)


class Access(unittest.TestCase):
    setUp = Discovery.setUp
    approve_combined = Discovery.approve_combined

    def test_node_entry_and_python_suite_suggestion_are_only_drafts(self):
        path = self.root / "api/server.py"
        path.rename(path.with_name("server.mjs"))
        config = catalog.e2e_draft(self.s, "api", "ui")["tools"][0]["e2e"]
        self.assertEqual(config["server"], ["node", "server.mjs"])
        path.with_name("server.mjs").rename(path)
        catalog.approve(self.s, "api", {"project": "api", "revision": 1, "tools": []})
        with self.assertRaisesRegex(ValueError, "integration"):
            catalog.e2e_draft(self.s, "api", "ui")
        (self.root / "api/test_api.py").write_text("raise RuntimeError")
        tool = catalog.e2e_draft(self.s, "api", "ui")["tools"][0]
        self.assertEqual(tool["argv"], ["python3", "-B", "-m", "pytest", "-q"])
        self.assertEqual(catalog.listing(self.s, "api")["tools"], [])

    def test_only_coordinator_gets_cross_project_mcp_actions(self):
        from ork import hc, mcp

        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.s.home, "test")["id"]
        query = mcp.tools(self.s, lead)["project_catalog"][1]
        self.assertEqual(
            query("e2e", project="api", frontend="ui"), catalog.e2e_draft(self.s, "api", "ui")
        )
        self.assertEqual(query("regressions", project="api")["cases"], [])
        task = self.s.create("R", "api", "api", "edit", "write", paths=["states"])
        sid = self.s.reserve(task["id"], 1)["id"]
        jobs.Agent(self.s, sid).ack(1)
        worker = mcp.tools(self.s, sid)["project_catalog"][1]
        for action in ("e2e", "regressions"):
            with self.assertRaisesRegex(ValueError, "Claudia"):
                worker(action, project="api", frontend="ui")
