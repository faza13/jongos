"""Route technical questions and reuse only scoped, acknowledged choices."""

import hashlib

from .common import clean, encode, need, slug


def _signal(s, actor, request, fields, prior=None):
    """Deliver a request-local message, leaving the worker free to do independent work."""
    tid, sid = actor["task_id"], actor["id"]
    prefix = f"Keputusan {prior} terkait. " if prior else "Kendala teknis. "
    body = prefix + fields["question"] + "\n" + fields["context"]
    key = "route-" + hashlib.sha256(encode([actor["brief_rev"], body]).encode()).hexdigest()
    existing = s.one(
        "SELECT event_id FROM messages WHERE sender=? AND message_id=?", sid, key, optional=True
    )
    if existing:
        eid = existing["event_id"]
    else:
        eid = s.event(tid, "message", f"{request} · {actor['display_name']} → Claudia", "lead")
        s.sql("INSERT INTO messages VALUES(?,?,?,?,?,NULL,?)", (eid, request, sid, key, tid, body))
        s.event(tid, "decision_routed", "Pertanyaan dialihkan ke Claudia", detail={"event_id": eid})
    return {"status": "routed", "event_id": eid, "next_action": "await_coordinator_message"}


def route(s, actor, request, category, fields, key, subject):
    """Called under the Inbox write lock, after assignment and payload validation."""
    tid, sid = actor["task_id"], actor["id"]
    if key is not None:
        slug(key)
        need(request and category, "Sertakan request_id dan category untuk decision_key.")
    if subject is not None:
        target = s.task(slug(subject))
        need(not tid and request == target["request_id"], "Pilih tugas dalam permintaan yang sama.")
    if category == "technical":
        if tid:
            return _signal(s, actor, request, fields)
        need(request, "Sertakan request_id untuk memeriksa pekerjaan teknis.")
        # A label never authorizes a write, accepts a report or chooses an option.
        rows = s.rows(
            """SELECT t.id,t.state,t.mode,t.attempt_id,a.active,r.id report_id,
                      json_extract(r.body,'$.outcome') outcome,g.approval
               FROM tasks t LEFT JOIN sessions a ON a.id=t.attempt_id
               LEFT JOIN reports r ON r.attempt_id=a.id LEFT JOIN grants g ON g.task_id=t.id
               WHERE t.request_id=? AND (? IS NULL OR t.id=?)
               AND t.state IN ('running','review','blocked','needs_decision') LIMIT 2""",
            request,
            subject,
            subject,
        )
        target = rows[0] if len(rows) == 1 else None
        action = "inspect_request_scope"
        if target:
            action = "inspect_task_evidence"
            if target["state"] == "needs_decision":
                action = "check_existing_decision"
            elif target["state"] == "blocked":
                if not target["active"]:
                    action = "check_handoff_eligibility"
                elif target["outcome"] == "BLOCKED":
                    action = "diagnose_blocked_report"
            elif target["state"] == "review" and target["report_id"]:
                action = "inspect_review_and_checks"
        s.event(
            target["id"] if target else subject,
            "decision_prevented",
            "Teknis · " + action,
            request_id=request,
        )
        return {
            "status": "not_required",
            "next_action": action,
            "authorization": False,
            "evidence": target,
        }
    if not request or category not in ("business", "clarification", "scope", "other"):
        return None
    # Only explicitly keyed choices can be shared between assignments. No free-text
    # answer, private discussion or permission is ever copied to another session.
    previous = s.one(
        """SELECT d.*,x.context,x.impact,k.subject_id,k.decision_key,a.ack,o.brief_rev
           FROM decision_tracking t JOIN decisions d ON d.id=t.decision_id
           JOIN decision_details x ON x.decision_id=d.id
           JOIN sessions a ON a.id=d.attempt_id
           LEFT JOIN decision_bindings k ON k.decision_id=d.id
           LEFT JOIN decision_outcomes o ON o.decision_id=d.id
           WHERE t.request_id=? AND t.category=? AND k.subject_id IS ?
           AND k.decision_key IS ? AND (? IS NOT NULL OR (d.attempt_id=? AND d.question=?))
           AND NOT EXISTS(SELECT 1 FROM blocked_decisions WHERE decision_id=d.id)
           AND NOT EXISTS(SELECT 1 FROM metadata WHERE key='qa_recheck:'||d.id)
           ORDER BY d.rowid DESC LIMIT 1""",
        request,
        category,
        subject,
        key,
        key,
        sid,
        fields["question"],
        optional=True,
    )
    if not previous or previous["status"] == "cancelled":
        return None
    if any(previous[k] != fields[k] for k in ("context", "impact", "options")):
        return None
    did = previous["id"]
    owned = previous["attempt_id"] == sid
    # A shared request can span multiple projects. Do not propagate a worker's
    # local answer to a different project or guess a global question's project.
    if not owned and (tid or previous["task_id"]):
        if tid and previous["task_id"]:
            same_project = s.task(tid)["project"] == s.task(previous["task_id"])["project"]
        else:
            same_project = (
                len(
                    s.rows("SELECT DISTINCT project FROM tasks WHERE request_id=? LIMIT 2", request)
                )
                == 1
            )
        if not same_project:
            return None
    if previous["status"] == "open" and owned:
        return {"id": did, "status": "open"}
    if (
        previous["status"] == "forwarded"
        and previous["answer"]
        and (not previous["task_id"] or previous["brief_rev"] is not None)
        and (not previous["task_id"] or previous["ack"] >= previous["brief_rev"])
        and category in ("business", "clarification")
        and previous["question"] == fields["question"]
        and not s.one("SELECT 1 FROM decision_messages WHERE decision_id=?", did, optional=True)
    ):
        s.event(tid, "decision_reused", "Pilihan terkonfirmasi · " + did, request_id=request)
        return {
            "id": did,
            "status": "reused",
            "answer": previous["answer"],
            "next_action": "apply_within_existing_scope",
        }
    if not owned and tid:
        return _signal(s, actor, request, fields, did)
    if key or previous["status"] == "answered" or category in ("business", "clarification"):
        return {"id": did, "status": "check_existing", "next_action": "compare_before_acting"}
    return None


def withdraw(s, sid, decision_id, revision, task_id, task_revision, reason):
    """Withdraw an untouched, obsolete coordinator clarification without answering it."""
    reason = clean(reason, 400)
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya Claudia dapat menarik pertanyaan.")
        task = s.task(slug(task_id))
        need(
            type(task_revision) is int
            and task["revision"] == task_revision
            and task["state"] in ("done", "cancelled"),
            "Tugas belum final atau revisi berubah.",
        )
        need(
            type(revision) is int
            and revision == 1
            and s.one(
                """SELECT 1 FROM decisions d JOIN decision_bindings b ON b.decision_id=d.id
               JOIN decision_tracking t ON t.decision_id=d.id
               WHERE d.id=? AND d.attempt_id=? AND d.task_id IS NULL
                 AND d.status='open' AND d.revision=? AND d.answer IS NULL
                 AND b.subject_id=? AND t.request_id=? AND t.category IN ('clarification','other')
                 AND NOT EXISTS (SELECT 1 FROM decision_messages WHERE decision_id=d.id)
                 AND NOT EXISTS (SELECT 1 FROM decision_outcomes WHERE decision_id=d.id)
                 AND NOT EXISTS (SELECT 1 FROM blocked_decisions WHERE decision_id=d.id)
                 AND NOT EXISTS (SELECT 1 FROM metadata WHERE key='qa_recheck:'||d.id)""",
                slug(decision_id),
                sid,
                revision,
                task_id,
                task["request_id"],
                optional=True,
            ),
            "Periksa pemilik, kaitan tugas, jenis dan revisi pertanyaan yang belum ditanggapi.",
        )
        s.sql(
            "UPDATE decisions SET status='cancelled',revision=revision+1 WHERE id=?", (decision_id,)
        )
        s.event(
            task_id,
            "decision_withdrawn",
            f"{decision_id} · {reason}",
            detail={"decision_id": decision_id, "revision": task_revision},
        )
    return {"id": decision_id, "status": "cancelled", "revision": revision + 1}


def consult(s, sid, question, evidence):
    with s.tx():
        actor = s.binding(sid)
        need(actor["task_id"], "Khusus worker.")
        task = s.task(actor["task_id"])
        need(
            task["state"] == "running"
            and task["attempt_id"] == sid
            and actor["brief_rev"] == actor["ack"],
            "Baca dan akui revisi tugas aktif.",
        )
        return _signal(
            s,
            actor,
            task["request_id"],
            {"question": clean(question, 500), "context": clean(evidence, 600)},
        )
