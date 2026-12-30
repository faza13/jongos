import sqlite3
from pathlib import Path

from . import checkouts, connectors
from .common import encode, need


def approve_scope(s, tid, revision, base, paths):
    def record(batch):
        t = s.task(tid)
        need(
            t["mode"] == "write" and t["state"] == "queued" and t["revision"] == revision,
            "Tugas tulis tidak cocok",
        )
        need(s.project_base(t["project"]) == base, "Basis proyek berubah")
        old = s.one("SELECT * FROM grants WHERE task_id=?", tid, optional=True)
        if old:
            need(
                old["base_sha"] == base
                and old["paths"] == encode(paths)
                and Path(old["checkout"]).is_dir(),
                "Persetujuan sebelumnya berbeda",
            )
            return old
        return prepare_grant(s, t, base, paths, batch, automatic=False)

    return checkouts.publish(s, tid, record)


# Older Store instances can still import this module lazily during a live session.
_LEGACY = object()


def prepare_grant(s, task, base, paths, batch=_LEGACY, *, automatic, name=None):
    """Record the grant and its physical prerequisites in the owner's batch."""
    need(
        batch is not None and s.db.in_transaction and task["mode"] == "write",
        "Tugas tulis tidak cocok",
    )
    from . import testplan

    tid = task["id"]
    if not testplan.plan(s, tid):
        testplan.pin(s, task, paths)
    project = s.project(task["project"])
    dest = s.home / "checkouts" / tid
    spec = {
        "id": tid,
        "request_id": task["request_id"],
        "project": task["project"],
        "root": project["root"],
        "kind": project["kind"],
        "base": base,
        "paths": paths,
        "checkout": str(dest),
    }
    approval = "automatic" if automatic else "manual"
    s.sql(
        "INSERT INTO grants(task_id,base_sha,paths,checkout,approval) VALUES(?,?,?,?,?)",
        (tid, base, encode(paths), str(dest), approval),
    )
    if automatic:
        s.event(tid, "auto_grant", f"Izin tulis otomatis · {len(paths)} file · {project['alias']}")
    else:
        s.event(
            tid, "grant", "Salinan siap" if project["kind"] == "folder" else "Worktree siap", "lead"
        )
    if batch is _LEGACY:
        checkouts.prepare(spec)
    else:
        batch[name or checkouts.key(tid)] = spec
    return s.one("SELECT * FROM grants WHERE task_id=?", tid)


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
