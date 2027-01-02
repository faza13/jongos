"""Inbox decisions. Discussion is revisioned separately from the worker brief."""

import json
import sqlite3
import subprocess

from . import decision_policy
from .common import clean, encode, need, now, slug, uid

CATEGORIES = ("business", "scope", "risk", "clarification", "technical", "other")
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


def request(
    s,
    sid,
    question,
    options,
    recommendation,
    *,
    category=None,
    decision_key=None,
    subject_task_id=None,
    request_id=None,
    qa_recheck_task_id=None,
    blocked_report_id=None,
    resume_options=None,
    **details,
):
    if request_id is not None:
        slug(request_id)
    need(category is None or category in CATEGORIES, "Kategori keputusan tidak valid.")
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
    if blocked_report_id is not None or resume_options is not None:
        slug(blocked_report_id)
        need(
            details
            and qa_recheck_task_id is None
            and isinstance(resume_options, list)
            and resume_options
            and all(isinstance(x, str) for x in resume_options)
            and len(set(resume_options)) == len(resume_options)
            and set(resume_options) <= {o["id"] for o in opts},
            "Isi resume_options dengan ID opsi yang melanjutkan laporan BLOCKED.",
        )
        resume_options = sorted(resume_options)
        for option in opts:
            action = "Lanjut otomatis" if option["id"] in resume_options else "Tetap terhambat"
            option["explanation"] = f"{action} · {blocked_report_id}. " + option["explanation"]
    fields["options"] = encode(opts)
    fields["recommendation"] = recommendation
    with s.tx():
        a = s.binding(sid)
        tid = a["task_id"]
        if blocked_report_id:
            need(not tid, "Hanya Claudia bisa mengaitkan laporan BLOCKED.")
            target = s.one(
                """SELECT a.id,t.request_id FROM reports r JOIN sessions a ON a.id=r.attempt_id
                   JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
                   WHERE r.id=? AND t.state='blocked' AND a.active AND a.registered
                   AND json_extract(r.body,'$.outcome')='BLOCKED'""",
                blocked_report_id,
                optional=True,
            )
            need(target, "Laporan BLOCKED atau sesi sudah berubah.")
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
        linked = None
        if tid:
            linked = task["request_id"]
        elif qa_recheck_task_id is not None:
            linked = s.task(qa_recheck_task_id)["request_id"]
        elif blocked_report_id:
            linked = target["request_id"]
        if linked:
            need(request_id in (None, linked), "ID permintaan tidak cocok dengan tugas.")
            request_id = linked
        special = blocked_report_id is not None or qa_recheck_task_id is not None
        need(
            not special or (decision_key is None and subject_task_id is None),
            "Jangan gabungkan kaitan keputusan dengan pemulihan atau cek QA.",
        )
        need(
            not (category == "technical" and blocked_report_id),
            "Gunakan diagnosis dan resume_blocked untuk pemulihan teknis.",
        )
        if tid and category == "technical":
            need(task["state"] == "running", "Tunggu keputusan akhir dan ack revisi baru.")
        if not details:
            need(decision_key is None and subject_task_id is None, "Lengkapi rincian keputusan.")
        if (
            not special
            and (details or category == "technical")
            and (not tid or task["state"] == "running")
        ):
            routed = decision_policy.route(
                s,
                a,
                request_id,
                category,
                {"context": "Periksa tugas aktif.", **fields},
                decision_key,
                subject_task_id,
            )
            if routed:
                return routed
        pending = s.rows(
            """SELECT d.*, track.request_id,k.decision_key,k.subject_id, x.context, x.recommendation_reason, x.impact, q.value qa_recheck_task_id,
                      b.report_id AS blocked_report_id
               FROM decisions d LEFT JOIN decision_details x ON x.decision_id=d.id
               LEFT JOIN decision_bindings k ON k.decision_id=d.id
               LEFT JOIN decision_tracking track ON track.decision_id=d.id
               LEFT JOIN blocked_decisions b ON b.decision_id=d.id
               LEFT JOIN metadata q ON q.key='qa_recheck:' || d.id
               WHERE d.attempt_id=? AND d.status='open'""",
            sid,
        )
        for d in pending:
            if (
                (linked is not None or d["request_id"] == request_id)
                and d["decision_key"] == decision_key
                and d["subject_id"] == subject_task_id
                and d["blocked_report_id"] == blocked_report_id
                and d["qa_recheck_task_id"] == qa_recheck_task_id
                and all(d[key] == value for key, value in fields.items())
            ):
                return {"id": d["id"], "status": "open"}
        if tid:
            need(not pending, "Masih ada pertanyaan terbuka. Gunakan thread yang sama.")
            need(task["state"] == "running", "Tunggu keputusan akhir dan ack revisi baru.")
        if blocked_report_id:
            need(
                not s.one(
                    """SELECT 1 FROM blocked_decisions b JOIN decisions d ON d.id=b.decision_id
                   WHERE b.report_id=? AND d.status IN ('open','answered')""",
                    blocked_report_id,
                    optional=True,
                ),
                "Ikuti keputusan Inbox yang masih menunggu untuk laporan ini.",
            )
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
        if decision_key is not None or subject_task_id is not None:
            if subject_task_id is not None:
                need(
                    s.task(subject_task_id)["state"] not in ("done", "cancelled", "failed"),
                    "Pilih tugas yang masih aktif.",
                )
            s.sql(
                "INSERT INTO decision_bindings VALUES(?,?,?)", (did, decision_key, subject_task_id)
            )
        if qa_recheck_task_id is not None:
            # Claudia's thread stays global. Scope retries to the same verification target.
            s.sql(
                "INSERT INTO metadata(key,value) VALUES(?,?)",
                ("qa_recheck:" + did, qa_recheck_task_id),
            )
        if blocked_report_id:
            s.sql(
                "INSERT INTO blocked_decisions VALUES(?,?,?,?)",
                (did, blocked_report_id, target["id"], encode(resume_options)),
            )
        if details:
            s.sql(
                """INSERT INTO decision_details(decision_id,context,recommendation_reason,impact)
                VALUES(?,?,?,?)""",
                (did, fields["context"], fields["recommendation_reason"], fields["impact"]),
            )
        if tid:
            event = s.change(tid, "needs_decision", fields["question"], "lead")
        else:
            event = s.event(None, "needs_decision", did, request_id=request_id)
        s.sql(
            "INSERT INTO decision_tracking VALUES(?,?,?,?)",
            (
                did,
                request_id,
                "qa_recheck" if qa_recheck_task_id else category or "unclassified",
                event,
            ),
        )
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
        """SELECT d.*, k.decision_key,k.subject_id subject_task_id, x.context, x.recommendation_reason, x.impact, t.project,
            q.value qa_recheck_task_id, b.report_id blocked_report_id, b.resume_options,
            coalesce(track.request_id,t.request_id) request_id,
            coalesce(track.category,'unclassified') category,
            CASE WHEN b.decision_id IS NOT NULL THEN
              CASE WHEN w.ack>=o.brief_rev THEN 'acked'
                   WHEN o.brief_rev IS NOT NULL THEN 'queued'
                   WHEN d.status='forwarded' THEN 'held' END
            END recovery_state,
            a.display_name AS owner_name, a.ack, coalesce(o.brief_rev,a.brief_rev) AS decision_revision,
            o.custom_answer, (SELECT json_group_array(json_object(
              'id',m.id,'role',m.role,'body',m.body,'at',m.at))
              FROM (SELECT * FROM decision_messages WHERE decision_id=d.id ORDER BY id) m) messages
           FROM decisions d JOIN sessions a ON a.id=d.attempt_id
           LEFT JOIN tasks t ON t.id=d.task_id
           LEFT JOIN decision_bindings k ON k.decision_id=d.id
           LEFT JOIN decision_tracking track ON track.decision_id=d.id
           LEFT JOIN decision_details x ON x.decision_id=d.id
           LEFT JOIN metadata q ON q.key='qa_recheck:' || d.id
           LEFT JOIN decision_outcomes o ON o.decision_id=d.id
           LEFT JOIN blocked_decisions b ON b.decision_id=d.id
           LEFT JOIN sessions w ON w.id=b.attempt_id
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
        for key in ("decision_key", "subject_task_id"):
            if row[key] is None:
                del row[key]
        if row["blocked_report_id"]:
            row["resume_options"] = json.loads(row["resume_options"])
        else:
            del row["blocked_report_id"], row["resume_options"], row["recovery_state"]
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
    d = s.one(
        """SELECT d.*,track.request_id FROM decisions d
                  LEFT JOIN decision_tracking track ON track.decision_id=d.id WHERE d.id=?""",
        did,
    )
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
        d["task_id"],
        "decision_ask" if user else "decision_reply",
        d["id"],
        owner if user else None,
        request_id=d["request_id"],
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


def _resume_answer(s, did, *, custom_action=None):
    """Replay only the saved choice. The report identifies one exact worker attempt."""
    from .steering import resume_blocked

    row = s.one(
        """SELECT b.*,a.task_id,a.active,d.question,d.options,d.answer,o.custom_answer,o.brief_rev,
                  t.attempt_id AS current_attempt,t.state
           FROM blocked_decisions b JOIN sessions a ON a.id=b.attempt_id
           JOIN tasks t ON t.id=a.task_id
           JOIN decisions d ON d.id=b.decision_id JOIN decision_outcomes o ON o.decision_id=d.id
           WHERE b.decision_id=? AND d.status='answered'""",
        did,
        optional=True,
    )
    if not row:
        return None
    if row["brief_rev"] is None and (
        not row["active"]
        or row["attempt_id"] != row["current_attempt"]
        or row["state"] != "blocked"
    ):
        return {"state": "unavailable", "report_id": row["report_id"]}
    if row["custom_answer"]:
        need(
            custom_action in ("resume", "hold"),
            "Baca jawaban sendiri. Isi custom_action=resume untuk melanjutkan atau hold untuk menunda.",
        )
        if custom_action == "hold":
            need(row["brief_rev"] is None, "Keputusan sudah diteruskan ke worker.")
            return {"state": "held"}
        selected = row["custom_answer"]
    else:
        if row["answer"] not in json.loads(row["resume_options"]):
            return {"state": "held"}
        option = next(o for o in json.loads(row["options"]) if o["id"] == row["answer"])
        selected = option["label"] + " — " + option["explanation"]
    message = f"Pertanyaan: {row['question']}\nKeputusan pengguna: {selected}"
    return resume_blocked(
        s, None, row["task_id"], row["attempt_id"], row["report_id"], message, decision_id=did
    )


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
            event = s.event(None, "decision_confirm", did, "lead", request_id=d["request_id"])
            s.sql("INSERT INTO decision_outcomes VALUES(?,?,?,NULL)", (did, custom, event))
    result = {
        "id": did,
        "answer": option,
        "custom_answer": custom,
        "event_id": event,
        "revision": revision + 1,
    }
    if not d["task_id"] and option is not None:
        # Never roll back a confirmed answer on a transient terminal error. The durable
        # decision_confirm delivery gives Claudia the same idempotent retry on ACK.
        try:
            recovery = _resume_answer(s, did)
            if recovery:
                result["recovery"] = recovery
        except (ValueError, OSError, subprocess.SubprocessError, sqlite3.Error):
            result["notice"] = "Jawaban tersimpan. Claudia akan memeriksa ulang sesi worker."
    return result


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


def acknowledge(s, sid, decision_id, revision, *, custom_action=None):
    current = thread(s, sid, decision_id)
    recovery = None
    if current.get("blocked_report_id") and current["status"] == "answered":
        need(type(revision) is int and current["revision"] == revision, "Revisi sudah berubah.")
        recovery = _resume_answer(s, decision_id, custom_action=custom_action)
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
            s.event(None, "decision_ack", decision_id, request_id=current["request_id"])
    result = {"id": decision_id, "phase": "resumed"}
    if recovery:
        result["recovery"] = recovery
    return result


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


def _resolve_investigation(s, sid, event, follow_up_id, stop_reason):
    request = event["request_id"]
    latest = s.one(
        "SELECT id,body FROM integration_runs WHERE request_id=? ORDER BY rowid DESC LIMIT 1",
        request,
        optional=True,
    )
    if (
        not latest
        or latest["id"] != event["run_id"]
        or s.sql("SELECT 1 FROM integrations WHERE request_id=?", (request,)).fetchone()
    ):
        return  # A newer run or confirmation already superseded the reminder.
    need(
        (follow_up_id is None) != (stop_reason is None),
        "Isi follow_up_id dengan ID tugas lanjutan atau keputusan Inbox. "
        "Gunakan stop_reason hanya untuk hambatan teknis tanpa langkah aman.",
    )
    if stop_reason is not None:
        reason = clean(stop_reason, 500)
        need(len(reason.split()) >= 3, "Jelaskan penghambat teknis berdasarkan bukti.")
        s.event(event["task_id"], "investigation_stopped", reason)
        return
    follow_up_id = slug(follow_up_id)
    decision = s.one(
        """SELECT 1 FROM decisions d LEFT JOIN tasks t ON d.task_id=t.id
           WHERE d.id=? AND d.status IN ('open','answered')
           AND (d.attempt_id=? OR t.request_id=?)""",
        follow_up_id,
        sid,
        request,
        optional=True,
    )
    if decision:
        s.event(event["task_id"], "investigation_decision", follow_up_id)
        return
    task = s.one(
        """SELECT t.id FROM tasks t LEFT JOIN schedules q
           ON q.task_id=t.id AND q.revision=t.revision
           WHERE t.id=? AND t.request_id=? AND t.id!=?
           AND (t.state IN ('starting','running','needs_decision','review')
                OR (t.state='queued' AND q.priority IS NOT NULL AND q.error IS NULL))""",
        follow_up_id,
        request,
        event["task_id"],
        optional=True,
    )
    need(
        task and task["id"] not in {t["task_id"] for t in json.loads(latest["body"])["tasks"]},
        "Pilih tugas lanjutan yang sudah dijadwalkan dalam permintaan ini atau keputusan Inbox.",
    )
    s.event(event["task_id"], "investigation_continued", follow_up_id)


def ack_event(s, sid, event_id, follow_up_id=None, stop_reason=None):
    with s.tx():
        event = s.one(
            """SELECT e.task_id,c.request_id,json_extract(c.detail,'$.run_id') run_id,d.state
               FROM deliveries d JOIN events e ON e.id=d.event_id
               JOIN event_context c ON c.event_id=e.id
               WHERE d.target=? AND d.event_id=? AND e.kind='integration_follow_up'""",
            sid,
            event_id,
            optional=True,
        )
        if event and event["state"] != "acked":
            _resolve_investigation(s, sid, event, follow_up_id, stop_reason)
        need(
            s.sql(
                """UPDATE deliveries SET state='acked' WHERE target=? AND event_id=?
                   AND event_id NOT IN (SELECT id FROM events WHERE kind IN ('decision_ask','decision_confirm'))""",
                (sid, event_id),
            ).rowcount,
            "Event tidak ada atau perlu reply_decision atau ack_decision.",
        )
    return {"ack": event_id}
