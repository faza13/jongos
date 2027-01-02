import sqlite3
from collections import Counter

from . import connectors
from .common import slug
from .grants import approve_scope, prepare_grant

# Older Store instances lazily import prepare_grant from here.
__all__ = ["approve_scope", "metrics", "prepare_grant", "request_metrics", "sync_items"]


def sync_items(s, source, scope, rows=None, public=False):
    with sqlite3.connect(":memory:") as staged:
        if rows is None:
            connectors.sync(staged, source, scope, public=public)
        else:
            connectors.import_rows(staged, source, scope, rows)
        items = {
            key: (title, url, updated)
            for key, title, url, updated in staged.execute(
                "SELECT external_id,title,url,updated_at FROM items"
            )
        }
    with s.tx():
        count = connectors._refresh(s.db, source, scope, items)
        s.event(None, "sync", f"{source} · {len(items)} item · {count} baru atau berubah")
    return {"source": source, "changed": count, "open": len(items)}


def request_metrics(s, request_id=None):
    """Count durable questions, never retries, messages or suppressed QA confirmations."""
    if request_id is not None:
        slug(request_id)
    groups = s.rows(
        """WITH samples AS (
            SELECT d.status, coalesce(track.request_id,t.request_id) request_id,
                   CASE WHEN d.task_id IS NULL THEN 'coordinator' ELSE 'worker' END role,
                   coalesce(track.category,'unclassified') category,
                   strftime('%s',finish.at) - strftime('%s',start.at) seconds
            FROM decisions d
            LEFT JOIN decision_tracking track ON track.decision_id=d.id
            LEFT JOIN tasks t ON t.id=d.task_id
            LEFT JOIN events start ON start.id=track.event_id
            LEFT JOIN decision_outcomes o ON o.decision_id=d.id
            LEFT JOIN events finish ON finish.id=o.event_id
        )
        SELECT role, category, status, request_id IS NULL unlinked, count(*) n,
               count(seconds) timed, sum(seconds) duration
        FROM samples WHERE ? IS NULL OR request_id=?
        GROUP BY role, category, status, unlinked""",
        request_id,
        request_id,
    )
    roles, categories, states = Counter(), Counter(), Counter()
    timed = duration = unlinked = 0
    for group in groups:
        n = group["n"]
        roles[group["role"]] += n
        categories[group["category"]] += n
        states[group["status"]] += n
        timed += group["timed"]
        duration += group["duration"] or 0
        unlinked += group["unlinked"] * n
    reviews = s.one(
        """SELECT count(*) rounds,
                  count(*) FILTER (WHERE json_extract(v.body,'$.outcome')='PASS') passed,
                  count(*) FILTER (WHERE json_extract(v.body,'$.outcome')='ISSUES') issues
           FROM code_review_rounds r JOIN tasks t ON t.id=r.task_id
           LEFT JOIN reports v ON v.id=r.review_report_id WHERE ? IS NULL OR t.request_id=?""",
        request_id,
        request_id,
    )
    coordination = s.one(
        """SELECT
        count(*) FILTER (WHERE kind='decision_prevented') technical_deferrals,
        count(*) FILTER (WHERE kind='decision_routed') routed_questions,
        count(*) FILTER (WHERE kind='decision_reused') reused_answers,
        count(*) FILTER (WHERE kind='decision_withdrawn') withdrawn_questions,
        count(*) FILTER (WHERE kind='handoff' AND json_extract(detail,'$.automatic')=1) automatic_handoffs,
        count(*) FILTER (WHERE kind='adaptive_repair') adaptive_repairs,
        count(*) FILTER (WHERE kind='task_replanned') replans,
        count(*) FILTER (WHERE kind='contract_conflict') conflict_alerts,
        count(*) FILTER (WHERE kind='semantic_pending') semantic_pairs,
        count(*) FILTER (WHERE kind='semantic_conflict') semantic_conflicts,
        count(*) FILTER (WHERE kind='semantic_uncertain') semantic_uncertain,
        count(*) FILTER (WHERE kind='semantic_clear') semantic_cleared,
        count(*) FILTER (WHERE kind='behavior_check' AND json_extract(detail,'$.state') IN ('PASS','FAIL')) behavior_checks,
        count(*) FILTER (WHERE kind='behavior_check' AND json_extract(detail,'$.state')='FAIL') behavior_conflicts,
        count(*) FILTER (WHERE kind='behavior_check' AND json_extract(detail,'$.generated')=1) generated_checks,
        count(*) FILTER (WHERE kind='behavior_check' AND json_extract(detail,'$.e2e')=1) e2e_checks,
        count(*) FILTER (WHERE kind='conflict_revision') conflict_revisions,
        count(*) FILTER (WHERE kind='partial_report') partial_reports,
        count(*) FILTER (WHERE kind='code_review_issues') review_issues,
        count(*) FILTER (WHERE kind='steer' AND json_extract(detail,'$.recovery')=1) recoveries,
        count(*) FILTER (WHERE kind='closed') sessions_closed
        FROM events e JOIN event_context c ON c.event_id=e.id
        WHERE ? IS NULL OR c.request_id=?""",
        request_id,
        request_id,
    )
    queue = s.one(
        """WITH intervals AS (
        SELECT e.kind, e.at, lag(kind) OVER w previous, lag(at) OVER w since
        FROM events e JOIN event_context c ON c.event_id=e.id
        WHERE (? IS NULL OR c.request_id=?) AND e.task_id IS NOT NULL
          AND e.kind IN ('scheduled','unscheduled','starting','cancelled','queue_error')
        WINDOW w AS (PARTITION BY e.task_id ORDER BY e.id)
    )
    SELECT count(*) scheduled_starts,
           coalesce(sum(max(0,CAST(strftime('%s',at) AS INTEGER)
                              - CAST(strftime('%s',since) AS INTEGER))),0) queue_seconds
    FROM intervals WHERE kind='starting' AND previous='scheduled'""",
        request_id,
        request_id,
    )
    return {
        "coordination": coordination | queue,
        "request_id": request_id,
        "inbox": {
            "total": sum(states.values()),
            "open": states["open"],
            "unlinked": unlinked,
            "by_role": dict(roles),
            "by_category": dict(categories),
            "by_status": dict(states),
            "timed_answers": timed,
            "avg_answer_seconds": round(duration / timed, 1) if timed else None,
        },
        "code_review": reviews,
    }


def metrics(s):
    rows = s.rows("""SELECT state,count(*) AS n FROM tasks GROUP BY state""")
    stats = s.one("""WITH spans AS (SELECT task_id, min(at) AS start,max(at) AS finish FROM events
       WHERE kind IN ('queued','done') GROUP BY task_id HAVING count(DISTINCT kind)=2)
       SELECT round(avg((julianday(finish)-julianday(start))*86400),1) AS avg_task_seconds FROM spans""")
    activity = request_metrics(s)
    delay = s.one("""SELECT round(avg((julianday(a.at)-julianday((SELECT max(b.at) FROM events b
        WHERE b.task_id=a.task_id AND b.kind='needs_decision' AND b.id<a.id)))*86400),1) AS avg_decision_seconds
        FROM events a WHERE a.kind='answer'""")
    return dict(
        **activity,
        tasks={r["state"]: r["n"] for r in rows},
        **stats,
        pending_decisions=activity["inbox"]["open"],
        **delay,
        tokens=s.sql("SELECT sum(tokens) FROM usage_totals").fetchone()[0],
        cost=None,
    )
