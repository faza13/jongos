"""Inbox decisions. Discussion is revisioned separately from the worker brief."""

import json
import sqlite3
import subprocess

from .common import clean, encode, need, now, slug, uid

DECISION_TEXT = {"context": 600, "question": 500, "recommendation_reason": 400, "impact": 400}
DECISION_OPTION = {"label": 160, "explanation": 400, "example": 400}


def _decision_fields(values, limits, name):
    need(
        isinstance(values, dict) and values.keys() == limits.keys(),
        f"{name} harus berisi tepat {', '.join(limits)}.",
    )
    result = {}
    for key, limit in limits.items():
        try:
            result[key] = clean(values[key], limit)
        except ValueError as exc:
            raise ValueError(f"{name} · {key} (maksimal {limit} karakter). {exc}") from exc
    return result


def request(s, sid, question, options, recommendation, *, qa_recheck_task_id=None, **details):
    need(isinstance(options, list) and 2 <= len(options) <= 6, "Gunakan 2 sampai 6 opsi")
    if details:
        fields = _decision_fields({"question": question, **details}, DECISION_TEXT, "Keputusan")
        opts = [
            {"id": str(i), **_decision_fields(option, DECISION_OPTION, f"Opsi {i}")}
            for i, option in enumerate(options, 1)
        ]
        recommendation = recommendation.strip() if isinstance(recommendation, str) else None
        need(
            recommendation in {o["id"] for o in opts},
            f"Isi recommendation dengan ID opsi berupa teks dari 1 sampai {len(opts)}.",
        )
    else:
        fields = {"question": clean(question, DECISION_TEXT["question"])}
        recommendation = clean(recommendation, 300)
        opts = [
            {"id": str(i), "label": clean(label, DECISION_OPTION["label"])}
            for i, label in enumerate(options, 1)
        ]
    need(len({o["label"].casefold() for o in opts}) == len(opts), "Label opsi harus berbeda.")
    fields["options"] = encode(opts)
    fields["recommendation"] = recommendation
    with s.tx():
        a = s.binding(sid)
        tid = a["task_id"]
        if qa_recheck_task_id is not None:
            slug(qa_recheck_task_id)
            need(not tid or qa_recheck_task_id == tid, "Pilih tugas sendiri.")
        if tid:
            task = s.task(tid)
            need(
                task["attempt_id"] == sid and task["state"] in ("running", "needs_decision"),
                "Percobaan atau status tidak cocok",
            )
            need(
                a["ack"] == a["brief_rev"], "Baca assignment dan ack revisi terbaru terlebih dulu."
            )
        pending = s.rows(
            """SELECT d.*, x.context, x.recommendation_reason, x.impact, q.value qa_recheck_task_id
               FROM decisions d LEFT JOIN decision_details x ON x.decision_id=d.id
               LEFT JOIN metadata q ON q.key='qa_recheck:' || d.id
               WHERE d.attempt_id=? AND d.status='open'""",
            sid,
        )
        for d in pending:
            if d["qa_recheck_task_id"] == qa_recheck_task_id and all(
                d[key] == value for key, value in fields.items()
            ):
                return {"id": d["id"], "status": "open"}
        if tid:
            need(not pending, "Masih ada pertanyaan terbuka. Gunakan thread yang sama.")
            need(task["state"] == "running", "Tunggu keputusan akhir dan ack revisi baru.")
        if qa_recheck_task_id is not None:
            from . import verify

            if verify.qa_recheck_complete(s, qa_recheck_task_id):
                return {"status": "not_required", "task_id": qa_recheck_task_id}
        did = uid("d")
        s.sql(
            """INSERT INTO decisions(id,attempt_id,task_id,question,options,recommendation)
               VALUES(?,?,?,?,?,?)""",
            (did, sid, tid, fields["question"], fields["options"], recommendation),
        )
        if qa_recheck_task_id is not None:
            # Claudia's thread stays global. Scope retries to the same verification target.
            s.sql(
                "INSERT INTO metadata(key,value) VALUES(?,?)",
                ("qa_recheck:" + did, qa_recheck_task_id),
            )
        if details:
            s.sql(
                """INSERT INTO decision_details(decision_id,context,recommendation_reason,impact)
                VALUES(?,?,?,?)""",
                (did, fields["context"], fields["recommendation_reason"], fields["impact"]),
            )
        if tid:
            s.change(tid, "needs_decision", fields["question"], "lead")
        else:
            s.event(None, "needs_decision", did)
    return {"id": did, "status": "open"}


def _phase(row):
    if row["status"] == "cancelled":
        return "cancelled"
    if row["status"] == "open":
        if not row["messages"]:
            return "waiting_user"
        return "waiting_agent" if row["messages"][-1]["role"] == "user" else "discussing"
    if row["status"] == "forwarded" and (
        not row["task_id"] or row["ack"] >= row["decision_revision"]
    ):
        return "resumed"
    return "decided"


def decisions(s, *, did=None, owner=None):
    # Keep each question, revision and ordered messages in one SQLite read snapshot.
    rows = s.rows(
        """SELECT d.*, x.context, x.recommendation_reason, x.impact, t.project,
            q.value qa_recheck_task_id,
            a.display_name AS owner_name, a.ack, coalesce(o.brief_rev,a.brief_rev) AS decision_revision,
            o.custom_answer, (SELECT json_group_array(json_object(
              'id',m.id,'role',m.role,'body',m.body,'at',m.at))
              FROM (SELECT * FROM decision_messages WHERE decision_id=d.id ORDER BY id) m) messages
           FROM decisions d JOIN sessions a ON a.id=d.attempt_id
           LEFT JOIN tasks t ON t.id=d.task_id
           LEFT JOIN decision_details x ON x.decision_id=d.id
           LEFT JOIN metadata q ON q.key='qa_recheck:' || d.id
           LEFT JOIN decision_outcomes o ON o.decision_id=d.id
           WHERE (? IS NULL OR d.id=?) AND (? IS NULL OR d.attempt_id=?)
           AND (? IS NOT NULL OR d.status='open' OR d.id IN (
              SELECT id FROM decisions WHERE status!='open' ORDER BY rowid DESC LIMIT 200))
           ORDER BY d.status='open' DESC, d.rowid DESC""",
        did,
        did,
        owner,
        owner,
        did,
    )
    for row in rows:
        row["options"] = json.loads(row["options"])
        row["messages"] = json.loads(row["messages"])
        row["owner_role"] = "worker" if row["task_id"] else "coordinator"
        row["phase"] = _phase(row)
        del row["ack"], row["decision_revision"]
    return rows


def thread(s, sid, decision_id):
    s.binding(sid)
    rows = decisions(s, did=decision_id, owner=sid)
    need(rows and isinstance(decision_id, str), "Percakapan tidak ditemukan pada sesi ini.")
    return rows[0]


def _open(s, did, revision):
    d = s.one("SELECT * FROM decisions WHERE id=?", did)
    need(
        type(revision) is int and d["status"] == "open" and d["revision"] == revision,
        "Pertanyaan sudah berubah atau diputuskan. Segarkan Inbox.",
    )
    if d["task_id"]:
        task = s.task(d["task_id"])
        a = s.binding(d["attempt_id"])
        need(
            task["attempt_id"] == d["attempt_id"]
            and task["state"] == "needs_decision"
            and a["task_id"] == d["task_id"]
            and a["ack"] == a["brief_rev"],
            "Keputusan bukan untuk tugas aktif.",
        )
    else:
        lead = s.lead()
        need(not lead or lead["id"] == d["attempt_id"], "Koordinator berubah. Segarkan Inbox.")
    return d


def _last(s, did):
    return s.one(
        "SELECT * FROM decision_messages WHERE decision_id=? ORDER BY id DESC LIMIT 1",
        did,
        optional=True,
    )


def _append(s, d, role, body):
    user = role == "user"
    owner = d["attempt_id"] if d["task_id"] else "lead"
    event = s.event(
        d["task_id"], "decision_ask" if user else "decision_reply", d["id"], owner if user else None
    )
    s.sql(
        "INSERT INTO decision_messages(decision_id,role,body,at,event_id) VALUES(?,?,?,?,?)",
        (d["id"], role, body, now(), event),
    )
    s.sql("UPDATE decisions SET revision=revision+1 WHERE id=?", (d["id"],))
    return {"id": d["id"], "revision": d["revision"] + 1, "event_id": event}


def ask(s, did, revision, message):
    body = clean(message, 2000)
    with s.tx():
        d = _open(s, did, revision)
        last = _last(s, did)
        need(
            not last or last["role"] == "agent",
            "Tunggu balasan agen atau konfirmasikan keputusan akhir.",
        )
        return _append(s, d, "user", body)


def reply(s, sid, decision_id, revision, message):
    body = clean(message, 2000)
    with s.tx():
        s.binding(sid)
        d = _open(s, decision_id, revision)
        need(d["attempt_id"] == sid, "Balas hanya percakapan milik sesi ini.")
        last = _last(s, decision_id)
        need(last and last["role"] == "user", "Tidak ada pertanyaan lanjutan yang menunggu.")
        s.sql(
            "UPDATE deliveries SET state='acked' WHERE target=? AND event_id=? AND state!='cancelled'",
            (sid, last["event_id"]),
        )
        return _append(s, d, "agent", body)


def _forward(s, d, selected, custom):
    # The final user decision is the only action that can advance the brief.
    a = s.binding(d["attempt_id"])
    tid = d["task_id"]
    task = s.task(tid)
    need(
        tid
        and task["attempt_id"] == a["id"]
        and a["task_id"] == tid
        and task["state"] == "needs_decision"
        and a["ack"] == a["brief_rev"],
        "Keputusan bukan untuk tugas aktif.",
    )
    revision = a["brief_rev"] + 1
    brief = a["brief"] + "\nKeputusan untuk " + d["question"] + " = " + selected
    s.sql("UPDATE sessions SET brief=?,brief_rev=? WHERE id=?", (brief, revision, a["id"]))
    s.sql("UPDATE decisions SET status='forwarded' WHERE id=?", (d["id"],))
    event = s.event(tid, "follow_up", d["id"], a["id"])
    s.sql("INSERT INTO decision_outcomes VALUES(?,?,?,?)", (d["id"], custom, event, revision))
    return {"event_id": event, "revision": revision}


def answer(s, did, revision, option=None, *, text=None):
    need((option is None) != (text is None), "Pilih satu opsi atau tulis jawaban sendiri.")
    custom = clean(text, 2000) if text is not None else None
    with s.tx():
        d = _open(s, did, revision)
        selected = custom or next(
            (x["label"] for x in json.loads(d["options"]) if x["id"] == option), None
        )
        need(selected, "Pilihan jawaban tidak valid.")
        last = _last(s, did)
        if last and last["role"] == "user":
            s.sql(
                "UPDATE deliveries SET state='cancelled' WHERE event_id=? AND state!='acked'",
                (last["event_id"],),
            )
            s.sql("DELETE FROM lead_mail WHERE event_id=?", (last["event_id"],))
        s.sql(
            "UPDATE decisions SET answer=?,status='answered',revision=revision+1 WHERE id=?",
            (option, did),
        )
        if d["task_id"]:
            s.event(d["task_id"], "answer", did)
            event = _forward(s, d, selected, custom)["event_id"]
        else:
            event = s.event(None, "decision_confirm", did, "lead")
            s.sql("INSERT INTO decision_outcomes VALUES(?,?,?,NULL)", (did, custom, event))
    return {
        "id": did,
        "answer": option,
        "custom_answer": custom,
        "event_id": event,
        "revision": revision + 1,
    }


def follow_up(s, task_id, attempt_id, decision_id):
    """Accept older answered rows and replay a receipt without a second wake-up."""
    with s.tx():
        a = s.binding(attempt_id)
        need(task_id and a["task_id"] == task_id, "Periksa sesi worker.")
        d = s.one(
            "SELECT * FROM decisions WHERE id=? AND attempt_id=? AND task_id=?",
            decision_id,
            attempt_id,
            task_id,
        )
        if d["status"] == "forwarded":
            return s.one(
                "SELECT event_id,brief_rev AS revision FROM decision_outcomes WHERE decision_id=?",
                decision_id,
            )
        need(d["status"] == "answered", "Keputusan belum dijawab.")
        selected = next(
            (o["label"] for o in json.loads(d["options"]) if o["id"] == d["answer"]), None
        )
        need(selected, "Pilihan jawaban tidak valid.")
        return _forward(s, d, selected, None)


def acknowledge(s, sid, decision_id, revision):
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya koordinator dapat menerima keputusan ini.")
        d = s.one(
            """SELECT d.status,d.revision,o.event_id FROM decisions d
                  JOIN decision_outcomes o ON o.decision_id=d.id
                  WHERE d.id=? AND d.task_id IS NULL AND d.attempt_id=?""",
            decision_id,
            sid,
        )
        need(
            type(revision) is int
            and d["revision"] == revision
            and d["status"] in ("answered", "forwarded"),
            "Keputusan belum dikonfirmasi atau revisi sudah berubah.",
        )
        if d["status"] == "answered":
            s.sql("UPDATE decisions SET status='forwarded' WHERE id=?", (decision_id,))
            s.sql(
                "UPDATE deliveries SET state='acked' WHERE target=? AND event_id=?",
                (sid, d["event_id"]),
            )
            s.event(None, "decision_ack", decision_id)
    return {"id": decision_id, "phase": "resumed"}


def notify(s, result):
    """Best effort after commit. Never transmit raw user text to a terminal."""
    from . import hc

    row = s.one(
        """SELECT target,state FROM deliveries WHERE event_id=?""",
        result["event_id"],
        optional=True,
    )
    if row and row["state"] in ("pending", "inbox_pending"):
        try:
            hc.deliver(s, row["target"])
        except (ValueError, OSError, subprocess.SubprocessError, sqlite3.Error):
            pass
    delivery = s.one(
        "SELECT state FROM deliveries WHERE event_id=?", result["event_id"], optional=True
    )
    state = delivery["state"] if delivery else "pending"
    if state in ("uncertain", "sending"):
        result["notice"] = (
            "Pesan tersimpan. Pengiriman belum terkonfirmasi. Periksa tab agen sebelum mencoba lagi."
        )
    elif state in ("pending", "inbox_pending"):
        state = "pending"
        result["notice"] = (
            "Pesan tersimpan. Menunggu agen siap. Perbarui sesi jika masih memakai versi lama."
        )
    return {**result, "delivery": state}


def idea(s, text):
    with s.tx():
        ident = uid("i")
        s.sql("INSERT INTO ideas(id,text) VALUES(?,?)", (ident, clean(text, 1000)))
        s.event(None, "idea", ident, "lead")
    return {"id": ident}


def ack_event(s, sid, event_id):
    with s.tx():
        need(
            s.sql(
                """UPDATE deliveries SET state='acked' WHERE target=? AND event_id=?
                   AND event_id NOT IN (SELECT id FROM events WHERE kind IN ('decision_ask','decision_confirm'))""",
                (sid, event_id),
            ).rowcount,
            "Event tidak ada atau perlu reply_decision atau ack_decision.",
        )
    return {"ack": event_id}
