"""Smart Queue. Only a scheduled revision can be selected for automatic dispatch."""

import sqlite3
import subprocess

from . import hc, limits
from .common import CapacityFull, need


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
    row = s.one(
        """SELECT t.*,q.priority,q.error queue_error,a.display_name,a.terminal FROM tasks t
           LEFT JOIN sessions a ON t.attempt_id=a.id
           LEFT JOIN schedules q ON q.task_id=t.id AND q.revision=t.revision WHERE t.id=?""",
        task_id,
    )
    row["auto_dispatch"] = auto_dispatch(row)
    return row


# Cheap readiness filter. Store.reserve still checks the actual grant, current dependency
# contents, task revision and capacity at reservation time, including concurrent callers.
_CANDIDATES = """
    SELECT t.id,t.revision,(rr.review_task_id IS NOT NULL OR qa.qa_id IS NOT NULL) AS reviewer, t.mode='read' AND t.job='REVIEW' AS audit,
           cr.task_id IS NOT NULL AS needs_review, writer.owner IS NOT NULL AS paired_qa
    FROM schedules q JOIN tasks t ON t.id=q.task_id
    LEFT JOIN verification_qa qa ON qa.qa_id=t.id
    LEFT JOIN verification_qa writer ON writer.owner=t.id
    LEFT JOIN code_review_requests cr ON cr.task_id=t.id
    LEFT JOIN code_review_rounds rr ON rr.review_task_id=t.id
    WHERE t.state='queued' AND t.attempt_id IS NULL AND t.revision=q.revision AND q.error IS NULL
    AND NOT EXISTS (
        SELECT 1 FROM json_each(t.depends) d
        JOIN tasks parent ON parent.id=d.value
        LEFT JOIN dependency_reviews r ON r.task_id=parent.id
        WHERE parent.state!='done' AND NOT EXISTS (
            SELECT 1 FROM verification_qa v WHERE v.qa_id=t.id AND v.owner=parent.id
             AND v.snapshot IS NOT NULL AND parent.state IN ('running','review')
        ) AND NOT (
            parent.state='review' AND parent.request_id=t.request_id
            AND parent.mode='write' AND r.task_id IS NOT NULL
        )
    )
    ORDER BY reviewer DESC,audit DESC, q.priority DESC, t.rowid
"""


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
    capacity = limits.current(s)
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
            if _needs_pair(
                free, capacity["max_workers"], task["needs_review"], task["paired_qa"]
            ):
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


def _failed(s, task, error):
    tid = task["id"]
    with s.tx():
        current = s.task(tid)
        if current["state"] != "queued" or current["revision"] != task["revision"]:
            return
        if not limits.current(s)["available_workers"]:
            return
        # Keep the checkout and the queued task. A stale clone or failed preflight
        # needs an explicit reschedule, not an unbounded loop on the same revision.
        s.sql(
            "UPDATE schedules SET error=?,revision=revision+1 WHERE task_id=?",
            (error, tid),
        )
        s.change(tid, "queued", error, "lead", event_kind="queue_error")


def drain(s):
    """Fill free slots once. Never hold a database transaction during a Core launch."""
    started = []
    if not limits.current(s)["available_workers"]:
        return started
    for task in s.rows(_CANDIDATES):
        if not limits.current(s)["available_workers"]:
            break
        try:
            attempt = s.reserve(task["id"], task["revision"])
        except CapacityFull:
            continue
        except (ValueError, OSError, subprocess.SubprocessError, sqlite3.IntegrityError) as exc:
            _failed(s, task, str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
            continue
        try:
            started.append(hc.launch_worker(s, attempt))
        except (
            OSError,
            ValueError,
            RuntimeError,
            LookupError,
            subprocess.SubprocessError,
            sqlite3.Error,
        ):
            # A lost response may mean Core did start the process. Never re-launch
            # or retire this reservation here; hc.launch handles known preflight errors.
            with s.tx():
                s.event(
                    task["id"],
                    "queue_error",
                    f"Peluncuran {attempt['id']} belum terkonfirmasi. Periksa ork recover --preview.",
                    "lead",
                )
    return started
