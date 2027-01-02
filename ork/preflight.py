"""One baseline per write task. It never contributes a verification PASS."""

import json
import re
import tempfile
import time
from pathlib import Path

from . import dev_environment, evidence, probe_files, testplan
from .common import encode, need, uid
from .snapshots import checkout_changes


def read(s, tid):
    row = s.one("SELECT value FROM metadata WHERE key=?", "preflight:" + tid, optional=True)
    return json.loads(row["value"]) if row else None


def _failed(result):
    if result.get("cause") != "behavior" or result.get("truncated"):
        return []
    names = re.findall(r"^(?:FAIL|ERROR): (.+)$", result.get("log", ""), re.MULTILINE)
    names.extend(
        c["name"]
        for c in result.get("cases", [])
        if c["state"] == "FAIL" and c["name"] != "unittest"
    )
    return sorted(set(names) - {"[disamarkan]"})


def classify(before, result):
    if (
        not before
        or before["state"] not in ("PASS", "FAIL")
        or result["state"] not in ("PASS", "FAIL")
    ):
        return "unmeasured"
    if before["state"] == "PASS":
        return "stable" if result["state"] == "PASS" else "regression"
    if result["state"] == "PASS":
        return "fixed"
    old, new = before.get("failed", []), _failed(result)
    if not old or not new:
        return "unresolved"
    return "regression" if set(new) - set(old) else "preexisting"


def compare(s, record):
    if record["kind"] != "command" or record["mode"] != "direct":
        return
    baseline = read(s, record["task_id"]) or {}
    before = baseline.get("scenarios", {}).get(record["scenario_id"])
    if (
        baseline.get("state") != "measured"
        or any(baseline.get(k) != record[k] for k in ("base_sha", "plan_hash"))
        or (
            before
            and before.get("environment", {}).get("signature")
            != record.get("environment", {}).get("signature")
        )
    ):
        before = None
    record["baseline_comparison"] = classify(before, record)


def _measure(s, task, session, report):
    tid = task["id"]
    selected = testplan.plan(s, tid)
    source = Path(session["root"])
    report.update(dev_environment.inspect(source))
    items = [
        i
        for i in (selected or {}).get("scenarios", [])
        if i["kind"] == "command"
        and i["required"]
        and not i.get("simulation")
        and i.get("preflight") is not False
    ]
    if not items:
        report.update(state="unmeasured", reason="Tidak ada perintah wajib yang memenuhi syarat.")
        return
    deadline = time.monotonic() + 45
    initial = evidence._input(s, task, selected)
    changes = checkout_changes(s, task, source, initial["base_sha"], initial["paths"])
    need(not changes["changed_files"], "Salinan sudah berubah sebelum pemeriksaan awal.")
    report.update(
        base_sha=initial["base_sha"],
        plan_hash=initial["plan_hash"],
        content_hash=initial["content_hash"],
    )
    for item in items:
        record = dict(initial, run_id=uid("b"))
        try:
            need(time.monotonic() < deadline, "Anggaran waktu pemeriksaan awal habis.")
            with tempfile.TemporaryDirectory(prefix="baseline-", dir=s.home) as directory:
                root = Path(directory) / task["project"]
                probe_files.copy(source, root, initial["content_hash"])
                result = dev_environment.execute(s, root, item, record, deadline=deadline)
            summary = {k: result[k] for k in ("state", "cause", "exit_code", "actual")}
            summary["failed"] = _failed(result)
        except evidence.INVALID as exc:
            summary = {
                "state": "ERROR",
                "cause": "environment",
                "actual": probe_files.safe(str(exc)),
            }
        report["scenarios"][item["id"]] = dict(summary, environment=record.get("environment", {}))
    current = s.task(tid)
    need(
        current["state"] == "running"
        and evidence._input(s, current, testplan.plan(s, tid)) == initial,
        "Tugas berubah saat pemeriksaan awal.",
    )
    report["state"] = (
        "measured"
        if any(c["state"] in ("PASS", "FAIL") for c in report["scenarios"].values())
        else "unmeasured"
    )


def start(s, task, session):
    key = "preflight:" + task["id"]
    pending = {
        "state": "unmeasured",
        "scenarios": {},
        "reason": "Pemeriksaan awal belum selesai atau terputus.",
    }
    report = {"scenarios": {}}
    if not s.sql(
        "INSERT OR IGNORE INTO metadata(key,value) VALUES(?,?)", (key, encode(pending))
    ).rowcount:
        return read(s, task["id"])
    try:
        _measure(s, task, session, report)
    except evidence.INVALID as exc:
        report.update(state="unmeasured", reason=probe_files.safe(str(exc)))
    with s.tx():
        s.sql("UPDATE metadata SET value=? WHERE key=?", (encode(report), key))
        s.event(task["id"], "preflight", "Pemeriksaan awal · " + report["state"], detail=report)
    return report
