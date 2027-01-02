"""Read reviewed lab scenarios without loading the lab runner."""

import hashlib
import json

from .common import encode
from .recurring_checks import _identity as project_identity


def _digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def _identity(s, project):
    return _review_identity(s, project, project_identity(s, project))


def _review_identity(s, project, pin):
    removed = s.one(
        "SELECT max(id) AS id FROM events WHERE kind='project_removed' AND summary=?", project
    )
    return _digest([pin, removed["id"]])


def _get(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", key)
    return json.loads(row["value"])


def rename_reviews(s, old, new):
    rows = _reviews(s, old)
    if not rows:
        return
    # Check both names against one filesystem snapshot. Never reapprove stale reviews.
    pin = project_identity(s, old)
    before = _review_identity(s, old, pin)
    ref, keys = json.loads(pin)
    after = _review_identity(s, new, encode([dict(ref, alias=new), keys]))
    for row in rows:
        item = json.loads(row["value"])
        if item.get("identity") == before:
            item.update(project=new, identity=after)
            s.sql("UPDATE metadata SET value=? WHERE key=?", (encode(item), row["key"]))


def _reviews(s, project):
    return s.rows(
        "SELECT key,value FROM metadata WHERE key GLOB 'lab-review:*' AND json_extract(value,'$.project')=? ORDER BY rowid",
        project,
    )


def regressions(s, project):
    rows = _reviews(s, project)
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
