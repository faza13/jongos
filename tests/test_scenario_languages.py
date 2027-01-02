"""Mixed discovery commands, optional runtime checks and contract boundaries."""

import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from ork import auto_scenarios as auto
from ork import probe_files, scenario_runners

PY = """from typing import TypedDict

class Input(TypedDict):
    days: int
    peak: bool
    zone: str

def price_quote(data: Input) -> dict:
    return {"cost": data["days"] + (2 if data["peak"] and data["days"] > 17 else 0)}
"""
TS = """interface Quote {cost: number}
export function priceQuote(zone: string, peak: boolean, days: number): Quote {
    return {cost: days + (peak && days > 17 ? 3 : 0)};
}
"""


def spec():
    def body(schema):
        return {"content": {"application/json": {"schema": schema}}}

    operation = {
        "operationId": "priceQuote",
        "requestBody": body({"$ref": "#/components/schemas/Input"}),
        "responses": {
            "200": body(
                {
                    "type": "object",
                    "properties": {"cost": {"type": "integer"}},
                    "required": ["cost"],
                }
            )
        },
    }
    return {
        "openapi": "3.0.3",
        "paths": {"/price": {"post": operation}},
        "components": {
            "schemas": {
                "Input": {
                    "type": "object",
                    "required": ["peak", "zone", "days"],
                    "properties": {
                        "peak": {"type": "boolean"},
                        "days": {"type": "integer", "minimum": 1, "maximum": 90},
                        "zone": {"type": "string", "enum": ["a", "b"]},
                    },
                }
            }
        },
    }


class Languages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.api = self.base / "api"
        self.web = self.base / "web"
        self.api.mkdir()
        self.web.mkdir()
        self.tasks = [
            {"project": alias, "files": [name], "task_id": alias}
            for alias, name in (("api", "pricing.py"), ("web", "cart.ts"))
        ]
        self.commands = {"api": {"argv": ["pytest", "-q"]}, "web": {"argv": ["node", "--test"]}}
        (self.api / "pricing.py").write_text(PY)
        (self.web / "cart.ts").write_text(TS)
        for folder in [self.api, self.web]:
            (folder / "openapi.json").write_text(json.dumps(spec()))

    def discover(self):
        return auto.discover(self.base, self.tasks, self.commands)

    def execute(self):
        plans = self.discover()
        self.assertEqual(len(plans), 1)
        measurements = {}
        for alias, tool in self.commands.items():
            prepared = auto.prepare(self.base, alias, plans)
            result = probe_files.command(self.base / alias, {**tool, "integration": True})
            self.assertEqual(result["state"], "PASS", result)
            self.assertGreater(result["suite_size"], 1, result)
            measurements.update(auto.collect(prepared))
        auto.compare(plans, measurements, dict.fromkeys(plans[0]["targets"], "abc"))
        return plans[0]

    def test_contract_without_shared_tests_maps_parameter_order_and_boundaries(self):
        (plan,) = self.discover()
        self.assertEqual(plan["seeds"], 0)
        self.assertEqual(
            plan["bindings"], {"api/pricing.py": "object", "web/cart.ts": ["zone", "peak", "days"]}
        )
        self.assertEqual(plan["frameworks"], {"api/pricing.py": "pytest", "web/cart.ts": "node"})
        for d in [1, 16, 17, 18, 90]:
            row = {"days": d, "zone": "b", "peak": True}
            i = plan["inputs"].index(row)
            self.assertEqual(auto._arguments(plan, "api/pricing.py")[i], [row])
            self.assertEqual(auto._arguments(plan, "web/cart.ts")[i], ["b", True, d])
        self.assertEqual(self.discover(), [plan])

    def test_contract_and_type_drift_excluded(self):
        for change in [
            {"type": "integer"},
            {"type": "integer", "minimum": 0, "maximum": 90},
            {"$ref": "https://invalid.example/number"},
        ]:
            new = spec()
            new["components"]["schemas"]["Input"]["properties"]["days"] = change
            (self.web / "openapi.json").write_text(json.dumps(new))
            self.assertFalse(self.discover())
        (self.web / "openapi.json").write_text(json.dumps(spec()))
        (self.web / "cart.ts").write_text(TS.replace("peak: boolean", "peak: number"))
        self.assertFalse(self.discover())
        (self.web / "cart.ts").write_text(TS)
        (self.api / "pricing.py").write_text(PY.replace("days: int", "days: bool"))
        self.assertFalse(self.discover())

    def test_changed_or_unsafe_schema_and_explicit_behavior(self):
        self.tasks[0]["files"].append("openapi.json")
        self.assertFalse(self.discover())
        self.tasks[0]["files"].pop()
        self.commands["web"]["behavior"] = {}
        self.assertFalse(self.discover())
        self.commands["web"].pop("behavior")
        for folder in [self.api, self.web]:
            (folder / "openapi.json").write_text(json.dumps(spec()).replace('"a"', '"token"'))
        self.assertFalse(self.discover())

    def test_identical_but_invalid_results_block_and_retest_cannot_rebind(self):
        (plan,) = self.discover()
        for key in ("bindings", "contract", "frameworks"):
            other = deepcopy(plan)
            other[key] = {}
            with self.assertRaises(ValueError):
                auto.pin([other], {"generated_scenarios": [plan]})
        values = {"0:" + p: [{"cost": False}] * len(plan["inputs"]) for p in plan["targets"]}
        auto.compare([plan], values, dict.fromkeys(plan["targets"], "abc"))
        self.assertEqual(plan["mismatches"], 0)
        self.assertEqual(plan["state"], "FAIL")
        self.assertEqual(set(plan["invalid_responses"].values()), {plan["cases"]})

    def test_pytest_and_node_literal_examples(self):
        (self.api / "pricing.py").write_text("def bill(days: int) -> int:\n    return days\n")
        (self.api / "test_bill.py").write_text(
            "from pricing import bill\ndef test_bill():\n    assert bill(1)==1\n    assert bill(5)==5\n"
        )
        (self.web / "cart.ts").write_text("export function estimate(days: number){ return days; }")
        (self.web / "cart.test.ts").write_text(
            'import {estimate} from "./cart.ts";\nassert.equal(estimate(1),1); assert.strictEqual(estimate(5),5);'
        )
        (plan,) = self.discover()
        self.assertIn([3], plan["inputs"])
        self.tasks[1]["files"].append("cart.test.ts")
        self.assertFalse(self.discover())
        self.tasks[1]["files"].pop()
        (self.web / "cart.ts").write_text(
            "export function estimate(days: number){ send(days); return days; }"
        )
        self.assertFalse(self.discover())

    def test_scoped_commands_and_incomplete_summaries(self):
        for cmd in [
            "pytest tests",
            "python -m pytest -k slow",
            "node --test a.js",
            "phpunit --filter price tests",
            "npm test",
            "phpunit",
        ]:
            self.assertFalse(auto._discovery(cmd.split()))
        self.assertTrue(auto._discovery(["python3", "-B", "-m", "pytest", "-q"]))
        self.assertTrue(auto._discovery(["php", "vendor/bin/phpunit", "tests"]))
        for summary in ["1 passed, 1 skipped in 0.01s", "2 passed in 0.03s\n2 passed in 1s", ""]:
            self.assertEqual(scenario_runners.suite_size(["pytest"], summary), 0)
        self.assertEqual(
            scenario_runners.suite_size(["phpunit", "tests"], "OK, but there were issues!"), 0
        )

    @unittest.skipUnless(shutil.which("pytest") and shutil.which("node"), "Needs pytest and Node")
    def test_execute_pytest_and_node(self):
        self.tasks[1]["files"] = ["cart.mjs"]
        (self.web / "cart.mjs").write_text(
            "export function priceQuote(zone,peak,days){return {cost:days};}"
        )
        (self.api / "test_bill.py").write_text("def test_bill():\n    assert True\n")
        (self.web / "cart.test.mjs").write_text(
            'import test from "node:test"; test("local",()=>{});'
        )
        plan = self.execute()
        self.assertGreater(plan["mismatches"], 0)
        self.assertEqual(plan["state"], "FAIL")

    @unittest.skipUnless(shutil.which("phpunit") and shutil.which("node"), "Needs PHPUnit and Node")
    def test_execute_phpunit_and_js_from_examples(self):
        self.tasks[0]["files"] = ["bill.php"]
        self.tasks[1]["files"] = ["cart.mjs"]
        self.commands["api"]["argv"] = ["phpunit", "--no-configuration", "tests"]
        (self.api / "tests").mkdir()
        (self.api / "bill.php").write_text("<?php\nfunction bill(int $days): int { return $days; }")
        (self.api / "tests" / "BillTest.php").write_text(r"""<?php
require_once dirname(__DIR__) . '/bill.php';
final class BillTest extends \PHPUnit\Framework\TestCase {
  public function testDays(): void {
    $this->assertSame(1, bill(1));
    $this->assertSame(5, bill(5));
  }
}""")
        (self.web / "cart.mjs").write_text("export function estimate(days){return days;}")
        (self.web / "cart.test.mjs").write_text("""import test from 'node:test';
import assert from 'node:assert/strict';
import {estimate} from './cart.mjs';
test('days',()=>{assert.equal(estimate(1),1);assert.equal(estimate(5),5);});""")
        self.assertEqual(self.execute()["state"], "PASS")

    @unittest.skipUnless(shutil.which("pytest") and shutil.which("node"), "Needs pytest and Node")
    def test_execute_typescript_contract_then_retest_same_cases(self):
        version = probe_files.command(self.web, {"argv": ["node", "--version"]})
        if int(version["log"].lstrip("v").split(".")[0]) < 24:
            self.skipTest("Requires native TypeScript discovery on Node 24+")
        (self.web / "cart.test.ts").write_text("""import test from "node:test";
import assert from "node:assert/strict";
import {priceQuote} from "./cart.ts";
test("low", () => assert.deepEqual(priceQuote("a", false, 1), {cost:1}));
""")
        (self.api / "test_price.py").write_text("""from pricing import price_quote
def test_regular():
    assert price_quote({"zone":"b","peak":False,"days":90}) == {"cost":90}
""")
        failed = self.execute()
        self.assertEqual(failed["state"], "FAIL")
        self.assertTrue(
            all(e["input"]["days"] > 17 and e["input"]["peak"] for e in failed["examples"])
        )
        for folder, pattern in [(self.api, "test_ork_*.py"), (self.web, "ork*.test.mjs")]:
            (module,) = folder.glob(pattern)
            module.with_suffix(".json").unlink()
            module.unlink()
        (self.web / "cart.ts").write_text(TS.replace("? 3", "? 2"))
        passed = self.execute()
        self.assertEqual(passed["state"], "PASS")
        self.assertEqual(passed["inputs"], failed["inputs"])

    def test_unsupported_neighbour_does_not_hide_valid_endpoint(self):
        for folder in (self.api, self.web):
            doc = spec()
            doc["paths"]["/other"] = {"post": {"operationId": "other", "requestBody": {}}}
            (folder / "openapi.json").write_text(json.dumps(doc))
        (plan,) = self.discover()
        self.assertEqual(plan["contract"]["route"], "/price")
        (self.api / "openapi.json").write_text('{"openapi":"3.0.1","paths":{},"paths":{}}')
        self.assertEqual(self.discover(), [])
