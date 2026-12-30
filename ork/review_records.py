"""Read independent review rounds and match them to the submitted bytes."""

import hashlib
import json

from .common import need


def _enabled(s, task_id):
    return bool(s.one("SELECT 1 FROM code_review_requests WHERE task_id=?", task_id, optional=True))


def _latest(s, task_id):
    return s.one(
        """SELECT r.*,t.state review_state,t.attempt_id review_attempt_id,v.body review_report
           FROM code_review_rounds r JOIN tasks t ON t.id=r.review_task_id
           LEFT JOIN reports v ON v.id=r.review_report_id AND v.attempt_id=t.attempt_id
           WHERE r.task_id=? ORDER BY r.round DESC LIMIT 1""",
        task_id,
        optional=True,
    )


def _match(row, task, report_id, payload):
    need(
        row and row["attempt_id"] == task["attempt_id"] and row["report_id"] == report_id,
        "Tunggu review kode untuk laporan pelaksana terbaru.",
    )
    need(
        row["digest"] == hashlib.sha256(payload).hexdigest(),
        "Isi salinan berubah sejak laporan. Periksa dan pulihkan hasil yang dilaporkan.",
    )


def require_pass(s, task, result, payload):
    if not _enabled(s, task["id"]):
        return
    row = _latest(s, task["id"])
    _match(row, task, result["report_id"], payload)
    need(
        row["review_state"] == "done"
        and row["review_attempt_id"] != task["attempt_id"]
        and row["review_report"]
        and json.loads(row["review_report"])["outcome"] == "PASS",
        "Tunggu PASS dari reviewer independen untuk laporan terbaru. Periksa ork code-review status.",
    )
