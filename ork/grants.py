"""Pin a manual or automatic grant in the publication transaction."""

from pathlib import Path

from . import checkouts, testplan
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
