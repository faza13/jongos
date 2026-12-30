"""Read reviewed lab scenarios without loading the lab runner."""

import hashlib
import json

from .common import encode
from .recurring_checks import _identity as project_identity


def _digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def _identity(s, project):
    removed = s.one(
        "SELECT max(id) AS id FROM events WHERE kind='project_removed' AND summary=?", project
    )
    return _digest([project_identity(s, project), removed["id"]])


def _get(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", key)
    return json.loads(row["value"])


def regressions(s, project):
    rows = s.rows(
        "SELECT value FROM metadata WHERE key GLOB 'lab-review:*' AND json_extract(value,'$.project')=? ORDER BY rowid",
        project,
    )
    cases = {}
    identity = _identity(s, project) if rows else None
    for row in rows:
        item = json.loads(row["value"])
        if item["kind"] == "application" and item["identity"] == identity:
            cases[item["scenario_id"]] = item
    return list(cases.values())


def reviewed(s, project):
    result = []
    for item in regressions(s, project):
        record = _get(s, "lab:" + item["run_id"])
        plan = record["plan"]
        result.append(
            {
                "kind": "lab",
                "id": item["scenario_id"],
                "feature": item["feature_id"],
                "tool_ref": "lab." + item["run_id"],
                "expected": plan["steps"][-1]["expect"],
                "required": False,
                "paths": item["paths"],
                "jobs": [],
                "timeout": plan.get("timeout", 30),
            }
        )
    return result
