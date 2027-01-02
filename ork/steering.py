"""Add guidance to the same worker without changing its assignment scope."""

import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path

from . import (
    conflicts,
    dependencies,
    folders,
    hc,
    report_contracts,
    semantics,
    snapshots,
    testplan,
    worktrees,
)
from .common import clean, need, slug


def receipt(s, attempt_id, message_id):
    return s.one(
        """SELECT st.message_id,st.attempt_id,st.revision,st.event_id,d.state,
                  a.task_id, a.ack AS acknowledged_revision,
                  json_extract(c.detail,'$.report_id') report_id
             FROM steering st JOIN sessions a ON a.id=st.attempt_id
             JOIN deliveries d ON d.target=a.id AND d.event_id=st.event_id
             LEFT JOIN event_context c ON c.event_id=st.event_id
             WHERE st.attempt_id=? AND st.message_id=?""",
        attempt_id,
        message_id,
    )


def _check_checkout(s, task, a, report_id):
    from . import handoff

    if task["mode"] == "read":
        handoff._workspace(s, task, a)
        return []
    tid = task["id"]
    grant = s.one("SELECT * FROM grants WHERE task_id=?", tid)
    project = s.project(task["project"])
    root = Path(a["root"])
    need(
        a["root"] == grant["checkout"]
        and root == s.home / "checkouts" / tid
        and root.resolve() == root
        and a["base_sha"] == grant["base_sha"] == s.project_base(task["project"]),
        "Salinan atau basis tugas berubah.",
    )
    paths = json.loads(grant["paths"])
    if project["kind"] == "git":
        source = Path(project["root"])
        common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
        need(
            worktrees._git(root, *common) == worktrees._git(source, *common)
            and not worktrees._changes(source).intersection(paths),
            "Asal worktree atau file sumber dalam cakupan berubah.",
        )
    diff = snapshots.checkout_changes(s, task, root, a["base_sha"], paths)
    need(diff["ok"], "Salinan melanggar cakupan tugas.")
    submitted = s.one(
        "SELECT value FROM metadata WHERE key=?", "submitted:" + report_id, optional=True
    )
    need(
        not submitted or submitted["value"] == folders.snapshot(root),
        "Isi salinan berubah sejak laporan. Periksa hasil sebelumnya.",
    )
    scopes = [row for row in conflicts.registered(s, request=task["request_id"]) if row[0] != tid]
    scopes.append((tid, project["root"], paths))
    for left, right, problem in conflicts.overlaps(scopes):
        need(tid not in (left, right), problem)
    return diff["changed_files"]


def _reopen(s, task, a, report_id, *, blocked=False, decision_id=None, reviewed_conflict=False):
    """Detach only the exact current report. The steer event keeps its audit link."""
    tid = task["id"]
    row = s.one(
        "SELECT body FROM reports WHERE id=? AND attempt_id=?", report_id, a["id"], optional=True
    )
    need(
        row and task["state"] == ("blocked" if blocked else "review"),
        "Laporan berubah. Periksa status dan report_id terbaru.",
    )
    if blocked:
        report = json.loads(row["body"])
        need(
            report["outcome"] == "BLOCKED"
            and report["report_id"] == report_id
            and report["base_sha"] == a["base_sha"],
            "Pilih laporan BLOCKED pada basis yang sama.",
        )
        link = s.one(
            """SELECT b.decision_id,d.status FROM blocked_decisions b JOIN decisions d ON d.id=b.decision_id
               WHERE b.report_id=? AND d.status!='cancelled' ORDER BY d.rowid DESC LIMIT 1""",
            report_id,
            optional=True,
        )
        need(
            (link and link["decision_id"]) == decision_id
            and (not link or link["status"] == "answered"),
            "Laporan terikat keputusan Inbox. Ikuti pilihan terbaru pengguna.",
        )
        need(
            not s.one(
                """SELECT 1 FROM decisions d LEFT JOIN metadata m ON m.key='qa_recheck:'||d.id
                   WHERE (d.attempt_id=? OR m.value=?) AND d.status IN ('open','answered')
                   UNION ALL SELECT 1 FROM deliveries WHERE target=? AND state NOT IN ('acked','cancelled')""",
                a["id"],
                tid,
                a["id"],
                optional=True,
            ),
            "Tunggu keputusan atau pesan sebelumnya selesai.",
        )
    need(
        not s.one(
            """SELECT 1 FROM dependency_reviews WHERE task_id=?
               UNION ALL SELECT 1 FROM tasks t, json_each(t.depends) dep
               WHERE dep.value=? AND t.attempt_id IS NOT NULL AND t.state!='cancelled'""",
            tid,
            tid,
            optional=True,
        ),
        "Hasil sudah terikat review dependensi.",
    )
    need(
        reviewed_conflict
        or not s.one(
            "SELECT 1 FROM code_review_rounds WHERE report_id=? OR review_task_id=?",
            report_id,
            tid,
            optional=True,
        ),
        "Laporan terikat putaran review kode. Gunakan alur reviewer independen.",
    )
    need(
        not testplan.qa_worker(s, tid) and not testplan.qa_owner(s, tid),
        "Hasil terikat tahap QA terpisah. Periksa alur QA.",
    )
    need(
        not s.one(
            "SELECT 1 FROM verification_runs WHERE task_id=? AND json_extract(body,'$.state')='RUNNING'",
            tid,
            optional=True,
        ),
        "Tunggu verifikasi tugas selesai.",
    )
    if task["mode"] == "write":
        need(
            not s.one(
                """SELECT 1 FROM integrations WHERE request_id=?
                   UNION ALL SELECT 1 FROM integration_runs r, json_each(r.body,'$.tasks') t
                   WHERE r.request_id=? AND json_extract(t.value,'$.report_id')=?""",
                task["request_id"],
                task["request_id"],
                report_id,
                optional=True,
            ),
            "Hasil sudah dipakai tes gabungan. Periksa alur revisi workflow.",
        )
    dependencies.dependency_results(s, task)
    changed = _check_checkout(s, task, a, report_id)
    if blocked:
        need(
            sorted(changed) == sorted(report["changed_files"]),
            "Daftar file berubah sejak laporan BLOCKED.",
        )
    s.sql("UPDATE reports SET attempt_id=NULL WHERE id=?", (report_id,))


def steer(s, sid, task_id, attempt_id, message_id, message, report_id=None):
    need(not s.binding(sid)["task_id"], "Hanya koordinator boleh meneruskan pesan.")
    return _send(s, sid, task_id, attempt_id, message_id, message, report_id)


def resolve_conflict(
    s, sid, task_id, attempt_id, report_id, peer_task_id, peer_report_id, evidence, correction
):
    """Request a correction from one author. Neither report is approved by this action."""
    need(not s.binding(sid)["task_id"], "Hanya Claudia dapat menangani konflik.")
    peer = {
        "peer_task_id": slug(peer_task_id),
        "peer_report_id": slug(peer_report_id),
        "evidence": clean(evidence, 600),
        "correction": clean(correction, 900),
    }
    key = "conflict-" + hashlib.sha256(slug(report_id).encode()).hexdigest()[:24]
    message = (
        f"Pembanding {peer_task_id} / {peer_report_id}. Bukti: {peer['evidence']}\n"
        f"Koreksi teknis: {peer['correction']}"
    )
    with hc.worker_lock(s):
        return _send(s, sid, task_id, attempt_id, key, message, report_id, conflict=peer)


def _check_conflict(s, task, conflict):
    from . import evidence, handoff

    peer = s.task(conflict["peer_task_id"])
    rid = conflict["peer_report_id"]
    tid = task["id"]
    need(
        peer["id"] != tid
        and peer["request_id"] == task["request_id"]
        and peer["state"] in ("review", "done")
        and task["state"] == "review"
        and s.one(
            "SELECT 1 FROM reports WHERE id=? AND attempt_id=?",
            rid,
            peer["attempt_id"],
            optional=True,
        ),
        "Periksa dua laporan aktif dari tugas berbeda dalam permintaan yang sama.",
    )
    for item in (task, peer):
        need(
            item["job"] != "INTEGRATION"
            and not item["slice_id"].startswith("review-integration-")
            and not testplan.qa_owner(s, item["id"])
            and not s.one(
                "SELECT 1 FROM code_review_rounds WHERE review_task_id=?", item["id"], optional=True
            ),
            "Gunakan alur QA, review atau tes gabungan terkait.",
        )
    need(
        not s.one(
            """SELECT 1 FROM events e JOIN event_context c ON c.event_id=e.id
            WHERE e.kind='conflict_revision' AND e.task_id IN (?,?)
            AND json_extract(c.detail,'$.peer_task_id') IN (?,?)""",
            tid,
            peer["id"],
            tid,
            peer["id"],
            optional=True,
        ),
        "Pasangan sudah dikoreksi. Periksa bukti baru atau lakukan investigasi independen.",
    )
    dependencies.dependency_results(s, peer)
    if peer["mode"] == "read":
        session = s.one(
            "SELECT * FROM sessions WHERE id=? AND task_id=?", peer["attempt_id"], peer["id"]
        )
        handoff._workspace(s, peer, session)
    else:
        evidence.verified_report(s, peer, rid)
    conflicts, _ = report_contracts.comparisons(s, task)
    matched = next(
        (p for p in semantics.for_task(s, task) if rid in (p["first_report"], p["second_report"])),
        None,
    )
    semantic = matched and matched["verdict"] == "conflict"
    need(
        not matched or semantic or any(c["peer_report_id"] == rid for c in conflicts),
        "Nilai kedua laporan lewat assess_semantics dan pastikan bukti konflik cukup.",
    )
    if task["mode"] == "write" and (semantic or any(c["peer_report_id"] == rid for c in conflicts)):
        evidence.verified_report(s, task)
        return True
    return False


def resume_blocked(s, sid, task_id, attempt_id, report_id, diagnosis, *, decision_id=None):
    """One revision per report, whether delivered immediately or after an Inbox receipt."""
    if decision_id is None:
        need(sid and not s.binding(sid)["task_id"], "Hanya Claudia dapat memulihkan worker.")
    key = "blocked-" + hashlib.sha256(slug(report_id).encode()).hexdigest()[:20]
    with hc.worker_lock(s):
        return _send(
            s,
            sid,
            task_id,
            attempt_id,
            key,
            diagnosis,
            report_id,
            recovery=True,
            decision_id=decision_id,
        )


def resume_qa(
    s, task_id, report_id, message_id, message, *, expected_target=None, expected_turn=None
):
    """Manual QA fallback with the Monitor's terminal and turn checks."""
    # Never reopen a report while the same idle worker is being closed or refreshed.
    with hc.worker_lock(s):
        task = s.task(slug(task_id))
        sid = task["attempt_id"]
        need(task["job"] == "QA" and sid, "Pilih tugas QA dengan sesi aktif.")
        if expected_target is not None or expected_turn is not None:
            candidate = hc.release_candidate(s, sid)
            need(
                candidate
                and candidate["task_state"] == "blocked"
                and candidate["report_id"] == report_id
                and expected_target == hc.release_target(candidate)
                and type(expected_turn) is int
                and expected_turn > 0,
                "Sesi atau laporan QA berubah. Segarkan Monitor.",
            )
        return _send(
            s, None, task_id, sid, message_id, message, slug(report_id), expected_turn=expected_turn
        )


def _send(
    s,
    sid,
    task_id,
    attempt_id,
    message_id,
    message,
    report_id,
    *,
    expected_turn=None,
    conflict=None,
    recovery=False,
    decision_id=None,
):
    """Persist once. A transport receipt is not an acknowledgement by the worker."""
    clean(slug(message_id), 80)
    if report_id is not None:
        slug(report_id)
    message = clean(message, 3000 if decision_id else 2000)
    operator = sid is None and not recovery
    snapshot = None
    if not s.one(
        "SELECT 1 FROM steering WHERE attempt_id=? AND message_id=?",
        attempt_id,
        message_id,
        optional=True,
    ):
        snapshot = s.binding(attempt_id)
        need(
            snapshot["task_id"] == task_id and snapshot["registered"],
            "Periksa worker dan ID tugas.",
        )
        terminal = hc.active(s, snapshot)
        if recovery:
            turn = hc.idle_turn(terminal)
            need(
                turn and hc.idle_turn(hc.active(s, snapshot)) == turn,
                "Tunggu worker siaga pada giliran yang sama lalu ulangi pemulihan.",
            )
        if expected_turn is not None:
            need(hc.idle_turn(terminal) == expected_turn, "Giliran QA berubah. Segarkan Monitor.")
        need(
            terminal["status"]["state"] in ("working", "idle", "done")
            and not terminal.get("records"),
            "Worker sedang menunggu input atau belum siap.",
        )
    with s.tx():
        if sid is not None:
            need(not s.binding(sid)["task_id"], "Hanya koordinator boleh meneruskan pesan.")
        old = s.one(
            """SELECT st.message, json_extract(c.detail,'$.resume_qa') AS resume_qa,
                      json_extract(c.detail,'$.recovery') AS recovery,
                      json_extract(c.detail,'$.decision_id') AS decision_id, json_extract(c.detail,'$.conflict') AS conflict
               FROM steering st LEFT JOIN event_context c ON c.event_id=st.event_id
               WHERE st.attempt_id=? AND st.message_id=?""",
            attempt_id,
            message_id,
            optional=True,
        )
        if old:
            row = receipt(s, attempt_id, message_id)
            need(
                row["task_id"] == task_id
                and old["message"] == message
                and row["report_id"] == report_id
                and bool(old["resume_qa"]) == operator
                and bool(old["recovery"]) == recovery
                and old["decision_id"] == decision_id
                and json.loads(old["conflict"] or "null") == conflict,
                "ID pesan sudah digunakan untuk instruksi lain.",
            )
            return row
        a = s.binding(attempt_id)
        task = s.task(task_id)
        need(
            a["task_id"] == task_id
            and task["attempt_id"] == attempt_id
            and a["registered"]
            and a["ack"] == a["brief_rev"],
            "Periksa worker aktif dan tunggu konfirmasi instruksi sebelumnya.",
        )
        need(a == snapshot, "Sesi atau revisi berubah. Periksa status worker.")
        need(hc.pending_refresh(s, attempt_id) is None, "Tunggu pembaruan sesi worker selesai.")
        if report_id is not None:
            if recovery and not decision_id:
                need(
                    not s.one(
                        """SELECT 1 FROM steering st JOIN event_context c ON c.event_id=st.event_id
                       WHERE st.attempt_id=? AND st.message=? AND json_extract(c.detail,'$.recovery')=1""",
                        attempt_id,
                        message,
                        optional=True,
                    ),
                    "Diagnosis sudah dicoba. Periksa bukti terbaru dan tentukan langkah berbeda.",
                )
            reviewed_conflict = conflict and _check_conflict(s, task, conflict)
            _reopen(
                s,
                task,
                a,
                report_id,
                blocked=operator or recovery,
                decision_id=decision_id,
                reviewed_conflict=reviewed_conflict,
            )
        else:
            need(task["state"] != "review", "Untuk revisi saat review, sertakan report_id terbaru.")
            need(task["state"] == "running", "Worker tidak sedang mengerjakan tugas.")
        revision = a["brief_rev"] + 1
        source = "operator QA" if operator else "pengguna melalui Claudia"
        if conflict:
            source = "koreksi teknis Claudia"
        if recovery:
            source = f"keputusan Inbox {decision_id}" if decision_id else "pemulihan Claudia"
        brief = a["brief"] + f"\n\nArahan {source} (revisi {revision}, {message_id})\n" + message
        if report_id:
            brief += (
                f"\nRevisi laporan {report_id}. Pertahankan cakupan dan hasil sebelumnya. "
                "Uji ulang setelah ack dan kirim laporan lengkap dengan report_id baru."
            )
        need(len(brief) <= 32000, "Batas panjang instruksi telah tercapai.")
        s.sql("UPDATE sessions SET brief=?,brief_rev=? WHERE id=?", (brief, revision, attempt_id))
        summary = f"{a['display_name']} · {message_id} · revisi {revision}"
        if report_id:
            detail = {"report_id": report_id}
            if recovery:
                detail["recovery"] = True
                summary += " · pemulihan Claudia"
                if decision_id:
                    detail["decision_id"] = decision_id
                    summary += " · " + decision_id
                    s.sql(
                        "UPDATE decision_outcomes SET brief_rev=? WHERE decision_id=?",
                        (revision, decision_id),
                    )
            if conflict:
                detail["conflict"] = conflict
                s.event(
                    task_id,
                    "conflict_revision",
                    f"{report_id} ↔ {conflict['peer_report_id']} · {conflict['evidence']}",
                    detail={"report_id": report_id, "revision": revision, **conflict},
                )
            if operator:
                detail["resume_qa"] = True
            eid = s.change(
                task_id,
                "running",
                f"{summary} · laporan {report_id}",
                attempt_id,
                event_kind="steer",
                detail=detail,
            )
        else:
            eid = s.event(task_id, "steer", summary, attempt_id)
        s.sql(
            "INSERT INTO steering(attempt_id,message_id,message,revision,event_id) VALUES(?,?,?,?,?)",
            (attempt_id, message_id, message, revision, eid),
        )
    try:
        hc.deliver(s, attempt_id)
    except (ValueError, OSError, subprocess.SubprocessError, sqlite3.Error):
        # The durable receipt distinguishes a deferred wake-up from an uncertain send.
        pass
    return receipt(s, attempt_id, message_id)


_UNANNOUNCED = """SELECT st.event_id,st.message_id,st.revision,a.task_id,a.display_name
    FROM steering st JOIN sessions a ON a.id=st.attempt_id
    JOIN deliveries d ON d.event_id=st.event_id AND d.target=st.attempt_id
    WHERE a.active AND a.ack>=st.revision AND d.state='acked'
    AND NOT EXISTS (SELECT 1 FROM steering_receipts r WHERE r.steer_event=st.event_id)"""


def announce_receipts(s, attempt_id=None):
    """In the caller's transaction, notify the lead once without copying message text."""
    need(s.db.in_transaction, "Konfirmasi memerlukan transaksi")
    rows = s.rows(_UNANNOUNCED + " AND a.id=?", attempt_id) if attempt_id else s.rows(_UNANNOUNCED)
    for row in rows:
        summary = (
            f"{row['display_name']} menerima arahan {row['message_id']} "
            f"(event {row['event_id']}, revisi {row['revision']})."
        )
        event = s.event(row["task_id"], "steer_ack", summary, "lead")
        s.sql("INSERT INTO steering_receipts VALUES(?,?)", (row["event_id"], event))
    return len(rows)


def reconcile_receipts(s):
    if not s.one(_UNANNOUNCED + " LIMIT 1", optional=True):
        return 0
    with s.tx():
        return announce_receipts(s)
