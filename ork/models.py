"""Pilihan model lokal dan bukti pemakaian per sesi Codex."""

import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path

from .store import clean, encode, need, slug

ROLES = ("planner", "worker", "reviewer", "qa")
_MAX_CACHE = 8 * 1024 * 1024


def install(s):
    s.sql("""CREATE TABLE IF NOT EXISTS model_launches(
        session_id TEXT PRIMARY KEY REFERENCES sessions, requested TEXT)""")
    s.sql("""CREATE TABLE IF NOT EXISTS model_samples(
        session_id TEXT NOT NULL REFERENCES sessions, observed_at TEXT NOT NULL, actual TEXT,
        PRIMARY KEY(session_id,observed_at))""")
    s.sql("""CREATE TABLE IF NOT EXISTS model_drafts(
        request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions, at TEXT NOT NULL)""")
    s.sql("""CREATE TABLE IF NOT EXISTS model_planners(
        task_id TEXT PRIMARY KEY REFERENCES tasks, session_id TEXT NOT NULL REFERENCES sessions,
        at TEXT NOT NULL)""")
    s.sql("CREATE INDEX IF NOT EXISTS sessions_by_task ON sessions(task_id)")


def _valid(name):
    try:
        return slug(name) == clean(name)
    except ValueError:
        return False


def available():
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    try:
        fd = os.open(home / "models_cache.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_CACHE:
                return []
            data = json.loads(stream.read(_MAX_CACHE + 1))
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            return []
        return sorted(
            {
                m["slug"]
                for m in data["models"]
                if isinstance(m, dict) and m.get("visibility") == "list" and _valid(m.get("slug"))
            }
        )
    except (ValueError, OSError, RecursionError):
        return []


def status(s):
    settings = dict(s.sql("SELECT key,value FROM metadata WHERE key LIKE 'model:%'"))
    return {"available": available(), "roles": {r: settings.get("model:" + r) for r in ROLES}}


class Unavailable(ValueError):
    pass


def _check(model):
    if model not in available():
        raise Unavailable(
            "Model tidak tersedia. Periksa katalog lewat ork models atau reset peran."
        )


def configure(s, role, model, *, expected=None):
    need(role in ROLES, "Pilih planner, worker, reviewer atau qa.")
    if model is not None:
        _check(model)
    with s.tx():
        key = "model:" + role
        if expected is not None:
            current = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
            need(
                (current["value"] if current else "default") == expected,
                "Pilihan model berubah. Segarkan daftar model.",
            )
        if model is None:
            s.sql("DELETE FROM metadata WHERE key=?", (key,))
        else:
            s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (key, model))
        s.event(None, "model", f"Model {role} · {model or 'bawaan Codex'}")
    return status(s)


def validate(s, role):
    row = s.one("SELECT value FROM metadata WHERE key=?", "model:" + role, optional=True)
    if row:
        _check(row["value"])
        return row["value"]
    return None


def _role(job):
    return {None: "planner", "QA": "qa", "REVIEW": "reviewer"}.get(job, "worker")


def validate_job(s, job):
    return validate(s, _role(job))


def launch_options(s, session):
    task_id = session["task_id"]
    requested = validate_job(s, s.task(task_id)["job"] if task_id else None)
    s.sql("INSERT INTO model_launches VALUES(?,?)", (session["id"], requested))
    return ["--model", requested] if requested else []


def drafted(s, request_id, sid):
    if sid:
        s.sql(
            "INSERT OR REPLACE INTO model_drafts VALUES(?,?,?)",
            (request_id, sid, datetime.now(UTC).isoformat(timespec="microseconds")),
        )


def draft_owner(s, request_id):
    row = s.one("SELECT session_id FROM model_drafts WHERE request_id=?", request_id, optional=True)
    return row and row["session_id"]


def planned(s, task_id, sid):
    # A saved plan can be materialized long after Claudia resumed or changed models.
    s.sql(
        """INSERT INTO model_planners
        SELECT t.id,a.id,coalesce(d.at,?) FROM tasks t
        JOIN sessions a ON a.id=? AND a.task_id IS NULL
        LEFT JOIN model_drafts d ON d.request_id=t.request_id AND d.session_id=a.id
        WHERE t.id=?""",
        (datetime.now(UTC).isoformat(timespec="microseconds"), sid, task_id),
    )


def observe(s, session, thread, lines):
    """Save only model IDs and UTC timestamps from verified token usage records."""
    samples = {}
    now = datetime.now(UTC)
    for line in lines:
        if len(line) > 65536:
            continue
        try:
            record = json.loads(line)
            if not isinstance(record, dict):
                continue
            stamp = datetime.fromisoformat(record["timestamp"])
            if not stamp.tzinfo or stamp > now or stamp.timestamp() * 1000 < session["created_ms"]:
                continue
            at = stamp.astimezone(UTC).isoformat(timespec="microseconds")
            payload = record.get("payload")
            if not isinstance(payload, dict):
                continue
            # A new turn invalidates any earlier planner evidence until a model
            # produces usage. Never treat the configured turn model as actual.
            if record.get("type") == "turn_context":
                if not session["task_id"]:
                    samples.setdefault(at, None)
                continue
            if record.get("type") != "token_usage_record" or payload.get("thread_id") != thread:
                continue
            model = payload.get("model")
            usage = payload.get("usage")
            if not _valid(model) or not isinstance(usage, dict):
                continue
            tokens = usage.get("total_tokens")
            if type(tokens) is int and tokens > 0:
                samples[at] = model
        except (KeyError, ValueError, TypeError, OverflowError, RecursionError):
            continue
    if samples:
        s.sql(
            """INSERT OR IGNORE INTO model_samples
              SELECT ?,key,value FROM json_each(?)""",
            (session["id"], encode(samples)),
        )


def enrich(s, tasks):
    """Batch history, including independent reviewer rounds and the original planner."""
    by_id = {task["id"]: task for task in tasks}
    for task in tasks:
        task["models"] = []
    if not tasks:
        return
    rows = s.rows(
        """WITH selected AS (SELECT value id FROM json_each(?)),
        related AS (
            SELECT id owner,id task_id FROM selected
            UNION ALL
            SELECT r.task_id,r.review_task_id FROM selected t
                JOIN code_review_rounds r ON r.task_id=t.id
        ), participants AS (
            SELECT r.owner,a.id session_id,a.task_id,t.job,m.actual,max(m.observed_at) observed_at
            FROM related r JOIN sessions a ON a.task_id=r.task_id JOIN tasks t ON t.id=a.task_id
            LEFT JOIN model_samples m ON m.session_id=a.id
            GROUP BY r.owner,a.id,m.actual
            UNION ALL
            SELECT p.task_id,p.session_id,NULL,NULL,m.actual,
                    CASE WHEN m.actual IS NOT NULL THEN m.observed_at END FROM selected t
                JOIN model_planners p ON p.task_id=t.id
                LEFT JOIN model_samples m ON m.session_id=p.session_id AND m.observed_at=(
                    SELECT max(observed_at) FROM model_samples
                    WHERE session_id=p.session_id AND observed_at<=p.at)
        )
        SELECT p.*,l.requested FROM participants p
        LEFT JOIN model_launches l ON l.session_id=p.session_id
        ORDER BY p.job IS NOT NULL,p.observed_at,p.session_id""",
        encode(list(by_id)),
    )
    for row in rows:
        row["role"] = _role(row.pop("job"))
        by_id[row.pop("owner")]["models"].append(row)


def history(s, task_id):
    task = s.task(task_id)
    enrich(s, [task])
    return task["models"]


def add_commands(commands):
    actions = commands.add_parser("models").add_subparsers(dest="action")
    actions.add_parser("list")
    for action in ("set", "reset"):
        command = actions.add_parser(action)
        command.add_argument("role", choices=ROLES)
        command.add_argument("--expected", help="Model sebelum perubahan, atau default")
        if action == "set":
            command.add_argument("model")
    actions.add_parser("history").add_argument("task_id")


def handle(s, a):
    if a.action == "history":
        return history(s, a.task_id)
    if a.action in ("set", "reset"):
        return configure(s, a.role, getattr(a, "model", None), expected=a.expected)
    return status(s)
