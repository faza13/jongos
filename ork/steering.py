"""Add guidance to a running worker's existing assignment without changing its scope."""

import sqlite3
import subprocess

from . import hc
from .store import clean, need, slug


def receipt(s, attempt_id, message_id):
    return s.one(
        """SELECT st.message_id,st.attempt_id,st.revision,st.event_id,d.state,
                  a.task_id, a.ack AS acknowledged_revision
             FROM steering st JOIN sessions a ON a.id=st.attempt_id
             JOIN deliveries d ON d.target=a.id AND d.event_id=st.event_id
             WHERE st.attempt_id=? AND st.message_id=?""",
        attempt_id,
        message_id,
    )


def steer(s, sid, task_id, attempt_id, message_id, message):
    """Persist once. A transport receipt is not an acknowledgement by the worker."""
    clean(slug(message_id), 80)
    message = clean(message, 2000)
    need(not s.binding(sid)["task_id"], "Hanya koordinator boleh meneruskan pesan.")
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
        need(
            terminal["status"]["state"] in ("working", "idle", "done")
            and not terminal.get("records"),
            "Worker sedang menunggu input atau belum siap.",
        )
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya koordinator boleh meneruskan pesan.")
        old = s.one(
            "SELECT * FROM steering WHERE attempt_id=? AND message_id=?",
            attempt_id,
            message_id,
            optional=True,
        )
        if old:
            row = receipt(s, attempt_id, message_id)
            need(
                row["task_id"] == task_id and old["message"] == message,
                "ID pesan sudah digunakan untuk instruksi lain.",
            )
            return row
        a = s.binding(attempt_id)
        task = s.task(task_id)
        need(
            a["task_id"] == task_id
            and task["attempt_id"] == attempt_id
            and task["state"] == "running"
            and a["registered"]
            and a["ack"] == a["brief_rev"],
            "Periksa worker aktif dan tunggu konfirmasi instruksi sebelumnya.",
        )
        need(a == snapshot, "Sesi atau revisi berubah. Periksa status worker.")
        revision = a["brief_rev"] + 1
        brief = (
            a["brief"]
            + f"\n\nArahan pengguna melalui Claudia (revisi {revision}, {message_id})\n"
            + message
        )
        need(len(brief) <= 32000, "Batas panjang instruksi telah tercapai.")
        s.sql("UPDATE sessions SET brief=?,brief_rev=? WHERE id=?", (brief, revision, attempt_id))
        eid = s.event(
            task_id, "steer", f"{a['display_name']} · {message_id} · revisi {revision}", attempt_id
        )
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
