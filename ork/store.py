import json
import os
import re
import secrets
import sqlite3
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from . import limits
from .identity import COORDINATOR, job_for, worker_name


class CapacityFull(ValueError):
    """Transient reservation failure. Leave the scheduled task eligible."""


def uid(prefix):
    return prefix + secrets.token_hex(8)


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def clean(text, length=8000):
    need(
        isinstance(text, str) and text.strip() and len(text) <= length and "\0" not in text,
        "Teks kosong atau terlalu panjang",
    )
    need(
        not re.search(
            r"(?i)bearer\s+\S{8,}|(?:gh[pousr]_|glpat-|sk-proj-|github_pat_|-----BEGIN .*PRIVATE KEY)[\w-]*|(?:password|api[_-]?key|token|secret)\s*[:=]\s*\S{5,}",
            text,
        ),
        "Jangan masukkan kredensial",
    )
    return text.strip()


def slug(value):
    need(
        isinstance(value, str) and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", value),
        "ID tidak valid",
    )
    return value


def scoped_paths(paths):
    need(
        isinstance(paths, list) and paths and all(isinstance(p, str) for p in paths),
        "Isi paths dengan daftar file relatif yang akan diubah",
    )
    return sorted(set(paths))


def git_environment():
    return {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "GIT_NO_LAZY_FETCH": "1",
    }


def read_snapshot(folder):
    """Fingerprint tracked edits and visible untracked metadata without storing file contents."""
    import hashlib

    raw = subprocess.check_output(
        [
            "git",
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=false",
            "-C",
            str(folder),
            "status",
            "--porcelain=v1",
            "--no-renames",
            "--untracked-files=all",
            "-z",
        ],
        env=git_environment(),
        stderr=subprocess.PIPE,
        timeout=30,
    )
    digest = hashlib.sha256(raw)
    for row in raw.split(b"\0"):
        if row:
            path = Path(folder) / os.fsdecode(row[3:])
            try:
                st = path.lstat()
            except FileNotFoundError:
                continue
            digest.update(str((st.st_ino, st.st_size, st.st_mode, st.st_mtime_ns)).encode())
    return digest.hexdigest()


def git(folder, *args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(folder), *args],
        env=git_environment(),
        text=True,
        stderr=subprocess.PIPE,
        timeout=12,
    ).strip()


def _plain_root(root):
    need(root.is_dir() and root.resolve() == root, "Folder proyek berubah.")
    need(
        not any(os.path.lexists(parent / ".git") for parent in (root, *root.parents)),
        "Folder berada di dalam repo Git. Gunakan root Git tanpa --no-git.",
    )


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


# Keep the original project row for task history and the unique root binding in v2.
_REMOVED_PROJECT = "project_removed:"
_ACTIVE_PROJECTS = """
    SELECT alias, root, kind FROM projects
    WHERE NOT EXISTS (SELECT 1 FROM metadata WHERE key = ? || projects.alias)
"""


class Store:
    def __init__(self, home=None):
        self.home = (
            Path(home or os.environ.get("ORK_HOME") or Path.home() / ".local/share/ork")
            .expanduser()
            .resolve()
        )
        need(self.home != Path.home() and self.home != Path("/"), "Gunakan folder data khusus")
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        need(not (self.home.stat().st_mode & 0o077), "Folder data harus privat (0700)")
        self.notify = self.home / "notify"
        self.notify.mkdir(mode=0o700, exist_ok=True)
        path = self.home / "state.sqlite3"
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        path.chmod(0o600)
        self.db.row_factory = sqlite3.Row
        self.sql = self.db.execute
        self.sql("PRAGMA foreign_keys=ON")
        version = self.sql("PRAGMA user_version").fetchone()[0]
        need(version in (0, 1, 2, 3, 4), "Skema lebih baru. Gunakan versi ork yang cocok.")
        if version < 2:
            self.sql("PRAGMA journal_mode=WAL")
            self.db.executescript(Path(__file__).with_name("schema.sql").read_text())
        if version < 3:
            with self.tx():
                # A concurrent CLI launch may already have applied this migration.
                if self.sql("PRAGMA user_version").fetchone()[0] < 3:
                    self.sql("ALTER TABLE projects ADD COLUMN kind TEXT NOT NULL DEFAULT 'git'")
                    self.sql("ALTER TABLE tasks ADD COLUMN job TEXT NOT NULL DEFAULT 'DEV'")
                    self.sql("ALTER TABLE sessions ADD COLUMN display_name TEXT")
                    self.sql(
                        "UPDATE sessions SET display_name=? WHERE task_id IS NULL", (COORDINATOR,)
                    )
                    self.sql("PRAGMA user_version=3")
        if version < 4:
            with self.tx():
                if self.sql("PRAGMA user_version").fetchone()[0] < 4:
                    # Older, running clients still select projects.mode. Keep that
                    # column compatible for older active clients.
                    self.sql("UPDATE projects SET mode='write' WHERE mode='read'")
                    self.sql(
                        "ALTER TABLE grants ADD COLUMN approval TEXT NOT NULL DEFAULT 'manual'"
                    )
                    self.sql("PRAGMA user_version=4")
                    self.event(None, "registry", "Persetujuan otomatis berdasarkan file tugas")
        # Additive so registered workers from v4 can acknowledge a revised brief in place.
        self.sql("""CREATE TABLE IF NOT EXISTS decision_details(
            decision_id TEXT PRIMARY KEY REFERENCES decisions, context TEXT NOT NULL,
            recommendation_reason TEXT NOT NULL, impact TEXT NOT NULL)""")
        self.sql("""CREATE TABLE IF NOT EXISTS decision_messages(
            id INTEGER PRIMARY KEY, decision_id TEXT NOT NULL REFERENCES decisions,
            role TEXT NOT NULL CHECK(role IN ('user','agent')), body TEXT NOT NULL, at TEXT NOT NULL,
            event_id INTEGER UNIQUE NOT NULL REFERENCES events)""")
        self.sql("CREATE INDEX IF NOT EXISTS decision_thread ON decision_messages(decision_id,id)")
        self.sql("""CREATE TABLE IF NOT EXISTS decision_outcomes(
            decision_id TEXT PRIMARY KEY REFERENCES decisions, custom_answer TEXT,
            event_id INTEGER UNIQUE NOT NULL REFERENCES events, brief_rev INTEGER)""")
        self.sql("CREATE INDEX IF NOT EXISTS decision_owner ON decisions(attempt_id,status)")
        self.sql("""CREATE TABLE IF NOT EXISTS project_notes(
            id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects,
            kind TEXT NOT NULL, text TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
            approved INTEGER NOT NULL DEFAULT 0)""")
        self.sql(
            "CREATE INDEX IF NOT EXISTS project_notes_by_alias ON project_notes(project,approved)"
        )
        self.sql("""CREATE TABLE IF NOT EXISTS event_context(
            event_id INTEGER PRIMARY KEY REFERENCES events, request_id TEXT NOT NULL,
            attempt_id TEXT REFERENCES sessions, detail TEXT)""")
        self.sql(
            "CREATE INDEX IF NOT EXISTS events_by_request ON event_context(request_id,event_id)"
        )
        self.sql("""CREATE TABLE IF NOT EXISTS worker_profiles(
            ref TEXT PRIMARY KEY,name TEXT NOT NULL,body TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1)""")
        self.sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS active_profile ON worker_profiles(name) WHERE active"
        )
        self.sql("""CREATE TABLE IF NOT EXISTS task_profiles(
            task_id TEXT PRIMARY KEY REFERENCES tasks, ref TEXT NOT NULL REFERENCES worker_profiles)""")
        self.sql("""CREATE TABLE IF NOT EXISTS messages(
            event_id INTEGER PRIMARY KEY REFERENCES events, request_id TEXT NOT NULL,
            sender TEXT NOT NULL REFERENCES sessions, message_id TEXT NOT NULL,
            target_task TEXT NOT NULL REFERENCES tasks, reply_to INTEGER REFERENCES messages,
            message TEXT NOT NULL, UNIQUE(sender,message_id))""")
        self.sql("CREATE INDEX IF NOT EXISTS request_messages ON messages(request_id,event_id)")
        self.sql("""CREATE TABLE IF NOT EXISTS steering(
            attempt_id TEXT NOT NULL REFERENCES sessions, message_id TEXT NOT NULL,
            message TEXT NOT NULL, revision INTEGER NOT NULL, event_id INTEGER NOT NULL UNIQUE REFERENCES events,
            PRIMARY KEY(attempt_id,message_id), UNIQUE(attempt_id,revision))""")
        self.sql("""CREATE TABLE IF NOT EXISTS steering_receipts(
            steer_event INTEGER PRIMARY KEY REFERENCES steering(event_id),
            ack_event INTEGER NOT NULL UNIQUE REFERENCES events)""")
        self.sql("""CREATE TABLE IF NOT EXISTS usage_totals(
            thread TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions,
            tokens INTEGER NOT NULL, counts TEXT NOT NULL, sampled_at TEXT NOT NULL)""")
        self.sql("""CREATE TABLE IF NOT EXISTS usage_gaps(
            session_id TEXT PRIMARY KEY REFERENCES sessions)""")
        self.sql("""CREATE TABLE IF NOT EXISTS token_budgets(
            scope TEXT NOT NULL,key TEXT NOT NULL,tokens INTEGER NOT NULL CHECK(tokens>0),
            PRIMARY KEY(scope,key))""")
        self.sql("""CREATE TABLE IF NOT EXISTS dependency_reviews(
            task_id TEXT PRIMARY KEY REFERENCES tasks, report_id TEXT NOT NULL REFERENCES reports,
            digest TEXT NOT NULL, verdict TEXT NOT NULL)""")
        # Opt-in per revision. Opening an existing database never schedules old tasks.
        self.sql("""CREATE TABLE IF NOT EXISTS schedules(
            task_id TEXT PRIMARY KEY REFERENCES tasks, revision INTEGER NOT NULL,
            priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 100), error TEXT)""")
        self.sql("""CREATE TABLE IF NOT EXISTS integration_runs(
            id TEXT PRIMARY KEY,request_id TEXT NOT NULL,body TEXT NOT NULL)""")
        self.sql("CREATE INDEX IF NOT EXISTS runs_by_request ON integration_runs(request_id)")
        self.sql("""CREATE TABLE IF NOT EXISTS checkpoints(
            token TEXT NOT NULL, path TEXT NOT NULL, content BLOB, mode INTEGER,
            after_hash TEXT, after_mode INTEGER, PRIMARY KEY(token,path))""")
        from . import catalog, models, recurring, reviews, testplan

        catalog.install(self)
        testplan.install(self)

        reviews.setup(self)
        recurring.install(self)
        models.install(self)
        self.sql("""CREATE TABLE IF NOT EXISTS handoffs(
            session_id TEXT PRIMARY KEY REFERENCES sessions,
            previous_id TEXT NOT NULL UNIQUE REFERENCES sessions, body TEXT NOT NULL)""")
        # Existing coordinators may still run the four-slot code in memory.
        # Enforce a lowered limit even before they are refreshed.
        self.sql("""CREATE TRIGGER IF NOT EXISTS enforce_worker_limit
            BEFORE INSERT ON sessions WHEN NEW.active AND NEW.task_id IS NOT NULL
            AND (SELECT count(*) FROM sessions WHERE active AND task_id IS NOT NULL)
                >= (SELECT CAST(value AS INTEGER) FROM metadata WHERE key='limits:max_workers')
            BEGIN SELECT RAISE(ABORT, 'Slot worker penuh. Periksa ork limits.'); END""")
        if not self.sql("SELECT 1 FROM metadata WHERE key='instance'").fetchone():
            self.sql("INSERT OR IGNORE INTO metadata VALUES('instance',?)", (uid("o"),))
        self.instance = self.one("SELECT value FROM metadata WHERE key='instance'")["value"]

        # A still-running previous coordinator can reserve a session without a name.
        if self.sql("SELECT 1 FROM sessions WHERE active AND display_name IS NULL").fetchone():
            with self.tx():
                for row in self.rows(
                    "SELECT id,task_id FROM sessions WHERE active AND display_name IS NULL ORDER BY rowid"
                ):
                    name = COORDINATOR
                    if row["task_id"]:
                        task = self.task(row["task_id"])
                        job = task["job"]
                        if job == "DEV":
                            job = job_for(None, task["slice_id"])
                            self.sql("UPDATE tasks SET job=? WHERE id=?", (job, task["id"]))
                        name = self._next_worker_name(job)
                    self.sql("UPDATE sessions SET display_name=? WHERE id=?", (name, row["id"]))

    def _next_worker_name(self, job):
        rows = self.rows("SELECT display_name FROM sessions WHERE active AND task_id IS NOT NULL")
        return worker_name(job, (row["display_name"] for row in rows))

    def close(self):
        self.db.close()

    def rows(self, query, *args):
        return [dict(row) for row in self.sql(query, args)]

    def one(self, query, *args, optional=False):
        row = self.sql(query, args).fetchone()
        need(row or optional, "Data tidak ditemukan")
        return dict(row) if row else None

    @contextmanager
    def tx(self):
        self.sql("BEGIN IMMEDIATE")
        try:
            yield
            self.sql("COMMIT")
        except BaseException:
            self.db.rollback()
            raise
        try:
            with tempfile.NamedTemporaryFile(dir=self.notify, delete=False) as f:
                f.write(str(self.revision()).encode())
            os.replace(f.name, self.notify / "revision")
        except OSError:
            pass

    def revision(self):
        return self.sql("SELECT coalesce(max(id),0) FROM events").fetchone()[0]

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
