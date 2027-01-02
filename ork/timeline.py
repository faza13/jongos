"""Read a request across all projects, in database event order."""

import json

from .common import need, slug


def add_commands(commands):
    p = commands.add_parser("timeline", help="Ikuti aktivitas satu permintaan lintas proyek")
    p.add_argument("request")
    p.add_argument("--after", type=int, default=0, help="ID event terakhir yang dibaca")


def handle(s, a):
    return read(s, a.request, after=a.after)


def read(s, request_id, after=0, *, latest=None):
    need(type(after) is int and 0 <= after < 2**63, "Gunakan nomor event terakhir.")
    need(
        latest is None or type(latest) is int and 1 <= latest <= 200,
        "Tampilkan 1 sampai 200 event.",
    )
    order = "DESC" if latest else "ASC"
    rows = s.rows(
        f"""SELECT e.id,e.at,e.kind,e.summary,coalesce(c.request_id,t.request_id,dt.request_id) request_id,
        CASE WHEN m.sender IS NULL THEN t.id ELSE sender.task_id END task_id,
        coalesce(origin.project,t.project) project,
        coalesce(sender.display_name,worker.display_name,'Ork') worker,
        coalesce(m.sender,c.attempt_id) attempt_id, m.message,NULLIF(m.target_task,sender.task_id) target_task,m.reply_to,c.detail
        FROM events e
        LEFT JOIN event_context c ON c.event_id=e.id
        LEFT JOIN tasks t ON t.id=e.task_id
        LEFT JOIN sessions worker ON worker.id=c.attempt_id
        LEFT JOIN messages m ON m.event_id=e.id
        LEFT JOIN sessions sender ON sender.id=m.sender
        LEFT JOIN tasks origin ON origin.id=sender.task_id
        LEFT JOIN decision_tracking dt ON e.task_id IS NULL AND dt.decision_id=e.summary
          AND e.kind IN ('decision_ask','decision_reply','decision_confirm','decision_ack')
        WHERE e.id>? AND coalesce(c.request_id,t.request_id,dt.request_id)=?
        ORDER BY e.id {order} LIMIT ?""",
        after,
        slug(request_id),
        latest or 50,
    )
    for row in rows:
        detail = json.loads(row.pop("detail") or "{}")
        if row["kind"] in (
            "decision_routed",
            "decision_withdrawn",
            "adaptive_repair",
            "handoff",
            "cancelled",
            "task_replanned",
            "conflict_revision",
            "contract_conflict",
            "partial_report",
            "semantic_pending",
            "semantic_conflict",
            "semantic_uncertain",
            "semantic_clear",
            "behavior_check",
            "preflight",
        ):
            row["detail"] = detail
        row.update(
            files=detail.get("files", []),
            checks=detail.get("checks", []),
            phase=detail.get("phase"),
        )
    return rows[::-1] if latest else rows
