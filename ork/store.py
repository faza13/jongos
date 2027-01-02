import os
import re
import subprocess
from pathlib import Path

from . import migrations, project_alias, reservations, tasks
from .common import CapacityFull, clean, encode, need, now, scoped_paths, slug, uid
from .database import Database
from .identity import worker_name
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

    def _require_idle_project(self, row, expected_root):
        alias = row["alias"]
        need(
            expected_root is None or row["root"] == expected_root,
            "Folder proyek berubah. Pilih kembali proyek.",
        )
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

    rename_project = project_alias.rename_project

    def remove_project(self, alias, *, expected_root=None):
        slug(alias)
        with self.tx():
            row = self.one(
                "SELECT alias,root,kind FROM projects WHERE alias=?", alias, optional=True
            )
            need(row, "Alias proyek tidak terdaftar")
            self._require_idle_project(row, expected_root)
            removed = self.sql(
                "INSERT OR IGNORE INTO metadata(key,value) VALUES(?,?)",
                (_REMOVED_PROJECT + alias, now()),
            )
            if removed.rowcount:
                self.event(None, "project_removed", alias)
            return row

    def _registration_root(self, root, *, expected=None):
        """Validate a registration or detect its kind for a read-only preview."""
        root = Path(os.path.abspath(Path(root).expanduser()))
        need(root == root.resolve(strict=True), "Symlink tidak valid")
        need(root.is_dir(), f"{root} harus berupa direktori.")
        if expected != "folder":
            try:
                top = Path(git(root, "rev-parse", "--show-toplevel")).resolve()
            except subprocess.CalledProcessError:
                if os.path.lexists(root / ".git"):
                    raise ValueError(
                        f"Git gagal memeriksa {root}. Jalankan git rev-parse --show-toplevel "
                        "di folder tersebut untuk melihat penyebabnya."
                    ) from None
                if expected == "git":
                    raise ValueError(
                        f"{root} bukan folder utama repo Git. Pilih folder proyek yang berisi "
                        ".git atau gunakan --no-git untuk folder biasa."
                    ) from None
                # A bare repository has a Git directory but no worktree to register.
                try:
                    git(root, "rev-parse", "--git-dir")
                except subprocess.CalledProcessError:
                    pass
                else:
                    raise ValueError("Pilih folder kerja repo Git.") from None
            else:
                if top != root:
                    need(root.is_relative_to(top), "Lokasi folder utama Git tidak sesuai.")
                    need(
                        expected is None,
                        f"{root} adalah subfolder. Gunakan folder utama repo Git {top}.",
                    )
                    return {"parent": str(top)}
                return {"root": str(root), "kind": "git"}
        need(
            root != Path.home()
            and not self.home.is_relative_to(root)
            and not root.is_relative_to(self.home),
            "Pilih folder proyek khusus di luar direktori data Ork.",
        )
        _plain_root(root)
        return {"root": str(root), "kind": "folder"}

    def inspect_project(self, path):
        result = self._registration_root(path)
        if "parent" in result:
            return result
        root = Path(result["root"])
        previous = self.one("SELECT alias FROM projects WHERE root=?", str(root), optional=True)
        alias = re.sub(r"[^a-zA-Z0-9_.-]+", "-", root.name).lstrip("._-")[:80]
        result["alias"] = previous["alias"] if previous else alias or "proyek"
        if result["kind"] == "git":
            try:
                result["branch"] = git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
            except subprocess.CalledProcessError:
                pass  # Detached HEAD.
        return result

    def register(self, alias, root, *, no_git=False):
        slug(alias)
        kind = "folder" if no_git else "git"
        root = self._registration_root(root, expected=kind)["root"]
        with self.tx():
            old = self.one(
                "SELECT alias,root,kind FROM projects WHERE alias=?", alias, optional=True
            )
            if old:
                need(
                    old["root"] == root and old["kind"] == kind,
                    "Alias sudah terdaftar dengan konfigurasi lain",
                )
                restored = self.sql("DELETE FROM metadata WHERE key=?", (_REMOVED_PROJECT + alias,))
                if not restored.rowcount:
                    return old
            else:
                need(
                    not self.sql("SELECT 1 FROM projects WHERE root=?", (root,)).fetchone(),
                    "Folder proyek sudah terikat ke alias lain",
                )
                self.sql(
                    "INSERT INTO projects(alias,root,mode,kind) VALUES(?,?,?,?)",
                    (alias, root, "write", kind),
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

    create = tasks.create
    reserve = reservations.reserve
    _scope_queued = reservations.scope_queued
    _reserve_worker = reservations.reserve_worker

    def change(self, tid, state, summary, target=None, *, event_kind=None, detail=None):
        if state in ("starting", "cancelled"):
            self.sql("DELETE FROM schedules WHERE task_id=?", (tid,))
        self.sql(
            "UPDATE tasks SET state=?,summary=?,updated_at=?,revision=revision+1 WHERE id=?",
            (state, summary, now(), tid),
        )
        return self.event(tid, event_kind or state, summary, target, detail=detail)
