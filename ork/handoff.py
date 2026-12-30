"""Continue one stopped attempt in its original workspace after an operator preview."""

import hashlib
import json
from pathlib import Path

from . import dependencies, diff_publish, hc, reviews
from .common import clean, encode, need
from .sources import read_snapshot


def add_commands(commands):
    p = commands.add_parser("handoff", help="Tinjau dan lanjutkan tugas worker yang berhenti")
    p.add_argument("task_id")
    p.add_argument("--next", required=True, help="Langkah yang masih harus dikerjakan")
    p.add_argument("--confirm", help="Sidik jari pratinjau untuk meluncurkan worker pengganti")


def handle(s, a):
    if a.confirm is None:
        return preview(s, a.task_id, a.next)
    session = reserve(s, a.task_id, a.next, a.confirm)
    # Never retry or release on an ambiguous Core timeout.
    return hc.launch_worker(s, session)


def assignment(s, sid):
    row = s.one("SELECT body FROM handoffs WHERE session_id=?", sid, optional=True)
    return {"handoff": json.loads(row["body"])} if row else {}


def _workspace(s, task, old):
    tid, alias = task["id"], task["project"]
    project = s.project(alias)
    base = s.project_base(alias)
    need(base == old["base_sha"], "Basis proyek berubah. Periksa hasil lama.")
    if task["mode"] == "write":
        grant = s.one("SELECT * FROM grants WHERE task_id=?", tid)
        need(
            grant["checkout"] == old["root"] and grant["base_sha"] == base,
            "Izin tulis atau lokasi kerja berubah.",
        )
        view, _, edits, _ = diff_publish.preview(s, tid)
        need(
            not view.get("decision") and not view["violations"],
            " ".join(view["violations"]) or "Diff sudah diputuskan.",
        )
        return json.loads(grant["paths"]), [e.path for e in edits], view["fingerprint"]
    # An independent reviewer reads the writer's pinned output, not the source.
    target = reviews.target(s, {**task, "attempt_id": None})
    if target:
        root, digest = target["checkout"], target["digest"]
    else:
        root = project["root"]
        digest = base if project["kind"] == "folder" else read_snapshot(root)
    snapshot = s.one("SELECT digest FROM snapshots WHERE session_id=?", old["id"])
    need(old["root"] == root and snapshot["digest"] == digest, "Salinan baca berubah.")
    return [], [], digest


def _context(s, tid):
    rows = s.rows(
        """SELECT e.at,e.summary,c.detail,c.attempt_id FROM events e
           JOIN event_context c ON c.event_id=e.id
           WHERE e.task_id=? AND e.kind='running' AND c.detail IS NOT NULL
           ORDER BY e.id DESC LIMIT 5""",
        tid,
    )
    for row in rows:
        row.update(json.loads(row.pop("detail")))
    decisions = s.rows(
        """SELECT d.id, d.question, d.options, d.answer, d.status, o.custom_answer FROM decisions d
           LEFT JOIN decision_outcomes o ON o.decision_id=d.id
           WHERE d.task_id=? ORDER BY d.rowid""",
        tid,
    )
    for d in decisions:
        choices = json.loads(d.pop("options"))
        d["answer"] = d.pop("custom_answer") or next(
            (o["label"] for o in choices if o["id"] == d["answer"]), None
        )
    previous = s.one(
        """SELECT r.body FROM reports r
           LEFT JOIN code_review_rounds cr ON cr.report_id=r.id
           JOIN sessions a ON a.id=coalesce(r.attempt_id,cr.attempt_id)
           WHERE a.task_id=? ORDER BY r.rowid DESC LIMIT 1""",
        tid,
        optional=True,
    )
    report = json.loads(previous["body"]) if previous else None
    return {
        "progress": rows[::-1],
        "decisions": decisions,
        "last_report": {k: report[k] for k in ("report_id", "outcome", "summary", "checks", "gaps")}
        if report
        else None,
    }


def preview(s, task_id, next_steps):
    next_steps = clean(next_steps, 2000)
    task = s.task(task_id)
    need(
        task["state"] == "blocked" and task["attempt_id"],
        "Pilih tugas terhambat dengan sesi sebelumnya.",
    )
    old = s.one("SELECT * FROM sessions WHERE id=? AND task_id=?", task["attempt_id"], task_id)
    need(not old["active"], "Sesi lama masih aktif. Periksa pemulihan atau lepaskan sesi siaga.")
    need(
        not s.one("SELECT 1 FROM dependency_reviews WHERE task_id=?", task_id, optional=True),
        "Hasil dependensi sudah terikat.",
    )
    dependencies.dependency_results(s, task)
    paths, changed, digest = _workspace(s, task, old)
    context = _context(s, task_id)
    findings = []
    if task["mode"] == "write":
        findings = reviews.assignment(s, task).get("code_review", {}).get("findings", [])
    files = sorted(
        set(changed).union(
            (f["path"] for f in findings), *(p.get("files", []) for p in context["progress"])
        )
    )
    data = {
        "task_id": task_id,
        "project": task["project"],
        "mode": task["mode"],
        "revision": task["revision"],
        "previous_id": old["id"],
        "brief": old["brief"],
        "base_sha": old["base_sha"],
        "root": old["root"],
        "paths": paths,
        "changed_files": changed,
        "files": files,
        "reason": task["summary"],
        "findings": findings,
        "next_steps": next_steps,
        **context,
    }
    pin = hashlib.sha256(encode([s.instance, data, digest]).encode()).hexdigest()
    return {**data, "fingerprint": pin}


def reserve(s, task_id, next_steps, fingerprint):
    with s.tx():
        data = preview(s, task_id, next_steps)
        need(
            data.pop("fingerprint") == fingerprint, "Pratinjau berubah. Tinjau ulang serah terima."
        )
        # The intermediate state is never visible to queue consumers. A failed
        # reservation rolls back to the old blocked attempt with its report.
        s.sql("UPDATE tasks SET state='queued',attempt_id=NULL WHERE id=?", (task_id,))
        task = s.task(task_id)
        baseline = None
        if task["mode"] == "read":
            baseline = s.one(
                "SELECT digest FROM snapshots WHERE session_id=?", data["previous_id"]
            )["digest"]
        session = s._reserve_worker(
            task, data["revision"], Path(data["root"]), data["base_sha"], baseline, data["brief"]
        )
        s.sql(
            "INSERT INTO handoffs VALUES(?,?,?)", (session["id"], data["previous_id"], encode(data))
        )
        s.event(
            task_id,
            "handoff",
            f"Serah terima {data['previous_id']} → {session['id']}",
            "lead",
            detail={"files": data["files"]},
        )
    return session
