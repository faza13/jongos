import json
import os
import subprocess
from pathlib import Path

from . import limits, migrations
from .common import CapacityFull, clean, encode, need, now, scoped_paths, slug, uid
from .database import Database
from .identity import job_for, worker_name
from .sources import _plain_root, git, git_environment, read_snapshot

# Old MCP processes can still resolve these names when they first import a tool.
__all__ = [
    "CapacityFull",
    "Store",
    "_plain_root",
    "clean",
    "encode",
    "git",
    "git_environment",
    "need",
    "now",
    "read_snapshot",
    "scoped_paths",
    "slug",
    "uid",
]

# Keep the original project row for task history and the unique root binding in v2.
_REMOVED_PROJECT = "project_removed:"
_ACTIVE_PROJECTS = """
    SELECT alias, root, kind FROM projects
    WHERE NOT EXISTS (SELECT 1 FROM metadata WHERE key = ? || projects.alias)
"""


class Store(Database):
    def __init__(self, home=None):
        super().__init__(home)
        try:
            self.instance = migrations.install(self)
        except BaseException:
            self.close()
            raise

    def _next_worker_name(self, job):
        rows = self.rows("SELECT display_name FROM sessions WHERE active AND task_id IS NOT NULL")
        return worker_name(job, (row["display_name"] for row in rows))

    def event(self, tid, kind, summary, target=None, *, request_id=None, detail=None):
        eid = self.sql(
            "INSERT INTO events(task_id,kind,summary,at) VALUES(?,?,?,?)",
            (tid, kind, summary[:600], now()),
        ).lastrowid
        if tid:
            self.sql(
                """INSERT INTO event_context
                     SELECT ?,request_id,attempt_id,? FROM tasks WHERE id=?""",
                (eid, encode(detail) if detail else None, tid),
            )
        elif request_id:
            self.sql(
                "INSERT INTO event_context VALUES(?,?,NULL,?)",
                (eid, request_id, encode(detail) if detail else None),
            )
        if target == "lead":
            lead = self.lead()
            target = lead and lead["id"]
            if not target:
                self.sql("INSERT INTO lead_mail VALUES(?)", (eid,))
        if target:
            # Older coordinator processes poll all 'pending' rows and would
            # send an assignment ACK instead of the Inbox discussion prompt.
            state = "inbox_pending" if kind in ("decision_ask", "decision_confirm") else "pending"
            self.sql(
                "INSERT INTO deliveries(target,event_id,state) VALUES(?,?,?)", (target, eid, state)
            )
        return eid

    def task(self, tid):
        return self.one("SELECT * FROM tasks WHERE id=?", tid)

    def lead(self):
        return self.one("SELECT * FROM sessions WHERE active AND task_id IS NULL", optional=True)

    def binding(self, sid):
        return self.one("SELECT * FROM sessions WHERE active AND id=?", sid)

    def projects(self):
        return self.rows(_ACTIVE_PROJECTS + " ORDER BY alias", _REMOVED_PROJECT)

    def project(self, alias):
        row = self.one(
            _ACTIVE_PROJECTS + " AND alias=?", _REMOVED_PROJECT, slug(alias), optional=True
        )
        need(row, "Alias proyek tidak terdaftar")
        return row

    def remove_project(self, alias):
        slug(alias)
        with self.tx():
            row = self.one(
                "SELECT alias,root,kind FROM projects WHERE alias=?", alias, optional=True
            )
            need(row, "Alias proyek tidak terdaftar")
            need(
                not self.sql(
                    """SELECT 1 FROM tasks WHERE project=?
                       AND state NOT IN ('done', 'failed', 'cancelled')""",
                    (alias,),
                ).fetchone(),
                "Masih ada tugas proyek yang belum selesai",
            )
            need(
                not self.sql(
                    """SELECT 1 FROM sessions s LEFT JOIN tasks t ON t.id=s.task_id
                       WHERE s.active AND (t.project=? OR s.root=?)""",
                    (alias, row["root"]),
                ).fetchone(),
                "Masih ada sesi proyek yang aktif",
            )
            removed = self.sql(
                "INSERT OR IGNORE INTO metadata(key,value) VALUES(?,?)",
                (_REMOVED_PROJECT + alias, now()),
            )
            if removed.rowcount:
                self.event(None, "project_removed", alias)
            return row

    def register(self, alias, root, *, no_git=False):
        slug(alias)
        root = Path(os.path.abspath(Path(root).expanduser()))
        need(root == root.resolve(strict=True), "Symlink tidak valid")
        need(root.is_dir(), f"{root} harus berupa direktori.")
        kind = "folder" if no_git else "git"
        if no_git:
            need(
                root != Path.home()
                and not self.home.is_relative_to(root)
                and not root.is_relative_to(self.home),
                "Pilih folder proyek khusus di luar direktori data Ork.",
            )
            _plain_root(root)
        else:
            try:
                top = Path(git(root, "rev-parse", "--show-toplevel")).resolve()
            except subprocess.CalledProcessError:
                if not (root / ".git").exists():
                    raise ValueError(
                        f"{root} bukan folder utama repo Git. Pilih folder proyek yang berisi .git atau gunakan --no-git untuk folder biasa."
                    ) from None
                raise ValueError(
                    f"Git gagal memeriksa {root}. Jalankan git rev-parse --show-toplevel "
                    "di folder tersebut untuk melihat penyebabnya."
                ) from None
            need(top == root, f"{root} adalah subfolder. Gunakan folder utama repo Git {top}.")
        with self.tx():
            old = self.one(
                "SELECT alias,root,kind FROM projects WHERE alias=?", alias, optional=True
            )
            if old:
                need(
                    old["root"] == str(root) and old["kind"] == kind,
                    "Alias sudah terdaftar dengan konfigurasi lain",
                )
                restored = self.sql("DELETE FROM metadata WHERE key=?", (_REMOVED_PROJECT + alias,))
                if not restored.rowcount:
                    return old
            else:
                need(
                    not self.sql("SELECT 1 FROM projects WHERE root=?", (str(root),)).fetchone(),
                    "Folder proyek sudah terikat ke alias lain",
                )
                self.sql(
                    "INSERT INTO projects(alias,root,mode,kind) VALUES(?,?,?,?)",
                    (alias, str(root), "write", kind),
                )
            self.event(None, "project", alias)
            return self.project(alias)

    def project_base(self, alias):
        project = self.project(alias)
        root = Path(project["root"])
        if project["kind"] == "folder":
            from .folders import snapshot

            _plain_root(root)
            return snapshot(root)
        need(
            root.resolve() == root
            and Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root,
            "Root proyek berubah",
        )
        return git(root, "rev-parse", "HEAD")

    def create(
        self,
        request_id,
        project,
        slice_id,
        brief,
        mode="read",
        depends_on=None,
        job=None,
        paths=None,
        profile=None,
        *,
        scenarios=None,
        plan_hash=None,
        qa_for=None,
        previous_task=None,
        planner_id=None,
        _batch=None,
    ):
        from . import checkouts, profiles, testplan

        key = (slug(request_id), slug(project), slug(slice_id))
        details = (clean(brief), mode, encode(depends_on or []), job_for(job, slice_id))
        need(mode in ("read", "write"), "Jenis tugas tidak valid")
        if paths is not None:
            need(mode == "write", "Tugas baca tidak menerima paths")
            paths = scoped_paths(paths)

        def record(batch):
            self.project(project)
            existing = self.one(
                "SELECT * FROM tasks WHERE request_id=? AND project=? AND slice_id=?",
                *key,
                optional=True,
            )
            if existing:
                pinned = testplan.plan(self, existing["id"])
                link = testplan.qa_owner(self, existing["id"])
                need((link and link["owner"]) == qa_for, "Penulis QA berubah.")
                if scenarios is not None or plan_hash is not None:
                    need(
                        pinned
                        and pinned
                        == testplan.preview(self, project, details[3], paths, scenarios, plan_hash),
                        "Rencana tugas berbeda. Gunakan ID baru.",
                    )
                need(
                    (profiles.assigned(self, existing["id"]) or {}).get("ref") == profile,
                    "Profil tugas berbeda. Gunakan ID bagian baru.",
                )
                need(
                    (existing["title"], existing["mode"], existing["depends"], existing["job"])
                    == details,
                    "Kunci permintaan bentrok",
                )
                grant = self.one(
                    "SELECT * FROM grants WHERE task_id=?", existing["id"], optional=True
                )
                if paths is not None and not grant and existing["state"] == "queued":
                    raise ValueError(
                        f"Tugas {existing['id']} sudah ada. Panggil dispatch dengan "
                        f"revision {existing['revision']} dan paths. Jangan buat ulang tugas."
                    )
                automatic = grant and grant["approval"] == "automatic"
                if paths is not None or automatic:
                    need(
                        automatic and grant["paths"] == encode(paths),
                        "Cakupan tugas berbeda. Gunakan ID bagian baru untuk perubahan cakupan.",
                    )
                    return {**existing, **grant, "paths": paths}
                return existing
            need(isinstance(depends_on or [], list), "Dependensi harus daftar ID")
            for dep in depends_on or []:
                self.task(dep)
            identity = ("revision", previous_task) if previous_task else ("slice", slice_id)
            name = checkouts.key(request_id, project, identity)
            tid = checkouts.task_id(self, name) if paths else uid("t")
            self.sql(
                "INSERT INTO tasks(id,request_id,project,slice_id,title,mode,depends,job,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (tid, *key, *details, now()),
            )
            if profile is not None:
                if previous_task is None:
                    profiles.selected(self, profile, project)
                else:
                    need(
                        (profiles.assigned(self, previous_task) or {}).get("ref") == profile,
                        "Profil tugas revisi berubah.",
                    )
                self.sql("INSERT INTO task_profiles VALUES(?,?)", (tid, profile))
            if planner_id:
                from . import models

                models.planned(self, tid, planner_id)
            self.event(tid, "queued", brief)
            task = self.task(tid)
            if paths or mode == "read":
                testplan.pin(self, task, paths, scenarios, plan_hash, previous_task)
            else:
                need(
                    scenarios is None and plan_hash is None, "Lengkapi cakupan sebelum memilih tes."
                )
            if qa_for is not None:
                testplan.bind(self, task, qa_for)
            if paths is not None:
                from .operations import prepare_grant

                grant = prepare_grant(
                    self, task, self.project_base(project), paths, batch, automatic=True, name=name
                )
                return {**task, **grant, "paths": paths}
            return task

        return checkouts.publish(self, request_id if paths else None, record, _batch)

    def change(self, tid, state, summary, target=None, *, event_kind=None, detail=None):
        if state in ("starting", "cancelled"):
            self.sql("DELETE FROM schedules WHERE task_id=?", (tid,))
        self.sql(
            "UPDATE tasks SET state=?,summary=?,updated_at=?,revision=revision+1 WHERE id=?",
            (state, summary, now(), tid),
        )
        return self.event(tid, event_kind or state, summary, target, detail=detail)

    def _check_ready(self, task, revision):
        from .jobs import dependency_results

        need(
            task["revision"] == revision and task["state"] == "queued",
            "Tugas sudah diambil atau revisi usang",
        )
        dependency_results(self, task)
        capacity = limits.current(self)
        if not capacity["available_workers"]:
            raise CapacityFull(
                f"Slot worker penuh ({capacity['active_workers']}/{capacity['max_workers']}). "
                "Periksa ork limits. Tugas tetap di antrean."
            )

        from . import scheduler

        scheduler.check_slot(self, task, capacity)

    def _scope_queued(self, tid, revision, paths):
        """Pin a previously unscoped write. Never replace a grant or an attempt."""
        from . import checkouts
        from .operations import prepare_grant

        paths = scoped_paths(paths)

        def record(batch):
            task = self.task(tid)
            self._check_ready(task, revision)
            need(task["mode"] == "write" and not task["attempt_id"], "Bukan tugas tulis baru")
            old = self.one("SELECT * FROM grants WHERE task_id=?", tid, optional=True)
            if old:
                need(
                    old["approval"] == "automatic" and old["paths"] == encode(paths),
                    "Cakupan sudah ditetapkan dan tidak boleh diganti",
                )
                return
            base = self.project_base(task["project"])
            prepare_grant(self, task, base, paths, batch, automatic=True)

        checkouts.publish(self, tid, record)

    def reserve(self, tid, revision, *, paths=None):
        if paths is not None:
            self._scope_queued(tid, revision, paths)
        task = self.task(tid)
        project = self.project(task["project"])
        plain = project["kind"] == "folder"
        folder = Path(project["root"])
        from . import recurring

        recurring.verify_project(self, tid)
        sha = self.project_base(task["project"])
        baseline = None
        if task["mode"] == "read":
            baseline = sha if plain else read_snapshot(folder)
        else:
            grant = self.one("SELECT * FROM grants WHERE task_id=?", tid, optional=True)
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
            from .jobs import checkout_changes

            diff = checkout_changes(self, task, folder, sha, json.loads(grant["paths"]))
            need(
                diff["ok"] and not diff["changed_files"],
                "Salinan atau worktree berubah sebelum penugasan",
            )
        with self.tx():
            task = self.task(tid)
            self.project(task["project"])
            return self._reserve_worker(task, revision, folder, sha, baseline, task["title"])

    def _reserve_worker(self, task, revision, folder, sha, baseline, brief):
        """Shared capacity, dependency and write guards for fresh and resumed work."""
        need(self.db.in_transaction, "Reservasi memerlukan transaksi")
        from . import models, recurring

        tid = task["id"]
        recurring.verify_project(self, tid)
        self._check_ready(task, revision)
        model = models.selection(self, tid)
        if task["mode"] == "write":
            from . import conflicts

            project = self.project(task["project"])
            grant = self.one("SELECT paths FROM grants WHERE task_id=?", tid)
            problems = conflicts.check(
                self, [(tid, project["root"], json.loads(grant["paths"]))], task["request_id"]
            )
            need(not problems, " ".join(problems))
            need(
                not self.one(
                    "SELECT id FROM sessions WHERE active AND root=?",
                    str(folder),
                    optional=True,
                ),
                "Worktree terpakai",
            )
        aid = uid("a")
        display = self._next_worker_name(task["job"])
        self.sql(
            "INSERT INTO sessions(id,task_id,root,base_sha,brief,display_name) VALUES(?,?,?,?,?,?)",
            (aid, tid, str(folder), sha, brief, display),
        )
        models.pin(self, aid, model)
        if baseline:
            self.sql("INSERT INTO snapshots VALUES(?,?)", (aid, baseline))
        self.sql("UPDATE tasks SET attempt_id=? WHERE id=?", (aid, tid))
        self.change(tid, "starting", "Menunggu konfirmasi worker")
        return self.binding(aid)
