"""Smart Queue. Only a scheduled revision can be selected for automatic dispatch."""

import hashlib
import json

from . import hc, queue_dispatch, worker_limits
from .common import CapacityFull, clean, encode, need, slug
from .identity import job_for

_CANDIDATES = queue_dispatch._CANDIDATES
_failed = queue_dispatch._failed


def auto_dispatch(task):
    return task["priority"] is not None and not task["queue_error"]


def enqueue(s, task_id, revision, priority):
    s.sql("INSERT OR REPLACE INTO schedules VALUES (?,?,?,NULL)", (task_id, revision + 1, priority))
    s.change(task_id, "queued", f"Smart Queue · Prioritas {priority}", event_kind="scheduled")


def schedule(s, task_id, revision, priority=None, pause=False):
    """Authorize one queued task, change its priority, or return it to manual dispatch."""
    need(type(revision) is int and type(pause) is bool, "Revisi atau pilihan jeda tidak valid")
    need(not pause or priority is None, "Pilih jeda atau prioritas")
    if priority is None:
        priority = 50
    need(type(priority) is int and 0 <= priority <= 100, "Gunakan prioritas bulat 0–100")
    with s.tx():
        t = s.task(task_id)
        need(
            t["state"] == "queued" and not t["attempt_id"] and t["revision"] == revision,
            "Tugas sudah diambil atau revisi usang",
        )
        if pause:
            need(
                s.sql("DELETE FROM schedules WHERE task_id=?", (task_id,)).rowcount,
                "Tugas tidak terjadwal",
            )
            s.change(task_id, "queued", "Kembali ke antrean manual", event_kind="unscheduled")
        else:
            need(
                t["mode"] == "read"
                or s.one("SELECT task_id FROM grants WHERE task_id=?", task_id, optional=True),
                "Lengkapi cakupan file sebelum menjadwalkan tugas tulis",
            )
            enqueue(s, task_id, revision, priority)
    if not pause:
        drain(s)
    return _scheduled_task(s, task_id)


def _scheduled_task(s, task_id):
    row = s.one(
        """SELECT t.*,q.priority,q.error queue_error,a.display_name,a.terminal FROM tasks t
           LEFT JOIN sessions a ON t.attempt_id=a.id
           LEFT JOIN schedules q ON q.task_id=t.id AND q.revision=t.revision WHERE t.id=?""",
        task_id,
    )
    row["auto_dispatch"] = auto_dispatch(row)
    return row


def _ordinary(s, task):
    request, tid = task["request_id"], task["id"]
    return (
        task["job"] != "INTEGRATION"
        and not task["slice_id"].startswith(("review-integration-", "investigate-"))
        and not s.one(
            """SELECT 1 FROM metadata WHERE key IN (?,?)
               UNION ALL SELECT 1 FROM verification_qa WHERE qa_id=? OR owner=?
               UNION ALL SELECT 1 FROM recurring_runs WHERE task_id=?
               UNION ALL SELECT 1 FROM code_review_rounds WHERE review_task_id=?""",
            "workflow:" + request,
            "plan:" + request,
            tid,
            tid,
            tid,
            tid,
            optional=True,
        )
    )


def cancel_blocked(s, sid, task_id, attempt_id, revision, reason, report_id=None):
    """Cancel a retired reader without releasing a terminal or discarding its evidence."""
    task_id, attempt_id, reason = slug(task_id), slug(attempt_id), clean(reason, 400)
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya Claudia dapat membatalkan tugas terhambat.")
        task = s.task(task_id)
        need(
            task["state"] == "blocked"
            and task["mode"] == "read"
            and type(revision) is int
            and revision == task["revision"]
            and task["attempt_id"] == attempt_id,
            "Pilih tugas baca terhambat dengan revisi dan sesi terbaru.",
        )
        row = s.one(
            """SELECT a.active,r.id report_id,json_extract(r.body,'$.outcome') outcome
               FROM sessions a LEFT JOIN reports r ON r.attempt_id=a.id
               WHERE a.id=? AND a.task_id=?""",
            attempt_id,
            task_id,
        )
        need(
            not row["active"] and not hc.pending_refresh(s, attempt_id),
            "Sesi masih aktif atau sedang diperbarui.",
        )
        need(
            row["report_id"] == report_id and (report_id is None or row["outcome"] == "BLOCKED"),
            "Periksa laporan BLOCKED terbaru dan sertakan report_id bila ada.",
        )
        need(_ordinary(s, task), "Tugas terikat alur khusus. Periksa dengan operator.")
        need(
            not s.one(
                """SELECT 1 FROM tasks t, json_each(t.depends) dep
                     WHERE dep.value=? AND t.state NOT IN ('cancelled','done','failed')
                   UNION ALL SELECT 1 FROM dependency_reviews WHERE task_id=?
                   UNION ALL SELECT 1 FROM verification_runs
                     WHERE task_id=? AND json_extract(body,'$.state')='RUNNING'
                   UNION ALL SELECT 1 FROM sessions WHERE task_id=? AND active""",
                task_id,
                task_id,
                task_id,
                task_id,
                optional=True,
            ),
            "Periksa dependensi, sesi atau verifikasi yang masih terikat.",
        )
        need(
            not s.one(
                """SELECT 1 FROM decisions d
                   LEFT JOIN blocked_decisions b ON b.decision_id=d.id
                   LEFT JOIN metadata m ON m.key='qa_recheck:'||d.id
                   WHERE d.status IN ('open','answered')
                   AND (d.task_id=? OR d.attempt_id=? OR b.attempt_id=? OR m.value=?)""",
                task_id,
                attempt_id,
                attempt_id,
                task_id,
                optional=True,
            ),
            "Selesaikan keputusan Inbox yang terkait terlebih dahulu.",
        )
        s.change(
            task_id,
            "cancelled",
            "Dibatalkan oleh Claudia · " + reason,
            detail={"coordinator": sid, "report_id": report_id, "reason": reason},
        )
        return s.task(task_id)


def replan_task(s, sid, task_id, revision, reason, add_dependencies=None, priority=None):
    """Revise pending work without authorizing a launch or removing a prerequisite."""
    reason = clean(reason, 400)
    additions = [] if add_dependencies is None else add_dependencies
    need(isinstance(additions, list), "Gunakan daftar ID prasyarat.")
    additions = [slug(dep) for dep in additions]
    need(len(set(additions)) == len(additions), "Prasyarat ganda.")
    need(priority is None or type(priority) is int and 0 <= priority <= 100, "Prioritas 0–100.")
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya Claudia dapat menyesuaikan rencana.")
        task = _scheduled_task(s, slug(task_id))
        need(
            task["state"] == "queued"
            and not task["attempt_id"]
            and type(revision) is int
            and revision == task["revision"],
            "Tugas sudah diambil atau revisi usang.",
        )
        request = task["request_id"]
        need(
            not task["queue_error"] and _ordinary(s, task),
            "Periksa alur khusus, workflow atau kegagalan antrean sebelum mengubah rencana.",
        )
        before = json.loads(task["depends"])
        need(not set(before).intersection(additions), "Prasyarat sudah ada.")
        need(priority is None or task["auto_dispatch"], "Jadwalkan tugas manual secara terpisah.")
        selected = task["priority"] if priority is None else priority
        need(additions or selected != task["priority"], "Rencana tidak berubah.")
        for dep in additions:
            parent = s.task(dep)
            need(
                parent["request_id"] == request
                and parent["state"] not in ("failed", "cancelled")
                and parent["job"] != "INTEGRATION"
                and not parent["slice_id"].startswith("review-integration-"),
                "Gunakan prasyarat aktif dari permintaan yang sama.",
            )
        pending, seen = list(additions), set()
        while pending:
            dep = pending.pop()
            need(dep != task_id, "Perubahan membentuk siklus dependensi.")
            if dep not in seen:
                seen.add(dep)
                pending.extend(json.loads(s.task(dep)["depends"]))
        after = before + additions
        s.sql("UPDATE tasks SET depends=? WHERE id=?", (encode(after), task_id))
        if task["auto_dispatch"]:
            s.sql(
                "UPDATE schedules SET priority=?,revision=revision+1 WHERE task_id=?",
                (selected, task_id),
            )
        detail = {
            "previous_dependencies": before,
            "dependencies": after,
            "previous_priority": task["priority"],
            "priority": selected,
            "revision": revision + 1,
            "reason": reason,
        }
        s.change(
            task_id,
            "queued",
            f"Rencana r{revision + 1} · {reason}",
            event_kind="task_replanned",
            detail=detail,
        )
    if task["auto_dispatch"]:
        drain(s)
    return _scheduled_task(s, task_id)


def investigate_report(s, sid, task_id, report_id, job, brief):
    """Create and schedule one independent reader per live report and specialty."""
    job = job_for(slug(job), "")
    key = hashlib.sha256(slug(report_id).encode()).hexdigest()[:32]
    title = (
        f"Investigasi independen laporan {report_id} tugas {task_id} [{job}]. "
        "Hanya baca sumber proyek. Jangan mengubah file atau membuka salinan worker lain. "
        "Laporkan bukti, pembanding dan ketidakpastian yang tersisa.\n" + clean(brief, 7500)
    )
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya Claudia dapat meminta bantuan.")
        task = s.task(task_id)
        need(
            (
                task["state"] in ("review", "blocked")
                or (task["mode"] == "read" and task["state"] == "done")
            )
            and s.sql(
                "SELECT 1 FROM reports WHERE id=? AND attempt_id=?",
                (report_id, task["attempt_id"]),
            ).fetchone(),
            "Laporan sudah berubah. Periksa status dan laporan terbaru.",
        )
        helper = s.create(
            task["request_id"],
            task["project"],
            f"investigate-{key}-{job}",
            title,
            job=job,
            planner_id=sid,
        )
        # A replay must not undo an operator pause or retry a failed launch.
        fresh = helper["state"] == "queued" and helper["revision"] == 1
        if fresh:
            enqueue(s, helper["id"], helper["revision"], 50)
            s.sql(
                "INSERT INTO metadata VALUES(?,?)",
                ("investigation_source:" + helper["id"], report_id),
            )
            s.event(task_id, "investigation", f"{report_id} · {job} · {helper['id']}")
    if fresh:
        drain(s)
    return _scheduled_task(s, helper["id"])


def _pending_reviews(s):
    return s.one("""SELECT count(*) count FROM tasks t
        WHERE t.state IN ('starting','running','needs_decision') AND (
          EXISTS (SELECT 1 FROM code_review_requests cr WHERE cr.task_id=t.id)
          OR EXISTS (SELECT 1 FROM verification_qa v JOIN tasks qa ON v.qa_id=qa.id
                     WHERE v.owner=t.id AND qa.state='queued'))""")["count"]


def _needs_pair(free, maximum, enrolled, paired_qa):
    # Independent review can run sequentially at max=1. Paired QA needs a live writer.
    return free < 2 and (paired_qa or (enrolled and maximum > 1))


def allocation(s):
    capacity = worker_limits.current(s)
    free = capacity["available_workers"]
    ready = s.rows(_CANDIDATES)
    reviewers = sum(t["reviewer"] for t in ready)
    pending = _pending_reviews(s)
    reserve = min(free, reviewers + int(bool(pending)))
    planned = []
    hold = bool(pending)
    waiting_for_pair = False
    waiting_for_qa = False
    for task in ready:
        if not free:
            break
        if not task["reviewer"]:
            if hold and free == 1:
                break
            if _needs_pair(free, capacity["max_workers"], task["needs_review"], task["paired_qa"]):
                waiting_for_pair = True
                waiting_for_qa = waiting_for_qa or bool(task["paired_qa"])
                continue
            hold = hold or bool(task["needs_review"] or task["paired_qa"])
        planned.append(task["id"])
        free -= 1
    return {
        "ready": len(ready),
        "reviewers_ready": reviewers,
        "waiting_for_reports": pending,
        "reserved_for_review": reserve,
        "waiting_for_pair": waiting_for_pair,
        "waiting_for_qa": waiting_for_qa,
        "next_tasks": planned,
    }


def check_slot(s, task, capacity):
    if s.one("SELECT 1 FROM code_review_rounds WHERE review_task_id=?", task["id"], optional=True):
        return
    if s.one("SELECT 1 FROM verification_qa WHERE qa_id=?", task["id"], optional=True):
        return
    free = capacity["available_workers"]
    if free <= _pending_review_slots(s):
        raise CapacityFull("Slot tersisa untuk reviewer. Periksa Monitor.")
    enrolled = s.one(
        "SELECT 1 FROM code_review_requests WHERE task_id=?", task["id"], optional=True
    )
    paired = s.one("SELECT 1 FROM verification_qa WHERE owner=?", task["id"], optional=True)
    if _needs_pair(free, capacity["max_workers"], bool(enrolled), bool(paired)):
        partner = "QA" if paired else "reviewer"
        raise CapacityFull(f"Tunggu dua slot untuk pelaksana dan {partner}. Periksa Monitor.")


def _pending_review_slots(s):
    ready = s.sql("SELECT count(*) FROM (" + _CANDIDATES + ") WHERE reviewer").fetchone()[0]
    return ready + int(bool(_pending_reviews(s)))


def has_ready(s):
    if not s.sql("SELECT 1 FROM schedules WHERE error IS NULL LIMIT 1").fetchone():
        return False
    return bool(allocation(s)["next_tasks"])


def drain(s):
    return queue_dispatch.drain(s, hc.launch_worker)
