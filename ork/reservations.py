"""Validate a queued task before committing the worker binding and its slot."""

import json
from pathlib import Path

from . import limits
from .common import CapacityFull, encode, need, scoped_paths, uid
from .sources import read_snapshot


def _check_ready(s, task, revision):
    from .dependencies import dependency_results

    need(
        task["revision"] == revision and task["state"] == "queued",
        "Tugas sudah diambil atau revisi usang",
    )
    dependency_results(s, task)
    capacity = limits.current(s)
    if not capacity["available_workers"]:
        raise CapacityFull(
            f"Slot worker penuh ({capacity['active_workers']}/{capacity['max_workers']}). "
            "Periksa ork limits. Tugas tetap di antrean."
        )

    from . import scheduler

    scheduler.check_slot(s, task, capacity)


def scope_queued(s, tid, revision, paths):
    """Pin a previously unscoped write. Never replace a grant or an attempt."""
    from . import checkouts
    from .grants import prepare_grant

    paths = scoped_paths(paths)

    def record(batch):
        task = s.task(tid)
        _check_ready(s, task, revision)
        need(task["mode"] == "write" and not task["attempt_id"], "Bukan tugas tulis baru")
        old = s.one("SELECT * FROM grants WHERE task_id=?", tid, optional=True)
        if old:
            need(
                old["approval"] == "automatic" and old["paths"] == encode(paths),
                "Cakupan sudah ditetapkan dan tidak boleh diganti",
            )
            return
        base = s.project_base(task["project"])
        prepare_grant(s, task, base, paths, batch, automatic=True)

    checkouts.publish(s, tid, record)


def reserve(s, tid, revision, *, paths=None):
    if paths is not None:
        scope_queued(s, tid, revision, paths)
    task = s.task(tid)
    project = s.project(task["project"])
    plain = project["kind"] == "folder"
    folder = Path(project["root"])
    from . import recurring_checks

    recurring_checks.verify_project(s, tid)
    sha = s.project_base(task["project"])
    baseline = None
    if task["mode"] == "read":
        baseline = sha if plain else read_snapshot(folder)
    else:
        grant = s.one("SELECT * FROM grants WHERE task_id=?", tid, optional=True)
        need(
            grant,
            "Cakupan file belum ada. Claudia perlu menentukan file lalu memanggil "
            "dispatch dengan task_id dan revision yang sama serta paths berisi nama file relatif.",
        )
        folder = Path(grant["checkout"])
        need(
            folder.resolve() == folder and grant["base_sha"] == sha,
            "Salinan atau basis berubah",
        )
        from .snapshots import checkout_changes

        diff = checkout_changes(s, task, folder, sha, json.loads(grant["paths"]))
        need(
            diff["ok"] and not diff["changed_files"],
            "Salinan atau worktree berubah sebelum penugasan",
        )
    with s.tx():
        task = s.task(tid)
        s.project(task["project"])
        return reserve_worker(s, task, revision, folder, sha, baseline, task["title"])


def reserve_worker(s, task, revision, folder, sha, baseline, brief):
    """Shared capacity, dependency and write guards for fresh and resumed work."""
    need(s.db.in_transaction, "Reservasi memerlukan transaksi")
    from . import models, recurring_checks

    tid = task["id"]
    recurring_checks.verify_project(s, tid)
    _check_ready(s, task, revision)
    model = models.selection(s, tid)
    if task["mode"] == "write":
        from . import conflicts

        project = s.project(task["project"])
        grant = s.one("SELECT paths FROM grants WHERE task_id=?", tid)
        problems = conflicts.check(
            s, [(tid, project["root"], json.loads(grant["paths"]))], task["request_id"]
        )
        need(not problems, " ".join(problems))
        need(
            not s.one(
                "SELECT id FROM sessions WHERE active AND root=?",
                str(folder),
                optional=True,
            ),
            "Worktree terpakai",
        )
    aid = uid("a")
    display = s._next_worker_name(task["job"])
    s.sql(
        "INSERT INTO sessions(id,task_id,root,base_sha,brief,display_name) VALUES(?,?,?,?,?,?)",
        (aid, tid, str(folder), sha, brief, display),
    )
    models.pin(s, aid, model)
    if baseline:
        s.sql("INSERT INTO snapshots VALUES(?,?)", (aid, baseline))
    s.sql("UPDATE tasks SET attempt_id=? WHERE id=?", (aid, tid))
    s.change(tid, "starting", "Menunggu konfirmasi worker")
    return s.binding(aid)
