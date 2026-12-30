"""Pilihan agen per peran dan tugas, serta bukti pemakaian per sesi."""

import argparse
import hashlib
import json
from datetime import UTC, datetime

from . import agy, providers
from .common import encode, need
from .providers import valid as _valid

ROLES = ("planner", "worker", "reviewer", "qa")


def install(s):
    # Keep the two-column legacy launch table readable by existing MCP processes.
    s.sql("""CREATE TABLE IF NOT EXISTS agent_launches(
        session_id TEXT PRIMARY KEY REFERENCES sessions, provider TEXT NOT NULL,
        model TEXT, effort TEXT, source TEXT NOT NULL)""")
    # Pre-upgrade MCP processes still copy Claudia's model for every unset role.
    # They can also drain the queue after a report. Reject that reservation unless
    # the user explicitly opted into following the whole launch profile.
    s.sql("""CREATE TRIGGER IF NOT EXISTS require_explicit_follow
        BEFORE INSERT ON agent_launches WHEN NEW.source='planner' AND EXISTS(
            SELECT 1 FROM sessions a JOIN tasks t ON t.id=a.task_id
            WHERE a.id=NEW.session_id AND NOT EXISTS(
                SELECT 1 FROM metadata WHERE key='follow_claudia:' ||
                    CASE t.job WHEN 'QA' THEN 'qa' WHEN 'REVIEW' THEN 'reviewer'
                    ELSE 'worker' END))
        BEGIN SELECT RAISE(ABORT,'Perbarui sesi Ork untuk memakai bawaan provider.'); END""")
    # An MCP server already running during an upgrade still dispatches Codex only.
    # Prevent it from reserving the wrong provider before it is refreshed.
    s.sql("""CREATE TRIGGER IF NOT EXISTS require_agent_selection
        BEFORE UPDATE OF attempt_id ON tasks
        WHEN NEW.attempt_id IS NOT NULL AND NEW.attempt_id IS NOT OLD.attempt_id
        AND NOT EXISTS(SELECT 1 FROM agent_launches WHERE session_id=NEW.attempt_id)
        AND (EXISTS(SELECT 1 FROM metadata WHERE key IN (
                'agent:'||NEW.id, 'agent:planner', 'model:planner',
                CASE NEW.job WHEN 'QA' THEN 'agent:qa' WHEN 'REVIEW' THEN 'agent:reviewer'
                ELSE 'agent:worker' END))
             OR EXISTS(SELECT 1 FROM sessions a LEFT JOIN agent_launches l ON l.session_id=a.id
                       LEFT JOIN model_launches ml ON ml.session_id=a.id
                       WHERE a.active AND a.task_id IS NULL AND (l.session_id IS NOT NULL OR ml.requested IS NOT NULL)))
        BEGIN SELECT RAISE(ABORT,'Perbarui sesi Ork untuk memilih provider worker.'); END""")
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


def available():
    return [m["id"] for m in providers.codex_catalog()]


def _role(job):
    return {None: "planner", "QA": "qa", "REVIEW": "reviewer"}.get(job, "worker")


def _override(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", "agent:" + key, optional=True)
    if row:
        return json.loads(row["value"])
    if key in ROLES:
        old = s.one("SELECT value FROM metadata WHERE key=?", "model:" + key, optional=True)
        if old:
            return providers.choice(model=old["value"])
    return None


def _setting(key, override, effective, source, parent=None):
    data = {"override": override, "effective": effective, "source": source}
    data["token"] = hashlib.sha256(encode([key, data, parent]).encode()).hexdigest()[:24]
    return data


def status(s, task_id=None):
    catalogs = providers.catalog(s)
    planner = _override(s, "planner")
    selected = providers.resolve(planner or providers.choice(), catalogs)
    settings = {
        "planner": _setting("planner", planner, selected, "planner" if planner else "default")
    }
    # A change to the next planner must not silently move the current team's work.
    live = s.one(
        """SELECT l.provider,coalesce(l.model,old.requested) model,l.effort
           FROM sessions a LEFT JOIN agent_launches l ON l.session_id=a.id
           LEFT JOIN model_launches old ON old.session_id=a.id
           WHERE a.active AND a.task_id IS NULL AND a.terminal IS NOT NULL""",
        optional=True,
    )
    if live and not live["provider"]:
        live = providers.resolve(providers.choice(model=live["model"]), catalogs)
    claudia = live or selected
    defaults = providers.resolve(providers.choice(claudia["provider"]), catalogs, subagent=True)
    following = {
        row["key"].removeprefix("follow_claudia:")
        for row in s.rows("SELECT key FROM metadata WHERE key GLOB 'follow_claudia:*'")
    }
    for role in ROLES[1:]:
        override = _override(s, role)
        if override:
            effective, source = providers.resolve(override, catalogs, subagent=True), role
        elif role in following:
            effective, source = claudia, "planner"
        else:
            effective, source = defaults, "provider_default"
        settings[role] = _setting(role, override, effective, source, [claudia, defaults])
    result = {
        "providers": catalogs,
        "settings": settings,
        "available": [m["id"] for m in catalogs["codex"]["models"]],
        "roles": {key: (item["override"] or {}).get("model") for key, item in settings.items()},
    }
    if task_id is not None:
        task = s.task(task_id)
        role = _role(task["job"])
        parent = settings[role]
        override = _override(s, task_id)
        effective = (
            providers.resolve(override, catalogs, subagent=True)
            if override
            else parent["effective"]
        )
        result["task"] = {
            **{k: task[k] for k in ("id", "revision", "state", "job")},
            "role": role,
            **_setting(
                task_id,
                override,
                effective,
                "task" if override else parent["source"],
                parent["token"],
            ),
        }
    return result


def configure(
    s,
    role,
    model,
    *,
    expected=None,
    provider="codex",
    effort=None,
    task_id=None,
    revision=None,
    token=None,
    reset=None,
    follow=False,
):
    need(role in ROLES, "Pilih planner, worker, reviewer atau qa.")
    need(task_id is not None or revision is None, "Revisi hanya berlaku untuk tugas.")
    if follow:
        need(
            role != "planner"
            and task_id is None
            and not reset
            and model is None
            and effort is None
            and provider == "codex",
            "Ikuti Claudia hanya untuk peran worker, reviewer atau qa tanpa pilihan khusus.",
        )
    if reset is None:
        reset = not follow and model is None and provider == "codex" and effort is None
    with s.tx():
        before = status(s, task_id)
        if task_id is not None:
            task = before["task"]
            need(task["role"] == role, "Peran tugas tidak cocok. Segarkan Board.")
            need(
                task["revision"] == revision
                and task["state"] == "queued"
                and not s.one(
                    "SELECT id FROM sessions WHERE task_id=? AND active", task_id, optional=True
                ),
                "Tugas sudah diambil atau revisi berubah. Segarkan Board.",
            )
            current = task
        else:
            current = before["settings"][role]
        old = current["override"]
        if token is not None:
            need(token == current["token"], "Pilihan berubah. Segarkan daftar model.")
        if expected is not None:
            need(
                (old["model"] if old else "default") == expected,
                "Pilihan berubah. Segarkan daftar model.",
            )
        key = "agent:" + (task_id or role)
        if not task_id:
            s.sql("DELETE FROM metadata WHERE key=?", ("model:" + role,))
            s.sql("DELETE FROM metadata WHERE key=?", ("follow_claudia:" + role,))
        if follow:
            s.sql("DELETE FROM metadata WHERE key=?", (key,))
            s.sql("INSERT INTO metadata VALUES(?, '1')", ("follow_claudia:" + role,))
            summary = "ikuti Claudia"
        elif reset:
            s.sql("DELETE FROM metadata WHERE key=?", (key,))
            summary = (
                "ikuti peran"
                if task_id
                else ("bawaan Codex" if role == "planner" else "bawaan provider Claudia")
            )
        else:
            config = providers.choice(provider, model, effort)
            providers.check(config, before["providers"])
            s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (key, encode(config)))
            summary = " · ".join((provider, model or "bawaan", effort or "bawaan"))
        s.event(task_id, "model", f"Model {role} · {summary}")
    return status(s, task_id)


def selection(s, task_id=None):
    data = status(s, task_id)
    item = data["task"] if task_id else data["settings"]["planner"]
    providers.check(item["effective"], data["providers"])
    return item


def pin(s, sid, item):
    cfg = item["effective"]
    s.sql(
        "INSERT INTO agent_launches VALUES(?,?,?,?,?)",
        (sid, cfg["provider"], cfg["model"], cfg["effort"], item["source"]),
    )


def saved(s, sid):
    return s.one(
        """SELECT coalesce(p.provider,'codex') provider,coalesce(l.requested,p.model) model,p.effort
           FROM sessions a LEFT JOIN agent_launches p ON p.session_id=a.id
           LEFT JOIN model_launches l ON l.session_id=a.id WHERE a.id=?""",
        sid,
    )


def resume_config(s, sid):
    config = saved(s, sid) if sid else providers.choice()
    need(
        config["provider"] == "codex", "Pembaruan percakapan hanya untuk Codex. Sesi dipertahankan."
    )
    catalogs = providers.catalog(s)
    if not sid or not s.one("SELECT 1 FROM agent_launches WHERE session_id=?", sid, optional=True):
        task_id = sid and s.one("SELECT task_id FROM sessions WHERE id=?", sid)["task_id"]
        config = providers.resolve(config, catalogs, subagent=bool(task_id))
    providers.check(config, catalogs)
    return config


def launch_config(s, session):
    config = saved(s, session["id"])
    providers.check(config, providers.catalog(s))
    s.sql("INSERT INTO model_launches VALUES(?,?)", (session["id"], config["model"]))
    return config


def launch_options(s, session):
    return providers.codex_options(launch_config(s, session))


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
        SELECT p.*,l.requested,coalesce(g.provider,'codex') provider,g.effort,g.source FROM participants p
        LEFT JOIN agent_launches g ON g.session_id=p.session_id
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
    models = commands.add_parser("models")
    models.add_argument("--task", help="Tampilkan pilihan satu tugas")
    actions = models.add_subparsers(dest="action")
    actions.add_parser("list").add_argument("--task", default=argparse.SUPPRESS)
    for action in ("discover", "connect"):
        cmd = actions.add_parser(action)
        cmd.add_argument("provider", choices=["agy"])
        cmd.add_argument("--task", default=argparse.SUPPRESS)
    follow = actions.add_parser("follow", help="Ikuti provider, model dan penalaran Claudia")
    follow.add_argument("role", choices=ROLES[1:])
    follow.add_argument("--token", help="Token pilihan dari ork models")
    for action in ("set", "reset"):
        command = actions.add_parser(action)
        command.add_argument("role", choices=ROLES)
        command.add_argument("--expected", help="Model sebelum perubahan, atau default")
        command.add_argument("--token", help="Token pilihan dari ork models")
        command.add_argument("--task", default=argparse.SUPPRESS, help="ID tugas dalam antrean")
        command.add_argument("--revision", type=int)
        if action == "set":
            command.add_argument("model", help="ID model atau default")
            command.add_argument("--provider", choices=providers.NAMES, default="codex")
            command.add_argument("--effort", default="default", help="Reasoning atau default")
    actions.add_parser("history").add_argument("task_id")


def handle(s, a):
    if a.action == "history":
        return history(s, a.task_id)
    if a.action == "follow":
        return configure(s, a.role, None, follow=True, token=a.token, task_id=a.task)
    if a.action == "connect":
        agy.connect(s, providers.executable("agy"))
    if a.action == "discover":
        providers.discover_agy(s)
    if a.action in ("set", "reset"):
        model = getattr(a, "model", "default")
        effort = getattr(a, "effort", "default")
        return configure(
            s,
            a.role,
            None if model == "default" else model,
            provider=getattr(a, "provider", "codex"),
            effort=None if effort == "default" else effort,
            expected=a.expected,
            token=a.token,
            task_id=a.task,
            revision=a.revision,
            reset=a.action == "reset",
        )
    return status(s, a.task)
