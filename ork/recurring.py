"""Explicit, periodic read assignments. Smart Queue owns reservation and dispatch."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from . import scheduler
from .common import clean, encode, need, slug, uid


def install(s):
    s.sql("""CREATE TABLE IF NOT EXISTS recurring(
        name TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects,
        identity TEXT NOT NULL, brief TEXT NOT NULL, every_minutes INTEGER NOT NULL,
        next_at INTEGER NOT NULL, paused INTEGER NOT NULL DEFAULT 0)""")
    s.sql("""CREATE TABLE IF NOT EXISTS recurring_runs(
        name TEXT NOT NULL REFERENCES recurring, scheduled_at INTEGER NOT NULL,
        recorded_at INTEGER NOT NULL, task_id TEXT UNIQUE REFERENCES tasks,
        skipped TEXT, PRIMARY KEY(name,scheduled_at))""")
    s.sql("""CREATE INDEX IF NOT EXISTS recurring_tasks ON recurring_runs(name,scheduled_at)
        WHERE task_id IS NOT NULL""")
    s.sql("""CREATE TABLE IF NOT EXISTS catalog_schedules(
        name TEXT PRIMARY KEY REFERENCES recurring)""")
    s.sql("""CREATE TABLE IF NOT EXISTS catalog_audits(
        name TEXT REFERENCES catalog_schedules, scheduled_at INTEGER, report TEXT NOT NULL,
        PRIMARY KEY(name,scheduled_at))""")
    # Removing and registering an alias again must not reactivate an old schedule.
    s.sql("""CREATE TRIGGER IF NOT EXISTS pause_recurring_on_removal
        AFTER INSERT ON events WHEN NEW.kind='project_removed'
        BEGIN UPDATE recurring SET paused=1 WHERE project=NEW.summary; END""")


def add_commands(commands):
    actions = commands.add_parser(
        "recurring", help="Jadwal berkala untuk tugas baca"
    ).add_subparsers(dest="action", required=True)
    p = actions.add_parser("add", help="Jadwalkan worker baca secara berkala")
    p.add_argument("name", help="Nama unik jadwal")
    p.add_argument("project", help="Alias proyek")
    p.add_argument("brief", help="Instruksi untuk worker baca")
    p.add_argument("--every-minutes", type=int, required=True, help="Interval dalam menit")
    p.add_argument("--start", help="Waktu pertama dengan zona, misalnya 2027-01-04T08:00+07:00")
    audit = actions.add_parser(
        "catalog", help="Jadwalkan audit lokal tanpa worker atau eksekusi tes"
    )
    audit.add_argument("name")
    audit.add_argument("project")
    audit.add_argument("--every-minutes", type=int, required=True)
    audit.add_argument("--start")
    actions.add_parser("list", help="Lihat jadwal aktif dan dijeda")
    actions.add_parser("tick", help="Periksa jadwal yang jatuh tempo dan jalankan Smart Queue")
    for action in ("pause", "resume", "history"):
        p = actions.add_parser(action)
        p.add_argument("name")
        if action == "history":
            p.add_argument("--limit", type=int, default=20)
            p.add_argument("--offset", type=int, default=0)


def handle(s, a):
    if a.action == "add":
        return create(s, a.name, a.project, a.brief, a.every_minutes, a.start)
    if a.action == "catalog":
        return create(
            s,
            a.name,
            a.project,
            "Audit katalog lokal tanpa worker",
            a.every_minutes,
            a.start,
            catalog=True,
        )
    if a.action == "list":
        return schedules(s)
    if a.action == "history":
        return history(s, a.name, a.limit, a.offset)
    if a.action == "tick":
        return {"runs": tick(s), "started": scheduler.drain(s)}
    need(a.action in ("pause", "resume"), "Perintah jadwal tidak dikenal.")
    return pause(s, a.name, a.action == "pause")


def schedules(s):
    return [_view(r) for r in s.rows("SELECT * FROM recurring ORDER BY name")]


def _iso(stamp):
    return datetime.fromtimestamp(stamp, UTC).isoformat()


def _view(row):
    return {
        "name": row["name"],
        "project": row["project"],
        "brief": row["brief"],
        "every_minutes": row["every_minutes"],
        "next_at": _iso(row["next_at"]),
        "paused": bool(row["paused"]),
    }


def _get(s, name):
    row = s.one("SELECT * FROM recurring WHERE name=?", slug(name), optional=True)
    need(row, "Jadwal tidak ditemukan. Periksa ork recurring list.")
    return row


def _identity(s, project):
    ref = s.project(project)
    root = Path(ref["root"])
    need(root.is_dir() and root.resolve() == root, "Lokasi proyek berubah.")
    parts = [root] if ref["kind"] == "folder" else [root, root / ".git"]
    keys = []
    for path in parts:
        need(not path.is_symlink(), "Lokasi proyek berubah.")
        st = path.stat()
        keys.append((st.st_dev, st.st_ino))
    return encode([ref, keys])


def _check(s, row):
    try:
        current = _identity(s, row["project"])
    except (OSError, RuntimeError):
        current = None
    need(current == row["identity"], "Proyek berubah. Periksa folder asal dan jadwal berkala.")


def verify_project(s, task_id):
    row = s.one(
        """SELECT r.project,r.identity FROM recurring_runs u JOIN recurring r USING(name)
           WHERE u.task_id=?""",
        task_id,
        optional=True,
    )
    if row:
        _check(s, row)


def create(s, name, project, brief, every_minutes, start=None, *, catalog=False):
    slug(name)
    brief = clean(brief)
    need(
        type(every_minutes) is int and 1 <= every_minutes <= 525600,
        "Interval harus 1–525600 menit.",
    )
    now = int(time.time())
    first = now + every_minutes * 60
    if start is not None:
        try:
            dt = datetime.fromisoformat(start)
            need(dt.tzinfo and not dt.microsecond and dt.year < 9998, "Waktu tidak valid.")
            first = int(dt.timestamp())
        except (TypeError, ValueError, OverflowError, OSError):
            raise ValueError(
                "Gunakan waktu dengan zona, misalnya 2027-01-04T08:00+07:00."
            ) from None
        need(first >= now, "Pilih waktu mulai yang belum lewat.")
    with s.tx():
        identity = _identity(s, project)
        need(
            not s.one("SELECT 1 FROM recurring WHERE name=?", name, optional=True),
            "Nama jadwal sudah dipakai. Periksa ork recurring list.",
        )
        s.sql(
            "INSERT INTO recurring(name,project,identity,brief,every_minutes,next_at) VALUES(?,?,?,?,?,?)",
            (name, project, identity, brief, every_minutes, first),
        )
        if catalog:
            s.sql("INSERT INTO catalog_schedules VALUES(?)", (name,))
        s.event(None, "recurring", f"Jadwal {name} · {project} setiap {every_minutes} menit")
        return _view(_get(s, name))


def pause(s, name, paused):
    with s.tx():
        row = _get(s, name)
        if row["paused"] != paused:
            next_at = row["next_at"]
            if not paused:
                _check(s, row)
                now = int(time.time())
                if next_at <= now:
                    next_at = _latest(row, now) + row["every_minutes"] * 60
            s.sql("UPDATE recurring SET paused=?,next_at=? WHERE name=?", (paused, next_at, name))
            action = "dijeda" if paused else "dilanjutkan"
            s.event(None, "recurring", f"Jadwal {name} {action}")
        return _view(_get(s, name))


def _latest(row, now):
    # Keep the original clock phase across missed intervals and restarts.
    return now - (now - row["next_at"]) % (row["every_minutes"] * 60)


def due(s):
    return bool(
        s.sql(
            "SELECT 1 FROM recurring WHERE NOT paused AND next_at<=? LIMIT 1", (int(time.time()),)
        ).fetchone()
    )


def _audits(s):
    # Avoid holding the queue write lock while reading project files.
    from . import catalog_reports

    reports = {}
    for row in s.rows(
        """SELECT * FROM recurring JOIN catalog_schedules USING(name)
        WHERE NOT paused AND next_at<=?""",
        int(time.time()),
    ):
        try:
            _check(s, row)
            alias = row["project"]
            report = catalog_reports.audit(s, alias, s.project(alias)["root"])
            count = len(report["skill_findings"]) + sum(
                len(item["findings"]) for item in report["features"]
            )
            count += len(report["unmapped_regressions"])
            new = report.pop("unmapped")
            report.update(
                summary=f"{count} temuan · {len(new)} kandidat fitur",
                unmapped_total=len(new),
                unmapped=[
                    {"id": i["id"], "entry": i["entries"][0], "source": i["sources"][0]}
                    for i in new[:50]
                ],
            )
        except (OSError, ValueError):
            report = {
                "summary": "Audit terhambat. Periksa folder dan jalankan ork catalog audit.",
                "blocked": True,
            }
        reports[row["name"], row["next_at"]] = report
    return reports


def tick(s):
    """Materialize each due occurrence at most once, before draining outside this transaction."""
    if not due(s):
        return []
    reports = _audits(s)
    results = []
    with s.tx():
        now = int(time.time())
        for row in s.rows(
            "SELECT * FROM recurring WHERE NOT paused AND next_at<=? ORDER BY next_at,name", now
        ):
            name = row["name"]
            stamp = _latest(row, now)
            task_id = skipped = None
            try:
                _check(s, row)
            except ValueError as exc:
                skipped = f"Jadwal dijeda. {exc}"
                s.sql("UPDATE recurring SET paused=1 WHERE name=?", (name,))
            if not skipped and s.one(
                """SELECT 1 FROM tasks WHERE id=(
                       SELECT task_id FROM recurring_runs WHERE name=? AND task_id IS NOT NULL
                       ORDER BY scheduled_at DESC LIMIT 1
                   ) AND state NOT IN ('done','failed','cancelled')""",
                name,
                optional=True,
            ):
                skipped = "Tugas sebelumnya belum selesai."
            if skipped:
                s.event(None, "recurring_skipped", f"{name} · {skipped}")
            elif s.one("SELECT name FROM catalog_schedules WHERE name=?", name, optional=True):
                report = reports.get((name, row["next_at"]))
                if report is None:
                    continue
                s.sql("INSERT INTO catalog_audits VALUES(?,?,?)", (name, stamp, encode(report)))
                s.event(None, "catalog_audit", f"{name} · {report['summary']}")
            else:
                task = s.create(uid("periodic-"), row["project"], name, row["brief"], job="DEV")
                task_id = task["id"]
                scheduler.enqueue(s, task_id, task["revision"], 50)
                s.event(task_id, "recurring", f"Jadwal {name} · {_iso(stamp)}")
            s.sql(
                "INSERT INTO recurring_runs VALUES(?,?,?,?,?)", (name, stamp, now, task_id, skipped)
            )
            s.sql(
                "UPDATE recurring SET next_at=? WHERE name=?",
                (stamp + row["every_minutes"] * 60, name),
            )
            results.append(
                {"name": name, "scheduled_at": _iso(stamp), "task_id": task_id, "skipped": skipped}
            )
    return results


def history(s, name, limit=20, offset=0):
    _get(s, name)
    need(1 <= limit <= 100 and 0 <= offset < 2**63, "Gunakan limit 1–100 dan offset mulai 0.")
    rows = s.rows(
        """SELECT u.scheduled_at,u.recorded_at,u.task_id,u.skipped,t.request_id,
           t.state,t.summary,t.attempt_id,q.error queue_error,r.body report,c.report audit
           FROM recurring_runs u LEFT JOIN tasks t ON t.id=u.task_id
           LEFT JOIN reports r ON r.attempt_id=t.attempt_id
           LEFT JOIN schedules q ON q.task_id=t.id
           LEFT JOIN catalog_audits c ON c.name=u.name AND c.scheduled_at=u.scheduled_at
           WHERE u.name=? ORDER BY u.scheduled_at DESC LIMIT ? OFFSET ?""",
        name,
        limit,
        offset,
    )
    for row in rows:
        for key in ("scheduled_at", "recorded_at"):
            row[key] = _iso(row[key])
        if audit := row.pop("audit"):
            data = json.loads(audit)
            row.update(
                report=data,
                state="blocked" if data.get("blocked") else "done",
                summary=data["summary"],
            )
        elif row["report"]:
            row["report"] = json.loads(row["report"])
    return rows
