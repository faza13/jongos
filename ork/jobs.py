import hashlib
import json
from pathlib import Path

from . import inbox, integration_review, integration_runner, report_contracts, reviews
from .common import clean, encode, need, slug
from .dependencies import dependency_results
from .evidence import _dependency_chain, _write_result, group_digest, require, write_group
from .snapshots import _validate_evidence, _write_snapshot, checkout_changes
from .sources import git

__all__ = [
    "Agent",
    "_dependency_chain",
    "_write_result",
    "_write_snapshot",
    "answer",
    "cancel",
    "checkout_changes",
    "confirm_integration",
    "dependency_results",
    "follow_up",
    "group_digest",
    "review",
    "review_dependency",
    "write_group",
]


def _require_read_report(body):
    """Check the same immutable fields before recording and when reading older reports."""
    need(not body["changed_files"], "Tugas baca hanya memeriksa. Gunakan changed_files=[].")
    if body["outcome"] == "BLOCKED":
        return
    need(
        body["evidence"] or any(c["result"] == "PASS" for c in body["checks"]),
        "Bukti kosong. Isi evidence dengan file, baris dan temuan atau sertakan cek lulus (PASS).",
    )
    need(
        body["outcome"] != "PASS" or all(c["result"] != "FAIL" for c in body["checks"]),
        "Tes gagal dalam laporan PASS",
    )


class Agent:
    def __init__(self, s, sid):
        self.s = s
        self.sid = sid

    def context(self, *states):
        a = self.s.binding(self.sid)
        t = self.s.task(a["task_id"])
        need(
            t["attempt_id"] == self.sid and (not states or t["state"] in states),
            "Percobaan atau status tidak cocok",
        )
        return a, t

    def assignment(self):
        from . import catalog_assignment, verify
        from .handoff import assignment as handoff_assignment
        from .memory import approved
        from .messages import peers
        from .profiles import assigned

        a, t = self.context()
        grant = self.s.one("SELECT paths FROM grants WHERE task_id=?", t["id"], optional=True)
        pending = t["state"] == "needs_decision" and self.s.one(
            "SELECT id FROM decisions WHERE attempt_id=? AND task_id=? AND status='open'",
            self.sid,
            t["id"],
            optional=True,
        )
        return {
            "task_id": t["id"],
            "request_id": t["request_id"],
            **report_contracts.policy(self.s, t["id"]),
            "peers": peers(self.s, t),
            "profile": assigned(self.s, t["id"]),
            "project_tools": catalog_assignment.assignment(self.s, t),
            "verification": verify.assignment(self.s, t),
            "project_memory": approved(self.s, t["project"]),
            "attempt_id": a["id"],
            "project": t["project"],
            "display_name": a["display_name"],
            "job": t["job"],
            "kind": self.s.project(t["project"])["kind"],
            "mode": t["mode"],
            "base_sha": a["base_sha"],
            "revision": a["brief_rev"],
            "brief": a["brief"],
            "state": t["state"],
            **({"inbox_decision_id": pending["id"]} if pending else {}),
            "paths": json.loads(grant["paths"]) if grant else [],
            "dependency_results": dependency_results(self.s, t),
            **reviews.assignment(self.s, t),
            **integration_review.assignment(self.s, t),
            **integration_runner.assignment(self.s, t),
            **handoff_assignment(self.s, self.sid),
        }

    def ack(self, revision):
        with self.s.tx():
            a, t = self.context("starting", "needs_decision", "running")
            need(type(revision) is int and revision == a["brief_rev"], "Revisi tidak cocok")
            need(
                t["state"] != "needs_decision" or a["ack"] != revision,
                "Tunggu keputusan akhir di Inbox sebelum melanjutkan tugas.",
            )
            if a["ack"] != revision:
                self.s.sql("UPDATE sessions SET ack=? WHERE id=?", (revision, self.sid))
                self.s.sql(
                    """UPDATE deliveries SET state='acked' WHERE target=? AND state!='cancelled'
                    AND NOT EXISTS (SELECT 1 FROM decision_messages m WHERE m.event_id=deliveries.event_id)
                    AND NOT EXISTS (SELECT 1 FROM messages m WHERE m.event_id=deliveries.event_id)""",
                    (self.sid,),
                )
                if t["state"] == "running":
                    from .steering import announce_receipts

                    # A steering ACK keeps the worker's current phase and progress intact.
                    announce_receipts(self.s, self.sid)
                else:
                    self.s.change(t["id"], "running", "Worker menerima tugas")
        if t["mode"] == "write" and revision == 1:
            from . import preflight

            return {"ack": revision, "preflight": preflight.start(self.s, t, a)}
        return {"ack": revision}

    def progress(self, phase, summary, files=None, checks=None):
        files = [] if files is None else files
        checks = [] if checks is None else checks
        for items in (files, checks):
            need(
                isinstance(items, list) and len(items) <= 30,
                "Gunakan daftar berisi maksimal 30 entri.",
            )
            for item in items:
                clean(item, 500)
        for path in files:
            need(
                not Path(path).is_absolute() and ".." not in Path(path).parts,
                "Gunakan path relatif proyek.",
            )
        with self.s.tx():
            _, t = self.context("running")
            self.s.sql("UPDATE tasks SET phase=? WHERE id=?", (clean(phase, 64), t["id"]))
            self.s.change(
                t["id"],
                "running",
                clean(summary, 500),
                detail={"phase": phase, "files": files, "checks": checks},
            )
        return {"ok": True}

    def request_decision(self, question, options, recommendation, **details):
        return inbox.request(self.s, self.sid, question, options, recommendation, **details)

    def submit_report(
        self,
        report_id,
        outcome,
        summary,
        base_sha,
        evidence,
        checks,
        gaps,
        changed_files,
        contracts=None,
    ):
        slug(report_id)
        report = {
            "report_id": report_id,
            "outcome": outcome,
            "summary": clean(summary, 50000),
            "base_sha": base_sha,
            "evidence": evidence,
            "checks": checks,
            "gaps": gaps,
            "changed_files": changed_files,
        }
        if contracts is not None:
            report["contracts"] = contracts
        need(outcome in ("PASS", "PARTIAL", "ISSUES", "BLOCKED"), "Hasil salah")
        need(
            all(isinstance(x, list) for x in (evidence, checks, gaps, changed_files)),
            "Daftar laporan tidak lengkap",
        )
        for item in evidence:
            need(
                isinstance(item, dict) and isinstance(item.get("line"), int) and item["line"] > 0,
                "Bukti perlu nomor baris",
            )
            clean(item.get("path"), 500)
            clean(item.get("finding"), 4000)
        for test in checks:
            need(
                isinstance(test, dict) and test.get("result") in ("PASS", "FAIL", "SKIP"),
                "Hasil cek tidak valid",
            )
            clean(test.get("name"), 500)
        for text in gaps + changed_files:
            clean(text, 2000)
        body = clean(encode(report), 128000)
        with self.s.tx():
            a, t = self.context()
            if integration_runner.binding(self.s, t):
                need(outcome == "BLOCKED", "Hasil tes dicatat otomatis oleh execute_integration.")
                need(
                    not self.s.one(
                        """SELECT 1 FROM integration_runs WHERE request_id=?
                       AND json_extract(body,'$.runner_attempt_id')=?""",
                        t["request_id"],
                        self.sid,
                        optional=True,
                    ),
                    "Tes gabungan sudah dimulai.",
                )
            if outcome == "PARTIAL":
                prior = self.s.one(
                    """SELECT r.body, c.attempt_id, json_extract(c.detail,'$.revision') revision
                       FROM events e JOIN event_context c ON c.event_id=e.id JOIN reports r
                         ON r.id=json_extract(c.detail,'$.report_id')
                       WHERE e.kind='partial_report' AND r.id=?""",
                    report_id,
                    optional=True,
                )
                if prior:
                    need(
                        prior == {"attempt_id": self.sid, "revision": a["brief_rev"], "body": body},
                        "ID laporan sudah dipakai.",
                    )
                    return {"checkpoint": report_id, "continue_work": True}
            old = self.s.one(
                "SELECT attempt_id,body FROM reports WHERE attempt_id=? OR id=?",
                self.sid,
                report_id,
                optional=True,
            )
            if old:
                need(old["attempt_id"] == self.sid, "ID laporan sudah dipakai. Gunakan ID baru.")
                need(old["body"] == body, "Laporan sudah diserahkan")
                return {"recorded": report_id}
            need(
                t["state"] == "running"
                and a["ack"] == a["brief_rev"]
                and a["base_sha"] == base_sha,
                "ACK atau SHA tidak cocok",
            )
            rules = report_contracts.policy(self.s, t["id"])
            report_contracts.validate(rules, report)
            if outcome == "PARTIAL":
                need(
                    t["mode"] == "write"
                    and gaps
                    and checks
                    and all(c["result"] == "PASS" for c in checks),
                    "PARTIAL khusus penulis dengan cek tahap lulus dan gaps yang masih harus diuji.",
                )
                _validate_evidence(Path(a["root"]), evidence)
                self.s.sql("INSERT INTO reports VALUES(?,NULL,?)", (report_id, body))
                self.s.change(
                    t["id"],
                    "running",
                    "PARTIAL · " + summary[:580],
                    "lead",
                    event_kind="partial_report",
                    detail={
                        "report_id": report_id,
                        "revision": a["brief_rev"],
                        "checks": [c["name"] for c in checks],
                        "gaps": gaps,
                        "files": changed_files,
                    },
                )
                return {"checkpoint": report_id, "continue_work": True}
            if outcome == "PASS":
                if t["mode"] == "write":
                    need(
                        checks and all(c["result"] == "PASS" for c in checks),
                        "Tes worker belum lulus. Lengkapi semua cek termasuk SKIP.",
                    )
                    report_contracts.check_final(self.s, t, rules, report)
                require(self.s, t)
            if t["mode"] == "write" and outcome in ("PASS", "BLOCKED"):
                from .folders import snapshot

                try:
                    digest = snapshot(Path(a["root"]))
                except (OSError, ValueError):
                    if outcome == "PASS":
                        raise
                    # Keep the report even if the inaccessible checkout is the blocker.
                    digest = "unavailable"
                self.s.sql(
                    "INSERT INTO metadata VALUES(?,?)",
                    ("submitted:" + report_id, digest),
                )
            if t["mode"] == "read":
                _require_read_report(report)
            elif outcome != "BLOCKED":
                need(
                    evidence
                    or any(
                        c["result"] == "PASS" or (outcome == "ISSUES" and c["result"] == "FAIL")
                        for c in checks
                    ),
                    "Sertakan bukti file atau hasil pemeriksaan yang lulus.",
                )
            if outcome != "BLOCKED":
                review = reviews.target(self.s, t) if outcome == "ISSUES" and evidence else None
                _validate_evidence(Path(a["root"]), evidence, review=review)
            self.s.sql("INSERT INTO reports VALUES(?,?,?)", (report_id, self.sid, body))
            detail = {
                "files": changed_files,
                "checks": [f"{c['name']} · {c['result']}" for c in checks],
            }
            if reviews.finish(self.s, t, report, detail):
                return {"recorded": report_id}
            self.s.change(
                t["id"],
                "blocked" if outcome == "BLOCKED" else "review",
                summary[:600],
                "lead",
                detail=detail,
            )
            report_contracts.announce(self.s, t)
            queued = reviews.enqueue(self.s, t, report)
        if queued:
            from .scheduler import drain

            drain(self.s)
        return {"recorded": report_id}


def review_dependency(s, task_id, report_id, verdict):
    """Pin the verified output for downstream work without completing final review."""
    from .scheduler import drain

    slug(report_id)
    verdict = clean(verdict, 1000)
    with s.tx():
        task = s.task(task_id)
        need(task["mode"] == "write" and task["state"] == "review", "Laporan tulis belum siap")
        dependency_results(s, task)
        _, payload = _write_result(s, task, report_id)
        previous = s.one(
            "SELECT report_id,verdict FROM dependency_reviews WHERE task_id=?",
            task_id,
            optional=True,
        )
        decision = {"report_id": report_id, "verdict": verdict}
        if previous:
            need(previous == decision, "Review dependensi sudah tercatat dengan catatan berbeda")
        else:
            # Independent writes also need a way to free a slot before the combined
            # check. Only direct dependents receive a reference to this checkout.
            waiting = s.rows(
                "SELECT mode,depends FROM tasks WHERE request_id=? AND state='queued'",
                task["request_id"],
            )
            need(
                any(
                    row["mode"] == "write" or task_id in json.loads(row["depends"])
                    for row in waiting
                ),
                "Tidak ada tugas tulis atau tugas terkait yang menunggu dalam permintaan ini",
            )
            s.sql(
                "INSERT INTO dependency_reviews(task_id,report_id,digest,verdict) VALUES(?,?,?,?)",
                (task_id, report_id, hashlib.sha256(payload).hexdigest(), verdict),
            )
            s.event(task_id, "dependency_review", verdict)
    drain(s)
    return {**task, "dependency_review": decision}


def _check_read(s, t, report_id):
    from .sources import read_snapshot

    a = s.one("SELECT * FROM sessions WHERE id=?", t["attempt_id"])
    body = json.loads(
        s.one("SELECT body FROM reports WHERE id=? AND attempt_id=?", report_id, a["id"])["body"]
    )
    root = Path(a["root"])
    plain = s.project(t["project"])["kind"] == "folder"
    need(root.resolve() == root, "Folder kerja berubah")
    if not plain:
        need(git(root, "rev-parse", "HEAD") == a["base_sha"], "SHA berubah")
    _require_read_report(body)
    _validate_evidence(root, body["evidence"])
    snapshot = s.one("SELECT digest FROM snapshots WHERE session_id=?", a["id"])
    current = s.project_base(t["project"]) if plain else read_snapshot(root)
    need(current == snapshot["digest"], "Checkout baca berubah selama pemeriksaan")
    return body


def _follow_up_investigation(s, task, report):
    """Closing a reader must not silently close an unresolved automatic failure."""
    from . import integration

    if report["outcome"] != "ISSUES" and not report["gaps"]:
        return
    request = task["request_id"]
    run = integration.latest(s, request)
    if (
        not run
        or not integration.matches_tasks(s, run, require_addition=False)
        or integration.confirmed(s, request)
        or not any(c["project"] == task["project"] and c["state"] == "FAIL" for c in run["checks"])
    ):
        return
    s.event(
        task["id"],
        "integration_follow_up",
        f"{request} · {run['id']} · {report['report_id']} · Tes gabungan masih gagal. "
        "Periksa tindak lanjut investigasi sebelum menutup permintaan.",
        "lead",
        detail={"run_id": run["id"], "report_id": report["report_id"]},
    )


def _delivery_ready(s, request, digest):
    from . import integration

    run = integration.latest(s, request)
    if not run or not run.get("git_projects"):
        return
    try:
        integration.require_delivery(s, run, digest)
    except (ValueError, OSError):
        # A local review can still finish if publication is no longer allowed.
        return
    projects = run["git_projects"]
    event = s.event(
        None,
        "delivery_ready",
        f"{request} · {run['id']} · Tes gabungan 100% PASS dan review akhir selesai. "
        f"Periksa pr_status dan lanjutkan PR/MR sesuai permintaan untuk {', '.join(projects)}.",
        "lead",
        request_id=request,
        detail={"run_id": run["id"], "projects": projects},
    )
    return {"event_id": event, "run_id": run["id"], "projects": projects}


def review(s, task_id, report_id, verdict):
    from .scheduler import drain

    slug(report_id)
    t = s.task(task_id)
    need(t["state"] == "review", "Laporan belum siap")
    if t["mode"] == "read":
        require(s, t)
        report = _check_read(s, t, report_id)
    ready = None
    with s.tx():
        need(s.task(task_id)["revision"] == t["revision"], "Revisi berubah")
        if t["mode"] == "write":
            group = write_group(s, t["request_id"])
            if len(group) > 1:
                entry = s.one(
                    "SELECT digest FROM integrations WHERE request_id=?",
                    t["request_id"],
                    optional=True,
                )
                need(
                    entry and entry["digest"] == group_digest(s, group, task_id, report_id),
                    "Tunggu konfirmasi tes gabungan",
                )
            else:
                dependency_results(s, t)
                _, payload = _write_result(s, t, report_id)
                s.sql(
                    "INSERT INTO metadata(key,value) VALUES(?,?)",
                    ("reviewed:" + task_id, hashlib.sha256(payload).hexdigest()),
                )
        else:
            report_contracts.require_agreement(s, t)
            dependency_results(s, t)
        s.change(task_id, "done", clean(verdict, 1000))
        if t["mode"] == "read":
            _follow_up_investigation(s, t, report)
        elif len(group) > 1 and all(m["state"] == "done" or m["id"] == task_id for m in group):
            ready = _delivery_ready(s, t["request_id"], entry["digest"])
    drain(s)
    result = s.task(task_id)
    if ready:
        result["delivery_ready"] = ready
    return result


def answer(s, did, revision, option=None, *, text=None):
    return inbox.answer(s, did, revision, option, text=text)


def follow_up(s, task_id, attempt_id, decision_id):
    return inbox.follow_up(s, task_id, attempt_id, decision_id)


def confirm_integration(
    s,
    request_id,
    checks,
    revision=None,
    *,
    run_id=None,
    coordinator=None,
    report_ids=None,
    verdict=None,
):
    from .integration import check_approval, latest, save_confirmation, verify_sources

    if coordinator is not None:
        need(run_id is not None, "Pilih hasil PASS otomatis terbaru.")
    need((checks is None) != (run_id is None), "Pilih bukti manual atau ID tes.")
    with s.tx():
        need(revision is None or s.revision() == revision, "Data berubah. Muat ulang panel.")
        group = write_group(s, request_id)
        need(len(group) > 1, "Diperlukan lebih dari satu tugas tulis")
        digest = group_digest(s, group)
        run = latest(s, request_id)
        need(not run or run["state"] != "RUNNING", "Tunggu tes yang sedang berjalan.")
        old = s.one("SELECT digest FROM integrations WHERE request_id=?", request_id, optional=True)
        if coordinator is None and run and run.get("required_reviewers") and not old:
            need(not integration_review.delegated(s, run), "Tunggu Claudia dan reviewer aktif.")
        if run_id is not None:
            need(
                run and run["id"] == run_id and run["digest"] == digest and run["state"] == "PASS",
                "Periksa hasil tes terbaru. Hanya PASS untuk revisi ini yang dapat dikonfirmasi.",
            )
            check_approval(s, run)
            verify_sources(s, run["tasks"])
            checks = f"Tes gabungan PASS · {run_id}"
            if coordinator is not None:
                lead = s.lead()
                need(lead and lead["id"] == coordinator, "Sesi Claudia berubah.")
                if run.get("confirmed_by") and old and old["digest"] == digest:
                    return {"request_id": request_id, "digest": digest}
                need(run.get("automatic"), "Pilih hasil PASS otomatis terbaru.")
                need(not old, "Tes gabungan sudah dikonfirmasi.")
                integration_review.validate(s, run, group, coordinator)
                integration_review.record(s, run, coordinator, report_ids, verdict)
                checks += " · Claudia dan reviewer · " + run["review_verdict"]
        checks = clean(checks, 1500)
        if not old or old["digest"] != digest:
            save_confirmation(s, request_id, digest, checks, run=run if run_id else None)
    return {"request_id": request_id, "digest": digest}


def cancel(s, task_id, revision):
    from . import hc, testplan

    with s.tx():
        t = s.task(task_id)
        need(
            not t["attempt_id"] or not hc.pending_refresh(s, t["attempt_id"]),
            "Selesaikan pembaruan worker terlebih dahulu.",
        )
        need(
            t["revision"] == revision and t["state"] not in ("done", "failed"),
            "Revisi usang atau tugas selesai",
        )
        if t["state"] != "cancelled":
            owner = testplan.required_qa_owner(s, task_id)
            need(
                not owner or owner["state"] in ("done", "cancelled", "failed"),
                "QA wajib masih diperlukan. Jika seluruh pekerjaan batal, batalkan penulis dahulu.",
            )
            s.change(task_id, "cancelled", "Dibatalkan oleh pengguna")
            s.sql(
                "UPDATE decisions SET status='cancelled' WHERE task_id=? AND status='open'",
                (task_id,),
            )
            s.sql(
                """UPDATE decisions SET status='cancelled' WHERE status='open' AND id IN
                   (SELECT decision_id FROM blocked_decisions WHERE attempt_id=?)""",
                (t["attempt_id"],),
            )
            s.sql("UPDATE deliveries SET state='cancelled' WHERE target=?", (t["attempt_id"],))
        sid = t["attempt_id"]
        if sid:
            s.sql(
                """INSERT OR IGNORE INTO metadata(key,value)
                   SELECT 'cancel_worker:'||id,'pending' FROM sessions
                   WHERE id=? AND task_id=? AND active""",
                (sid, task_id),
            )
    pending = bool(sid and hc.stop_cancelled(s, sid) == "cancel_pending")
    return {**s.task(task_id), "stop_pending": pending}
