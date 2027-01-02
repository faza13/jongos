"""Require evidence-based comparison of ordinary reports planned by Claudia."""

import json

from .common import clean, need, slug

VERDICTS = ("compatible", "independent", "conflict", "uncertain")
_OPEN = ("pending", "conflict", "uncertain")


def install(s):
    s.sql("""CREATE TABLE IF NOT EXISTS semantic_pairs(
        id INTEGER PRIMARY KEY, request_id TEXT NOT NULL,
        first_task TEXT NOT NULL REFERENCES tasks, first_report TEXT NOT NULL REFERENCES reports,
        second_task TEXT NOT NULL REFERENCES tasks, second_report TEXT NOT NULL REFERENCES reports,
        verdict TEXT NOT NULL DEFAULT 'pending', event_id INTEGER REFERENCES events,
        UNIQUE(first_report,second_report))""")
    s.sql("CREATE INDEX IF NOT EXISTS semantic_request ON semantic_pairs(request_id)")


def announce(s, task):
    # Integration jobs also carry planner provenance. They evaluate the already
    # assembled result and must not introduce new upstream obligations.
    rows = s.rows(
        """SELECT t.id,r.id report_id FROM tasks t
        JOIN model_planners p ON p.task_id=t.id
        JOIN reports r ON r.attempt_id=t.attempt_id
        WHERE t.request_id=? AND t.state IN ('review','done')
          AND NOT EXISTS (SELECT 1 FROM metadata WHERE key='integration-runner:'||t.id)
          AND NOT EXISTS (SELECT 1 FROM integration_runs i,json_each(i.body,'$.reviewers') v
                          WHERE i.request_id=t.request_id AND v.value=t.id)
          AND json_extract(r.body,'$.outcome') IN ('PASS','ISSUES')
          AND NOT EXISTS (SELECT 1 FROM verification_qa q WHERE q.qa_id=t.id)
          AND NOT EXISTS (SELECT 1 FROM metadata WHERE key='investigation_source:'||t.id)
        ORDER BY t.id""",
        task["request_id"],
    )
    current = next((row for row in rows if row["id"] == task["id"]), None)
    if not current:
        return
    for other in rows:
        if other is current:
            continue
        first, second = sorted((current, other), key=lambda item: item["id"])
        pair_id = s.sql(
            """INSERT INTO semantic_pairs
                (request_id,first_task,first_report,second_task,second_report)
                VALUES(?,?,?,?,?)""",
            (
                task["request_id"],
                first["id"],
                first["report_id"],
                second["id"],
                second["report_id"],
            ),
        ).lastrowid
        s.event(
            task["id"],
            "semantic_pending",
            f"Bandingkan makna kedua laporan lewat assess_semantics, pair_id {pair_id} · {first['report_id']} ↔ {second['report_id']}",
            "lead",
            detail={"pair_id": pair_id, "first": first, "second": second},
        )


_CURRENT = """ FROM semantic_pairs p
    JOIN tasks a ON a.id=p.first_task AND a.state IN ('review','done')
    JOIN tasks b ON b.id=p.second_task AND b.state IN ('review','done')
    JOIN reports x ON x.id=p.first_report AND x.attempt_id=a.attempt_id
    JOIN reports y ON y.id=p.second_report AND y.attempt_id=b.attempt_id
    LEFT JOIN event_context c ON c.event_id=p.event_id """


def pending(s, request_id):
    return s.rows(
        """SELECT p.id pair_id,p.first_task,p.first_report,p.second_task,p.second_report,
                p.verdict, json_extract(c.detail,'$.reason') reason"""
        + _CURRENT
        + "WHERE p.request_id=? AND p.verdict IN (?,?,?) ORDER BY p.id",
        slug(request_id),
        *_OPEN,
    )


def for_task(s, task, consumer=None):
    tid = task["id"]
    return [
        pair
        for pair in pending(s, task["request_id"])
        if tid in (pair["first_task"], pair["second_task"])
        and consumer not in (pair["first_task"], pair["second_task"])
    ]


def require(s, task, consumer=None):
    pairs = for_task(s, task, consumer)
    if pairs:
        pair = pairs[0]
        raise ValueError(
            f"Periksa semantic_pairs dan assess_semantics untuk pair_id {pair['pair_id']} ({pair['verdict']})."
        )

    # A read/write pair temporarily disappears when one author is correcting a
    # report. Do not approve the other side during that interval.
    waiting = s.one(
        """SELECT peer.id FROM semantic_pairs p JOIN tasks peer
        ON (p.first_task=? AND p.second_task=peer.id) OR (p.second_task=? AND p.first_task=peer.id)
        WHERE p.request_id=? AND peer.id IS NOT ? AND peer.state IN ('running','starting','needs_decision','blocked')
          AND p.verdict IN ('pending','uncertain','conflict')
        LIMIT 1""",
        task["id"],
        task["id"],
        task["request_id"],
        consumer,
        optional=True,
    )
    need(
        not waiting, f"Tunggu laporan pembanding yang sedang direvisi {waiting and waiting['id']}."
    )


def _quote(body, text):
    report = json.loads(body)
    quote = " ".join(clean(text, 320).split())
    passages = [
        report["summary"],
        *report["gaps"],
        *(e["finding"] for e in report["evidence"]),
        *(c["name"] for c in report["checks"]),
    ]
    normalized = [" ".join(p.split()) for p in passages]
    need(
        (len(quote) >= 4 or quote in normalized) and any(quote in p for p in normalized),
        "Kutip 4–320 karakter persis dari summary, evidence.finding, checks.name atau gaps tiap laporan. Kutip utuh bila lebih pendek.",
    )
    return quote


def assess(
    s,
    sid,
    pair_id,
    first_quote,
    second_quote,
    verdict,
    reason,
    support_report_id=None,
    decision_id=None,
):
    need(
        type(pair_id) is int and 0 < pair_id < 2**63 and verdict in VERDICTS,
        "Pasangan atau hasil tidak valid.",
    )
    with s.tx():
        need(not s.binding(sid)["task_id"], "Hanya Claudia boleh menilai perbandingan.")
        pair = s.one(
            "SELECT p.*,x.body first_body,y.body second_body,c.detail" + _CURRENT + "WHERE p.id=?",
            pair_id,
            optional=True,
        )
        need(pair, "Pasangan tidak aktif. Periksa semantic_pairs terbaru.")
        detail = {
            "pair_id": pair_id,
            "first_task": pair["first_task"],
            "second_task": pair["second_task"],
            "first_report": pair["first_report"],
            "second_report": pair["second_report"],
            "first_quote": _quote(pair["first_body"], first_quote),
            "second_quote": _quote(pair["second_body"], second_quote),
            "verdict": verdict,
            "reason": clean(reason, 1000),
            "support_report_id": support_report_id,
            "decision_id": decision_id,
        }
        if json.loads(pair["detail"] or "{}") == detail:
            return {"event_id": pair["event_id"], **detail}
        need(pair["verdict"] in _OPEN, "Penilaian sudah tercatat untuk kedua laporan ini.")
        if pair["verdict"] != "pending":
            # Reclassification requires new, request-local evidence. Never use a
            # free-text waiver to clear a conflict, or replay a stale assessment.
            need(
                bool(support_report_id) != bool(decision_id),
                "Sertakan satu laporan investigasi baru atau keputusan yang diterima.",
            )
            if support_report_id:
                need(
                    s.one(
                        """SELECT 1 FROM tasks t JOIN reports r ON r.attempt_id=t.attempt_id
                    JOIN events e ON e.task_id=t.id AND e.kind='review'
                    WHERE t.request_id=? AND t.mode='read' AND t.state IN ('review','done')
                    AND EXISTS (SELECT 1 FROM metadata WHERE key='investigation_source:'||t.id
                                AND value IN (?,?))
                    AND r.id=? AND e.id>?
                    AND json_extract(r.body,'$.outcome') IN ('PASS','ISSUES')""",
                        pair["request_id"],
                        pair["first_report"],
                        pair["second_report"],
                        slug(support_report_id),
                        pair["event_id"],
                        optional=True,
                    ),
                    "Perlu laporan investigasi aktif yang lebih baru dalam permintaan ini.",
                )
            else:
                need(
                    pair["verdict"] == "uncertain",
                    "Konflik terbukti memerlukan koreksi atau hasil investigasi baru.",
                )
                need(
                    s.one(
                        """SELECT 1 FROM decisions d JOIN decision_tracking t ON t.decision_id=d.id
                         JOIN decision_outcomes o ON o.decision_id=d.id
                         WHERE d.id=? AND t.request_id=? AND d.status='forwarded' AND o.event_id>?""",
                        slug(decision_id),
                        pair["request_id"],
                        pair["event_id"],
                        optional=True,
                    ),
                    "Tunggu keputusan baru yang sudah diterima dalam permintaan ini.",
                )
        else:
            need(
                support_report_id is None and decision_id is None,
                "Bukti tambahan hanya untuk penilaian ulang.",
            )
        kind = "semantic_" + ("clear" if verdict in ("compatible", "independent") else verdict)
        event = s.event(
            pair["second_task"],
            kind,
            f"Pasangan {pair_id} · {verdict} · {detail['reason']}",
            detail=detail,
        )
        s.sql(
            "UPDATE semantic_pairs SET verdict=?,event_id=? WHERE id=?", (verdict, event, pair_id)
        )
        return {"event_id": event, **detail}
