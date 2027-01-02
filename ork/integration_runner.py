"""One read-only Ork worker per approved combined test, across all aliases."""

import json

from . import scheduler
from .common import encode, need, uid

_PREFIX = "integration-runner:"


def binding(s, task):
    if task["job"] != "INTEGRATION" or task["mode"] != "read":
        return None
    row = s.one("SELECT value FROM metadata WHERE key=?", _PREFIX + task["id"], optional=True)
    return json.loads(row["value"]) if row else None


def assignment(s, task):
    spec = binding(s, task)
    if not spec:
        return {}
    return {"integration_runner": {k: spec[k] for k in ("parent", "refs", "writers", "refresh")}}


def pending(s, request, last):
    """The latest task for this parent owns the slot until it starts a run."""
    row = s.one(
        """SELECT t.id task_id,t.state task_state,q.error queue_error,m.value
           FROM tasks t JOIN metadata m ON m.key=? || t.id
           LEFT JOIN schedules q ON q.task_id=t.id AND q.revision=t.revision
           WHERE t.request_id=? AND t.job='INTEGRATION' ORDER BY t.rowid DESC LIMIT 1""",
        _PREFIX,
        request,
        optional=True,
    )
    if row:
        spec = json.loads(row.pop("value"))
        if spec["parent"] == (last and last["id"]):
            blocked = row["queue_error"] or row["task_state"] in ("blocked", "failed", "cancelled")
            return dict(
                row,
                request_id=request,
                state="BLOCKED" if blocked else "QUEUED",
                parent=spec["parent"],
                refs=spec["refs"],
                refresh=spec["refresh"],
            )
    return None


def writers(group):
    return {t["id"]: t["revision"] for t in group}


def enqueue(s, request, coordinator, group, digest, commands, parent, refresh, repairs):
    """Called inside the coordinator transaction. Never infer authority from a job label."""
    lead = s.lead()
    need(lead and lead["id"] == coordinator, "Sesi Claudia berubah.")
    spec = {
        "parent": parent,
        "refresh": refresh,
        "refs": {alias: rule["ref"] for alias, rule in commands.items()},
        "writers": writers(group),
        "digest": digest,
        "repairs": repairs,
        "coordinator": coordinator,
    }
    task = s.create(
        request,
        min(commands),
        uid("integration-"),
        "Jalankan tes gabungan dari assignment.integration_runner. Setelah ack, panggil "
        "execute_integration tanpa argumen sekali. Ork mencatat hasil dan menutup tugas. "
        "Jangan jalankan perintah sendiri, ubah berkas, menunggu atau mengirim laporan kedua.",
        job="INTEGRATION",
        planner_id=coordinator,
    )
    s.sql("INSERT INTO metadata VALUES(?,?)", (_PREFIX + task["id"], encode(spec)))
    scheduler.enqueue(s, task["id"], task["revision"], 50)


def validate(s, sid, task, spec, current, previous, digest=None):
    session = s.binding(sid)
    owner = pending(s, task["request_id"], previous)
    need(
        owner
        and owner["task_id"] == task["id"]
        and session["task_id"] == task["id"]
        and task["attempt_id"] == sid
        and task["state"] == "running"
        and session["ack"] == session["brief_rev"]
        and binding(s, task) == spec,
        "Penugasan tes berubah. Periksa sesi, ack dan putaran terbaru.",
    )
    need(
        writers(current) == spec["writers"] and (digest is None or digest == spec["digest"]),
        "Revisi atau isi salinan berubah sejak penjadwalan tes.",
    )


def finish(s, run):
    """Save the measured outcome, without trusting a worker's claim of success."""
    tid = run["runner_task_id"]
    task = s.task(tid)
    sid = run["runner_attempt_id"]
    if task["attempt_id"] != sid or task["state"] != "running":
        run["state"] = "STALE"
        return
    session = s.one("SELECT base_sha,active,ack,brief_rev FROM sessions WHERE id=?", sid)
    if not session["active"] or session["ack"] != session["brief_rev"]:
        run["state"] = "STALE"
    summary = f"Tes gabungan {run['id']} · {run['state']}"
    report = {
        "report_id": uid("execution-"),
        "outcome": "PASS" if run["state"] == "PASS" else "ISSUES",
        "summary": summary,
        "base_sha": session["base_sha"],
        "changed_files": [],
        "evidence": [],
        "gaps": [],
        "checks": [{"name": "Izin katalog saat memulai tes", "result": "PASS"}]
        + [
            {"name": c["project"], "result": "PASS" if c["state"] == "PASS" else "FAIL"}
            for c in run["checks"]
        ]
        + [
            {
                "name": f"Skenario otomatis {i}",
                "result": "PASS" if comparison.get("state") == "PASS" else "FAIL",
            }
            for i, comparison in enumerate(run.get("generated_scenarios", []), 1)
        ]
        + [
            {"name": f"E2E {alias}", "result": "PASS" if item.get("state") == "PASS" else "FAIL"}
            for alias, item in run.get("e2e", {}).items()
        ],
    }
    s.sql("INSERT INTO reports VALUES(?,?,?)", (report["report_id"], sid, encode(report)))
    s.change(tid, "done", summary, detail={"run_id": run["id"]})
