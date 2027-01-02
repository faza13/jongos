"""Reserve ready tasks, then call the supplied worker launcher outside the transaction."""

import sqlite3
import subprocess

from . import providers, worker_limits
from .common import CapacityFull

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


def _failed(s, task, error):
    tid = task["id"]
    with s.tx():
        current = s.task(tid)
        if current["state"] != "queued" or current["revision"] != task["revision"]:
            return
        if not worker_limits.current(s)["available_workers"]:
            return
        # Keep the checkout and the queued task. A stale clone or failed preflight
        # needs an explicit reschedule, not an unbounded loop on the same revision.
        s.sql(
            "UPDATE schedules SET error=?,revision=revision+1 WHERE task_id=?",
            (error, tid),
        )
        s.change(tid, "queued", error, "lead", event_kind="queue_error")


def drain(s, launch_worker):
    """Fill free slots once. Never hold a database transaction during a Core launch."""
    started = []
    if not worker_limits.current(s)["available_workers"]:
        return started
    for task in s.rows(_CANDIDATES):
        if not worker_limits.current(s)["available_workers"]:
            break
        try:
            attempt = s.reserve(task["id"], task["revision"])
        except CapacityFull:
            continue
        except (ValueError, OSError, subprocess.SubprocessError, sqlite3.IntegrityError) as exc:
            _failed(s, task, str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
            continue
        try:
            started.append(launch_worker(s, attempt))
        except providers.Unavailable as exc:
            # hc.launch already retired this reservation before calling Core.
            with s.tx():
                s.event(task["id"], "queue_error", str(exc), "lead")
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
