"""Smart Queue. Only a scheduled revision can be selected for automatic dispatch."""

import sqlite3
import subprocess

from . import hc, limits
from .store import CapacityFull, need


def auto_dispatch(task):
    return task["priority"] is not None and not task["queue_error"]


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
            message = "Kembali ke antrean manual"
        else:
            need(
                t["mode"] == "read"
                or s.one("SELECT task_id FROM grants WHERE task_id=?", task_id, optional=True),
                "Lengkapi cakupan file sebelum menjadwalkan tugas tulis",
            )
            message = f"Smart Queue · Prioritas {priority}"
            s.sql(
                "INSERT OR REPLACE INTO schedules VALUES (?,?,?,NULL)",
                (task_id, revision + 1, priority),
            )
        # Invalidate any in-flight selection, including a concurrent pause or reprioritization.
        s.change(task_id, "queued", message, event_kind="unscheduled" if pause else "scheduled")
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
    SELECT t.id,t.revision FROM schedules q JOIN tasks t ON t.id=q.task_id
    WHERE t.state='queued' AND t.attempt_id IS NULL AND t.revision=q.revision AND q.error IS NULL
    AND NOT EXISTS (
        SELECT 1 FROM json_each(t.depends) d
        JOIN tasks parent ON parent.id=d.value
        LEFT JOIN dependency_reviews r ON r.task_id=parent.id
        WHERE parent.state!='done' AND NOT (
            parent.state='review' AND parent.request_id=t.request_id
            AND parent.mode='write' AND r.task_id IS NOT NULL
        )
    )
    ORDER BY q.priority DESC, t.rowid
"""


def has_ready(s):
    if not s.sql("SELECT 1 FROM schedules WHERE error IS NULL LIMIT 1").fetchone():
        return False
    return bool(
        limits.current(s)["available_workers"] and s.sql(_CANDIDATES + " LIMIT 1").fetchone()
    )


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
            break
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
