"""Request-local technical discussion. User decisions use their own Inbox channel."""

from .common import clean, need, slug
from .identity import COORDINATOR


def peers(s, task):
    return s.rows(
        """SELECT t.id task_id,t.project,t.job,a.display_name FROM tasks t
        JOIN sessions a ON a.id=t.attempt_id AND a.active
        WHERE t.request_id=? AND t.id!=? AND t.state='running' ORDER BY t.rowid""",
        task["request_id"],
        task["id"],
    )


def send(s, sid, task_id, message_id, message, reply_to=None):
    message = clean(message, 2000)
    slug(message_id)
    slug(task_id)
    need(reply_to is None or type(reply_to) is int, "ID balasan tidak valid")
    with s.tx():
        actor = s.binding(sid)
        sender = actor["task_id"]
        to_lead = task_id == COORDINATOR
        if to_lead:
            need(sender and reply_to is not None, "Balas pesan Claudia dengan reply_to")
        # A lead reply is anchored on the worker task, with no second worker delivery.
        anchor = sender if to_lead else task_id
        target = s.task(anchor)
        request = target["request_id"]
        if sender:
            source = s.task(sender)
            need(
                source["request_id"] == request
                and sender != task_id
                and source["attempt_id"] == sid
                and source["state"] == "running"
                and actor["ack"] == actor["brief_rev"],
                "Pilih worker lain dalam permintaan yang sama setelah ACK",
            )
        existing = s.one(
            "SELECT * FROM messages WHERE sender=? AND message_id=?", sid, message_id, optional=True
        )
        if existing:
            need(
                existing["target_task"] == anchor
                and existing["message"] == message
                and existing["reply_to"] == reply_to,
                "ID pesan sudah digunakan",
            )
            return {"event_id": existing["event_id"]}
        need(
            target["state"] != "review",
            "Tugas sudah dalam review. Untuk revisi dari pengguna, Claudia dapat memanggil "
            "steer dengan task_id, attempt_id, report_id terbaru, message_id baru dan message.",
        )
        need(target["state"] == "running", "Worker tujuan tidak sedang bekerja")
        if not to_lead:
            recipient = s.binding(target["attempt_id"])
            need(recipient["task_id"] == task_id, "Periksa sesi tujuan")
        if reply_to is not None:
            parent = s.one(
                """SELECT a.task_id,m.target_task FROM messages m
                JOIN sessions a ON a.id=m.sender WHERE m.event_id=? AND m.request_id=?""",
                reply_to,
                request,
            )
            need(
                (parent["task_id"] is None and sender == parent["target_task"])
                if to_lead
                else (
                    task_id in (parent["task_id"], parent["target_task"])
                    and (not sender or sender == parent["target_task"])
                ),
                "Tujuan balasan tidak cocok",
            )
        name = COORDINATOR if to_lead else recipient["display_name"]
        eid = s.event(
            anchor,
            "message",
            f"{request} · {actor['display_name']} → {name}",
            "lead" if sender else None,
        )
        s.sql(
            "INSERT INTO messages VALUES(?,?,?,?,?,?,?)",
            (eid, request, sid, message_id, anchor, reply_to, message),
        )
        if not to_lead:
            s.sql("INSERT INTO deliveries(target,event_id) VALUES(?,?)", (recipient["id"], eid))
    return {"event_id": eid}


def read(s, sid, request_id, after=0):
    slug(request_id)
    need(type(after) is int and after >= 0, "Gunakan nomor event terakhir")
    session = s.binding(sid)
    tid = session["task_id"]
    if tid:
        task = s.task(tid)
        need(
            task["request_id"] == request_id and task["attempt_id"] == sid,
            "Pesan hanya untuk permintaan aktif",
        )
    rows = s.rows(
        """SELECT m.event_id,m.reply_to,m.message,a.task_id sender_task,
        a.display_name sender,NULLIF(m.target_task,a.task_id) target_task,e.at FROM messages m
        JOIN sessions a ON a.id=m.sender JOIN events e ON e.id=m.event_id
        WHERE request_id=? AND m.event_id>? AND (? IS NULL OR a.id=? OR m.target_task=?)
        ORDER BY m.event_id LIMIT 50""",
        request_id,
        after,
        tid,
        sid,
        tid,
    )
    if tid and rows:
        s.sql(
            """UPDATE deliveries SET state='acked' WHERE target=? AND state NOT IN ('acked','cancelled')
               AND event_id IN (SELECT event_id FROM messages WHERE event_id>? AND event_id<=?)""",
            (sid, after, rows[-1]["event_id"]),
        )
    return rows
