"""Validate current task evidence, including pinned upstream results, without writing."""

import hashlib
import json
import subprocess
from collections import deque
from pathlib import Path

from . import catalog_data, probe_files, report_contracts, review_records, testplan, worktrees
from .common import need
from .snapshots import _write_snapshot, checkout_changes
from .testplan import plan

INVALID = (OSError, ValueError, subprocess.SubprocessError)


def _attempt(s, task):
    a = s.one("SELECT * FROM sessions WHERE id=? AND task_id=?", task["attempt_id"], task["id"])
    need(a["ack"] == a["brief_rev"], "Baca assignment dan ack revisi terbaru.")
    return a


def _input(s, task, selected):
    a = _attempt(s, task)
    grant = s.one("SELECT * FROM grants WHERE task_id=?", task["id"])
    root = Path(a["root"])
    project = s.project(task["project"])
    need(
        a["root"] == grant["checkout"]
        and a["base_sha"] == grant["base_sha"] == s.project_base(task["project"])
        and root == s.home / "checkouts" / task["id"],
        "Basis atau salinan berubah.",
    )
    if project["kind"] == "git":
        need(not worktrees._changes(Path(project["root"])), "Basis sumber berubah.")
    paths = json.loads(grant["paths"])
    need(
        checkout_changes(s, task, root, a["base_sha"], paths)["ok"],
        "Isi salinan di luar cakupan.",
    )
    return {
        "task_id": task["id"],
        "attempt_id": a["id"],
        "revision": a["brief_rev"],
        "project": task["project"],
        "job": task["job"],
        "base_sha": a["base_sha"],
        "paths": paths,
        "content_hash": probe_files.fingerprint(root),
        "plan_version": selected["version"],
        "plan_hash": selected["hash"],
    }


def _qa_input(s, task):
    link = testplan.qa_worker(s, task["id"])
    if not link:
        return {}
    qa = s.task(link["qa_id"])
    need(qa["state"] in ("running", "review", "done"), "Tunggu QA yang ditunjuk.")
    actor = _attempt(s, qa)
    return {"qa_task_id": qa["id"], "qa_attempt_id": actor["id"], "qa_revision": actor["brief_rev"]}


def reference(s, task):
    link = testplan.qa_owner(s, task["id"])
    if not link:
        return None
    owner = s.task(link["owner"])
    need(
        link["snapshot"] and owner["state"] in ("running", "review", "done"),
        "Tunggu penulis memanggil ready_for_qa.",
    )
    snap = json.loads(link["snapshot"])
    current = _input(s, owner, plan(s, owner["id"]))
    need(
        all(snap[k] == v for k, v in current.items())
        and probe_files.fingerprint(Path(snap["checkout"])) == current["content_hash"],
        "Salinan QA berubah. Minta penulis menyiapkan ulang.",
    )
    return snap


def _last_server(s, tid, scenario, *, before=None):
    """The first server run binds this scenario to the assembled tree, even across retries."""
    row = s.one(
        """SELECT body FROM verification_runs
           WHERE task_id=? AND scenario=? AND json_type(body,'$.server')='object'
             AND (? IS NULL OR rowid < (SELECT rowid FROM verification_runs WHERE id=?))
           ORDER BY rowid DESC LIMIT 1""",
        tid,
        scenario,
        before,
        before,
        optional=True,
    )
    return json.loads(row["body"]) if row else None


def _server_retry(tid, run):
    suffix = " --refine-from LAMA.json" if run.get("refines") else ""
    return f"ork qa {tid} PLAN.json --server SERVER.json{suffix}"


def _intact(s, record, current):
    need(
        current and all(record.get(k) == v for k, v in current.items()),
        "Isi, arahan, percobaan atau rencana berubah.",
    )
    if record.get("qa_attempt_id"):
        qa = _qa_input(s, s.task(record["task_id"]))
        need(qa and all(record.get(k) == v for k, v in qa.items()), "Percobaan QA berubah.")
        reference(s, s.task(qa["qa_task_id"]))
    if record.get("tool_ref"):
        catalog_data.check_ref(s, record["project"], record["tool_ref"])
    if record["kind"] == "qa" and record["state"] == "PASS" and record["mode"] != "manual":
        expected_build = current["content_hash"]
        if server := record.get("server"):
            _, pins = dependencies(s, s.task(record["task_id"]))
            need(pins == server["dependencies"], "Hasil prasyarat server QA berubah.")
            expected_build = server["build_hash"]
        else:
            # Older versions allowed a single-task pass to replace a combined failure.
            need(
                not _last_server(
                    s, record["task_id"], record["scenario_id"], before=record["run_id"]
                ),
                "Hasil satu tugas tidak mencakup salinan gabungan. Ulangi dengan --server.",
            )
        need(
            record.get("build_id") == expected_build and record.get("screenshots"),
            "Build atau PNG tidak cocok.",
        )
    if record.get("finished_at"):
        need(record.get("artifacts"), "Artefak belum lengkap.")
        for filename, expected in record["artifacts"].items():
            need(probe_files.artifact(s.home, filename) == expected, "Artefak berubah.")


def _latest(s, tid, scenario, manual):
    row = s.one(
        """SELECT body FROM verification_runs WHERE task_id=? AND scenario=?
      AND (json_extract(body,'$.mode')='manual')=? ORDER BY rowid DESC LIMIT 1""",
        tid,
        scenario,
        manual,
        optional=True,
    )
    return json.loads(row["body"]) if row else None


def _check(s, row, current):
    if row and row["state"] != "RUNNING":
        try:
            need(
                row.get("finished_at") and row.get("report_path") in row.get("artifacts", {}),
                "Laporan tes belum lengkap.",
            )
            if row["state"] == "PASS":
                need(
                    row.get("actual")
                    and row.get("cases")
                    and all(c.get("state") == "PASS" for c in row["cases"])
                    and (row.get("mode") == "manual" or row.get("exit_code") == 0),
                    "Kasus lulus belum terbukti.",
                )
            _intact(s, row, current)
        except INVALID as exc:
            return dict(
                row,
                recorded_state=row["state"],
                state="STALE",
                cause="stale",
                problem=probe_files.safe(str(exc)),
            )
    return row


def summary(s, task):
    tid = task["id"]
    selected = plan(s, tid)
    result = {
        "task_id": tid,
        "plan": testplan.public(selected),
        "criteria": [],
        "blockers": [],
        "input": None,
    }
    if not selected:
        return result
    criteria = list(selected["scenarios"])
    for row in s.rows(
        """SELECT DISTINCT scenario FROM verification_runs
                         WHERE task_id=? AND scenario LIKE 'qa-%' AND json_extract(body,'$.kind')='qa'""",
        tid,
    ):
        if not any(item["id"] == row["scenario"] for item in criteria):
            criteria.append(
                {
                    "id": row["scenario"],
                    "kind": "qa",
                    "required": True,
                    "expected": "QA langsung dengan langkah yang sama",
                    "ad_hoc": True,
                }
            )
    if not criteria:
        return result
    try:
        result["input"] = _input(s, task, selected)
    except INVALID as exc:
        result["input_problem"] = str(exc)
    measured_by_name = {
        item["id"]: _check(s, _latest(s, tid, item["id"], False), result["input"])
        for item in criteria
    }
    # A failed or stale refinement must keep both blockers pointing at the same retry.
    servers = {
        item["id"]: prior
        for item in criteria
        if item["kind"] == "qa" and (prior := _last_server(s, tid, item["id"]))
    }
    refinements = {
        record["refines"]["run_id"]: record for record in servers.values() if record.get("refines")
    }
    # Only current, passing evidence can replace an ad-hoc preflight failure.
    replaced = {
        record["refines"]["run_id"]: record["run_id"]
        for record in measured_by_name.values()
        if record and record["state"] == "PASS" and record.get("refines")
    }
    for item in criteria:
        name = item["id"]
        measured = measured_by_name[name]
        if item.get("ad_hoc") and measured and measured["run_id"] in replaced:
            result.setdefault("refinements", {})[measured["run_id"]] = replaced[measured["run_id"]]
            continue
        observed = _check(s, _latest(s, tid, name, True), result["input"])
        latest = observed if item["kind"] == "manual" else measured
        state = latest["state"] if latest else "PENDING"
        peer = testplan.qa_worker(s, tid) if item["kind"] == "qa" else None
        retry = f"ork verify run {peer['qa_id'] if peer else tid} {name}"
        if item.get("ad_hoc"):
            retry = f"ork qa {tid} PLAN.json · gunakan rencana semula"
        if measured and (prior := refinements.get(measured["run_id"]) or servers.get(name)):
            retry = _server_retry(tid, prior)
        if item["kind"] == "manual":
            retry = f"ork verify manual {tid} {name} PASS 'Hasil yang diamati'"
        if item["required"] and state != "PASS":
            result["blockers"].append(f"{name} · {state} · {retry}")
        result["criteria"].append(
            {
                "id": name,
                "required": item["required"],
                "expected": item["expected"],
                "state": state,
                "automatic": measured,
                "manual": observed,
                "retry": retry,
            }
        )
    return result


def require(s, task):
    if task["mode"] == "read":
        link = testplan.qa_owner(s, task["id"])
        if not link:
            return
        owner = s.task(link["owner"])
        names = {c["id"] for c in plan(s, owner["id"])["scenarios"] if c["kind"] == "qa"}
        blocked = [
            c["retry"]
            for c in summary(s, owner)["criteria"]
            if c["id"] in names and c["required"] and c["state"] != "PASS"
        ]
    else:
        blocked = summary(s, task)["blockers"]
    need(not blocked, "Verifikasi wajib belum lulus atau berubah. " + " | ".join(blocked))


def _write_result(s, task, report_id=None, *, consumer=None):
    # A pinned input must remain readable by its own consumer during correction.
    # Final acceptance and integration never exclude a consumer.
    report_contracts.require_agreement(s, task, consumer=consumer)
    return verified_report(s, task, report_id)


def verified_report(s, task, report_id=None):
    result, payload = _write_snapshot(s, task, report_id)
    require(s, task)
    review_records.require_pass(s, task, result, payload)
    return result, payload


def _dependency_chain(s, task):
    """Validate upstream states, including a cancellation after an intermediate review."""
    direct = json.loads(task["depends"])
    pending = deque(direct)
    seen = set()
    reviewed = []
    while pending:
        tid = pending.popleft()
        if tid in seen:
            continue
        seen.add(tid)
        dep = s.task(tid)
        if dep["request_id"] != task["request_id"]:
            need(dep["state"] == "done", "Tunggu dependensi")
            continue
        pinned = dep["mode"] == "write" and s.one(
            "SELECT 1 FROM dependency_reviews WHERE task_id=?", tid, optional=True
        )
        need(dep["state"] == "done" or (dep["state"] == "review" and pinned), "Tunggu dependensi")
        if pinned:
            reviewed.append((dep, tid in direct))
        pending.extend(json.loads(dep["depends"]))
    return reviewed


def dependencies(s, task):
    group, pins = [], []
    for upstream, _ in _dependency_chain(s, task):
        if upstream["project"] != task["project"]:
            continue
        result, payload = _write_result(s, upstream, consumer=task["id"])
        group.append(upstream)
        pins.append(
            {
                "task_id": upstream["id"],
                "report_id": result["report_id"],
                "digest": hashlib.sha256(payload).hexdigest(),
            }
        )
    return group, pins


def write_group(s, request_id):
    return s.rows(
        "SELECT * FROM tasks WHERE request_id=? AND mode='write' AND state!='cancelled' ORDER BY id",
        request_id,
    )


def group_digest(s, group, task_id=None, report_id=None):
    hashvalue = hashlib.sha256()
    for task in group:
        need(task["state"] in ("review", "done"), "Tunggu semua laporan lintas repo")
        # All same-request write dependencies are already included in this group.
        _dependency_chain(s, task)
        _, payload = _write_result(s, task, report_id if task["id"] == task_id else None)
        hashvalue.update(payload)
    return hashvalue.hexdigest()
