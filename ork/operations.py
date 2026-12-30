import sqlite3

from . import connectors
from .grants import approve_scope, prepare_grant

# Older Store instances lazily import prepare_grant from here.
__all__ = ["approve_scope", "metrics", "prepare_grant", "sync_items"]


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


def metrics(s):
    rows = s.rows("""SELECT state,count(*) AS n FROM tasks GROUP BY state""")
    stats = s.one("""WITH spans AS (SELECT task_id, min(at) AS start,max(at) AS finish FROM events
       WHERE kind IN ('queued','done') GROUP BY task_id HAVING count(DISTINCT kind)=2)
       SELECT round(avg((julianday(finish)-julianday(start))*86400),1) AS avg_task_seconds FROM spans""")
    pending = s.one("""SELECT count(*) AS pending_decisions FROM decisions WHERE status='open'""")
    delay = s.one("""SELECT round(avg((julianday(a.at)-julianday((SELECT max(b.at) FROM events b
        WHERE b.task_id=a.task_id AND b.kind='needs_decision' AND b.id<a.id)))*86400),1) AS avg_decision_seconds
        FROM events a WHERE a.kind='answer'""")
    return dict(
        tasks={r["state"]: r["n"] for r in rows},
        **stats,
        **pending,
        **delay,
        tokens=s.sql("SELECT sum(tokens) FROM usage_totals").fetchone()[0],
        cost=None,
    )
