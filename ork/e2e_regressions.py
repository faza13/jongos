"""Durable, project-bound E2E examples promoted only after confirmed repair."""

import json

from .common import encode, need
from .e2e_plan import digest
from .recurring_checks import _identity


def _scope(s, backend, config, plan):
    return digest(
        [
            _identity(s, backend),
            _identity(s, config["frontend"]),
            config,
            [p["contract"] for p in [plan, *plan.get("steps", [])]],
        ]
    )


def _prefix(backend):
    return "e2e-regression:" + backend + ":"


def listing(s, backend):
    prefix = _prefix(backend)
    identity = digest(_identity(s, backend))
    rows = s.rows(
        "SELECT key,value FROM metadata WHERE substr(key,1,?)=? ORDER BY key", len(prefix), prefix
    )
    result = []
    for row in rows:
        case = json.loads(row["value"])
        if case["backend_identity"] != identity:
            continue
        need(
            row["key"] == prefix + case["id"]
            and case["id"] == digest([case["scope"], case["input"], case["expected"]]),
            "Bukti regresi e2e berubah.",
        )
        result.append(case)
    return result


def attach(s, backend, config, plan):
    scope = _scope(s, backend, config, plan)
    pages = [plan, *plan.get("steps", [])]
    bindings = {}
    for case in listing(s, backend):
        if case["scope"] != scope:
            continue
        # Compare JSON encodings to distinguish true from 1.
        rows = list(map(encode, plan["inputs"]))
        value = encode(case["input"])
        if value not in rows:
            need(len(rows) < 32, "Terlalu banyak regresi e2e.")
            plan["inputs"].append(case["input"])
            for page, expected in zip(pages, case["expected"], strict=True):
                page["expected"].append(expected)
            rows.append(value)
        i = rows.index(value)
        need(
            encode([p["expected"][i] for p in pages]) == encode(case["expected"]),
            "Nilai acuan regresi berubah.",
        )
        bindings[case["id"]] = i
    if bindings:
        plan["regressions"] = bindings
        plan["plan_sha256"] = digest(
            [config, {k: v for k, v in plan.items() if k not in ("plan_sha256", "targets")}]
        )


def promote(s, run):
    if not run.get("e2e") or not run.get("parent"):
        return
    for alias, plan in run["e2e"].items():
        config = run["automatic"][alias]["e2e"]
        scope = _scope(s, alias, config, plan)
        child = run
        saved = []
        while child.get("parent") and not child.get("refreshed_from"):
            prior = json.loads(
                s.one(
                    "SELECT body FROM integration_runs WHERE id=? AND request_id=?",
                    child["parent"],
                    run["request_id"],
                )["body"]
            )
            old = prior.get("e2e", {}).get(alias, {})
            if not (
                prior["state"] == "FAIL"
                and prior.get("repair")
                and old.get("plan_sha256") == plan["plan_sha256"]
            ):
                break
            for i in old.get("failed_indexes", []):
                row = plan["inputs"][i]
                expected = [p["expected"][i] for p in [plan, *plan.get("steps", [])]]
                key = digest([scope, row, expected])
                record = {
                    "id": key,
                    "scope": scope,
                    "input": row,
                    "expected": expected,
                    "backend_identity": digest(_identity(s, alias)),
                    "frontend": config["frontend"],
                    "operations": [p["operation"] for p in [config, *config.get("steps", [])]],
                    "failed_run": prior["id"],
                    "confirmed_run": run["id"],
                }
                if s.sql(
                    "INSERT OR IGNORE INTO metadata(key,value) VALUES(?,?)",
                    (_prefix(alias) + key, encode(record)),
                ).rowcount:
                    saved.append(key)
            child = prior
        if saved:
            s.event(
                None,
                "e2e_regressions",
                f"{alias} · {len(saved)} regresi e2e tersimpan",
                request_id=run["request_id"],
                detail={"run_id": run["id"], "ids": saved},
            )
