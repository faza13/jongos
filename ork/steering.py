"""Add guidance to the same worker without changing its assignment scope."""

import json
import sqlite3
import subprocess
from pathlib import Path

from . import conflicts, dependencies, folders, hc, snapshots, testplan, worktrees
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


def _reopen(s, task, a, report_id, *, resume_qa=False):
    """Detach only the exact current report. The steer event keeps its audit link."""
    tid = task["id"]
    row = s.one(
        "SELECT body FROM reports WHERE id=? AND attempt_id=?", report_id, a["id"], optional=True
    )
    need(
        row and task["state"] == ("blocked" if resume_qa else "review"),
        "Laporan berubah. Periksa status dan report_id terbaru.",
    )
    if resume_qa:
        report = json.loads(row["body"])
        need(
            task["job"] == "QA"
            and report["outcome"] == "BLOCKED"
            and report["report_id"] == report_id
            and report["base_sha"] == a["base_sha"],
            "Pilih laporan BLOCKED worker QA pada basis yang sama.",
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
        not s.one(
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
    if resume_qa:
        need(
            sorted(changed) == sorted(report["changed_files"]),
            "Daftar file berubah sejak laporan BLOCKED.",
        )
    s.sql("UPDATE reports SET attempt_id=NULL WHERE id=?", (report_id,))


def steer(s, sid, task_id, attempt_id, message_id, message, report_id=None):
    need(not s.binding(sid)["task_id"], "Hanya koordinator boleh meneruskan pesan.")
    return _send(s, sid, task_id, attempt_id, message_id, message, report_id)


def resume_qa(
    s, task_id, report_id, message_id, message, *, expected_target=None, expected_turn=None
):
    """Operator only. Do not expose this path through the coordinator's MCP tool."""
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


def _send(s, sid, task_id, attempt_id, message_id, message, report_id, *, expected_turn=None):
    """Persist once. A transport receipt is not an acknowledgement by the worker."""
    clean(slug(message_id), 80)
    if report_id is not None:
        slug(report_id)
    message = clean(message, 2000)
    operator = sid is None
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
        if expected_turn is not None:
            need(hc.idle_turn(terminal) == expected_turn, "Giliran QA berubah. Segarkan Monitor.")
        need(
            terminal["status"]["state"] in ("working", "idle", "done")
            and not terminal.get("records"),
            "Worker sedang menunggu input atau belum siap.",
        )
    with s.tx():
        if not operator:
            need(not s.binding(sid)["task_id"], "Hanya koordinator boleh meneruskan pesan.")
        old = s.one(
            """SELECT st.message, json_extract(c.detail,'$.resume_qa') AS resume_qa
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
                and bool(old["resume_qa"]) == operator,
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
            _reopen(s, task, a, report_id, resume_qa=operator)
        else:
            need(task["state"] != "review", "Untuk revisi saat review, sertakan report_id terbaru.")
            need(task["state"] == "running", "Worker tidak sedang mengerjakan tugas.")
        revision = a["brief_rev"] + 1
        source = "operator QA" if operator else "pengguna melalui Claudia"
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
