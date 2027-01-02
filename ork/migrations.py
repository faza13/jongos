"""Open older databases in place without invalidating live version 4 clients."""

from pathlib import Path

from .common import need, uid
from .identity import COORDINATOR, job_for


def install(s):
    _upgrade(s)
    _extensions(s)
    if not s.sql("SELECT 1 FROM metadata WHERE key='instance'").fetchone():
        s.sql("INSERT OR IGNORE INTO metadata VALUES('instance',?)", (uid("o"),))
    _backfill_names(s)
    return s.one("SELECT value FROM metadata WHERE key='instance'")["value"]


def _upgrade(s):
    version = s.sql("PRAGMA user_version").fetchone()[0]
    need(version in (0, 1, 2, 3, 4), "Skema lebih baru. Gunakan versi ork yang cocok.")
    if version < 2:
        s.sql("PRAGMA journal_mode=WAL")
        s.db.executescript(Path(__file__).with_name("schema.sql").read_text())
    if version < 3:
        with s.tx():
            # A concurrent CLI launch may already have applied this migration.
            if s.sql("PRAGMA user_version").fetchone()[0] < 3:
                s.sql("ALTER TABLE projects ADD COLUMN kind TEXT NOT NULL DEFAULT 'git'")
                s.sql("ALTER TABLE tasks ADD COLUMN job TEXT NOT NULL DEFAULT 'DEV'")
                s.sql("ALTER TABLE sessions ADD COLUMN display_name TEXT")
                s.sql("UPDATE sessions SET display_name=? WHERE task_id IS NULL", (COORDINATOR,))
                s.sql("PRAGMA user_version=3")
    if version < 4:
        with s.tx():
            if s.sql("PRAGMA user_version").fetchone()[0] < 4:
                # Older, running clients still select projects.mode. Keep that
                # column compatible for older active clients.
                s.sql("UPDATE projects SET mode='write' WHERE mode='read'")
                s.sql("ALTER TABLE grants ADD COLUMN approval TEXT NOT NULL DEFAULT 'manual'")
                s.sql("PRAGMA user_version=4")
                s.event(None, "registry", "Persetujuan otomatis berdasarkan file tugas")


def _extensions(s):
    # Additive so registered workers from v4 can acknowledge a revised brief in place.
    s.sql("""CREATE TABLE IF NOT EXISTS decision_details(
        decision_id TEXT PRIMARY KEY REFERENCES decisions, context TEXT NOT NULL,
        recommendation_reason TEXT NOT NULL, impact TEXT NOT NULL)""")
    s.sql("""CREATE TABLE IF NOT EXISTS decision_tracking(
        decision_id TEXT PRIMARY KEY REFERENCES decisions, request_id TEXT,
        category TEXT NOT NULL, event_id INTEGER UNIQUE NOT NULL REFERENCES events)""")
    s.sql("""CREATE TABLE IF NOT EXISTS decision_bindings(
        decision_id TEXT PRIMARY KEY REFERENCES decisions,
        decision_key TEXT, subject_id TEXT REFERENCES tasks)""")
    s.sql("CREATE INDEX IF NOT EXISTS decision_request ON decision_tracking(request_id)")
    s.sql("""CREATE TABLE IF NOT EXISTS decision_messages(
        id INTEGER PRIMARY KEY, decision_id TEXT NOT NULL REFERENCES decisions,
        role TEXT NOT NULL CHECK(role IN ('user','agent')), body TEXT NOT NULL, at TEXT NOT NULL,
        event_id INTEGER UNIQUE NOT NULL REFERENCES events)""")
    s.sql("CREATE INDEX IF NOT EXISTS decision_thread ON decision_messages(decision_id,id)")
    s.sql("""CREATE TABLE IF NOT EXISTS decision_outcomes(
        decision_id TEXT PRIMARY KEY REFERENCES decisions, custom_answer TEXT,
        event_id INTEGER UNIQUE NOT NULL REFERENCES events, brief_rev INTEGER)""")
    s.sql("CREATE INDEX IF NOT EXISTS decision_owner ON decisions(attempt_id,status)")
    s.sql("""CREATE TABLE IF NOT EXISTS blocked_decisions(
        decision_id TEXT PRIMARY KEY REFERENCES decisions,
        report_id TEXT NOT NULL REFERENCES reports, attempt_id TEXT NOT NULL REFERENCES sessions,
        resume_options TEXT NOT NULL)""")
    s.sql("CREATE INDEX IF NOT EXISTS blocked_report ON blocked_decisions(report_id)")
    s.sql("""CREATE TABLE IF NOT EXISTS project_notes(
        id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects,
        kind TEXT NOT NULL, text TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
        approved INTEGER NOT NULL DEFAULT 0)""")
    s.sql("CREATE INDEX IF NOT EXISTS project_notes_by_alias ON project_notes(project,approved)")
    s.sql("""CREATE TABLE IF NOT EXISTS event_context(
        event_id INTEGER PRIMARY KEY REFERENCES events, request_id TEXT NOT NULL,
        attempt_id TEXT REFERENCES sessions, detail TEXT)""")
    s.sql("CREATE INDEX IF NOT EXISTS events_by_request ON event_context(request_id,event_id)")
    s.sql("""CREATE TABLE IF NOT EXISTS worker_profiles(
        ref TEXT PRIMARY KEY,name TEXT NOT NULL,body TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1)""")
    s.sql("CREATE UNIQUE INDEX IF NOT EXISTS active_profile ON worker_profiles(name) WHERE active")
    s.sql("""CREATE TABLE IF NOT EXISTS task_profiles(
        task_id TEXT PRIMARY KEY REFERENCES tasks, ref TEXT NOT NULL REFERENCES worker_profiles)""")
    s.sql("""CREATE TABLE IF NOT EXISTS messages(
        event_id INTEGER PRIMARY KEY REFERENCES events, request_id TEXT NOT NULL,
        sender TEXT NOT NULL REFERENCES sessions, message_id TEXT NOT NULL,
        target_task TEXT NOT NULL REFERENCES tasks, reply_to INTEGER REFERENCES messages,
        message TEXT NOT NULL, UNIQUE(sender,message_id))""")
    s.sql("CREATE INDEX IF NOT EXISTS request_messages ON messages(request_id,event_id)")
    s.sql("""CREATE TABLE IF NOT EXISTS steering(
        attempt_id TEXT NOT NULL REFERENCES sessions, message_id TEXT NOT NULL,
        message TEXT NOT NULL, revision INTEGER NOT NULL, event_id INTEGER NOT NULL UNIQUE REFERENCES events,
        PRIMARY KEY(attempt_id,message_id), UNIQUE(attempt_id,revision))""")
    s.sql("""CREATE TABLE IF NOT EXISTS steering_receipts(
        steer_event INTEGER PRIMARY KEY REFERENCES steering(event_id),
        ack_event INTEGER NOT NULL UNIQUE REFERENCES events)""")
    s.sql("""CREATE TABLE IF NOT EXISTS usage_totals(
        thread TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions,
        tokens INTEGER NOT NULL, counts TEXT NOT NULL, sampled_at TEXT NOT NULL)""")
    s.sql("""CREATE TABLE IF NOT EXISTS usage_gaps(
        session_id TEXT PRIMARY KEY REFERENCES sessions)""")
    s.sql("""CREATE TABLE IF NOT EXISTS token_budgets(
        scope TEXT NOT NULL,key TEXT NOT NULL,tokens INTEGER NOT NULL CHECK(tokens>0),
        PRIMARY KEY(scope,key))""")
    s.sql("""CREATE TABLE IF NOT EXISTS dependency_reviews(
        task_id TEXT PRIMARY KEY REFERENCES tasks, report_id TEXT NOT NULL REFERENCES reports,
        digest TEXT NOT NULL, verdict TEXT NOT NULL)""")
    # Opt-in per revision. Opening an existing database never schedules old tasks.
    s.sql("""CREATE TABLE IF NOT EXISTS schedules(
        task_id TEXT PRIMARY KEY REFERENCES tasks, revision INTEGER NOT NULL,
        priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 100), error TEXT)""")
    s.sql("""CREATE TABLE IF NOT EXISTS integration_runs(
        id TEXT PRIMARY KEY,request_id TEXT NOT NULL,body TEXT NOT NULL)""")
    s.sql("CREATE INDEX IF NOT EXISTS runs_by_request ON integration_runs(request_id)")
    s.sql("""CREATE TABLE IF NOT EXISTS checkpoints(
        token TEXT NOT NULL, path TEXT NOT NULL, content BLOB, mode INTEGER,
        after_hash TEXT, after_mode INTEGER, PRIMARY KEY(token,path))""")
    from . import catalog, models, recurring, reviews, semantics, testplan

    catalog.install(s)
    testplan.install(s)

    semantics.install(s)
    reviews.setup(s)
    recurring.install(s)
    models.install(s)
    s.sql("""CREATE TABLE IF NOT EXISTS handoffs(
        session_id TEXT PRIMARY KEY REFERENCES sessions,
        previous_id TEXT NOT NULL UNIQUE REFERENCES sessions, body TEXT NOT NULL)""")
    # Existing coordinators may still run the four-slot code in memory.
    # Enforce a lowered limit even before they are refreshed.
    s.sql("""CREATE TRIGGER IF NOT EXISTS enforce_worker_limit
        BEFORE INSERT ON sessions WHEN NEW.active AND NEW.task_id IS NOT NULL
        AND (SELECT count(*) FROM sessions WHERE active AND task_id IS NOT NULL)
            >= (SELECT CAST(value AS INTEGER) FROM metadata WHERE key='limits:max_workers')
        BEGIN SELECT RAISE(ABORT, 'Slot worker penuh. Periksa ork limits.'); END""")


def _backfill_names(s):
    # A still-running previous coordinator can reserve a session without a name.
    if s.sql("SELECT 1 FROM sessions WHERE active AND display_name IS NULL").fetchone():
        with s.tx():
            for row in s.rows(
                "SELECT id,task_id FROM sessions WHERE active AND display_name IS NULL ORDER BY rowid"
            ):
                name = COORDINATOR
                if row["task_id"]:
                    task = s.task(row["task_id"])
                    job = task["job"]
                    if job == "DEV":
                        job = job_for(None, task["slice_id"])
                        s.sql("UPDATE tasks SET job=? WHERE id=?", (job, task["id"]))
                    name = s._next_worker_name(job)
                s.sql("UPDATE sessions SET display_name=? WHERE id=?", (name, row["id"]))
