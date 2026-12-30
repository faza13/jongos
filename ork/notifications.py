"""Opt-in macOS alerts for committed task events and task-only click routing."""

import hashlib
import json
import plistlib
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from .common import encode, need, slug, uid

_STATE = "desktop:notifications"
_TARGET = "desktop:target"
_LABELS = {
    "done": "Tugas selesai",
    "failed": "Tugas gagal",
    "blocked": "Tugas terhambat",
    "needs_decision": "Perlu keputusan",
    "queue_error": "Kendala peluncuran tugas",
    "review": "Pemeriksaan tugas gagal",
}
_ERRORS = (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError)


def add_commands(commands):
    actions = commands.add_parser("notifications", help="Notifikasi tugas macOS").add_subparsers(
        dest="action", required=True
    )
    for name in ("status", "enable", "disable"):
        actions.add_parser(name)
    for name in ("open", "ack"):
        actions.add_parser(name).add_argument("token")


def _app(s):
    # Bundles live exactly one directory below this Ork home. A click resolves
    # its home from the bundle, never from user-controlled notification text.
    digest = hashlib.sha256(Path(__file__).with_name("Notifications.m").read_bytes()).hexdigest()
    return s.home / ("desktop-" + digest[:16]) / "Ork Notifications.app"


def _build(s):
    app = _app(s)
    if app.is_dir():
        return
    with tempfile.TemporaryDirectory(dir=s.home) as temp:
        bundle = Path(temp) / app.name
        contents = bundle / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        info = {
            "CFBundleExecutable": "OrkNotifications",
            "CFBundleIdentifier": "local.ork.notifications." + s.instance,
            "CFBundleName": "Ork Notifications",
            "CFBundlePackageType": "APPL",
            "CFBundleVersion": "1",
            "LSUIElement": True,
        }
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        subprocess.run(
            [
                "/usr/bin/clang",
                "-fobjc-arc",
                "-mmacosx-version-min=11.0",
                "-framework",
                "Cocoa",
                "-framework",
                "UserNotifications",
                str(Path(__file__).with_name("Notifications.m")),
                "-o",
                str(contents / "MacOS" / info["CFBundleExecutable"]),
            ],
            check=True,
            timeout=90,
        )
        subprocess.run(
            ["/usr/bin/codesign", "--force", "--sign", "-", str(bundle)], check=True, timeout=15
        )
        app.parent.mkdir(mode=0o700, exist_ok=True)
        bundle.rename(app)


def _native(s, *args):
    # open -W does not surface the app's exit code. Require a positive receipt.
    app = _app(s)
    need(app.is_dir(), "Jalankan ork notifications enable untuk menyiapkan aplikasi.")
    with tempfile.NamedTemporaryFile(dir=s.home) as receipt:
        subprocess.run(
            [
                "/usr/bin/open",
                "-g",
                "-n",
                "-W",
                "--stdout",
                receipt.name,
                "-a",
                str(app),
                "--args",
                *args,
            ],
            check=True,
            timeout=120 if args[0] == "enable" else 10,
            capture_output=True,
        )
        need(receipt.read().strip() == b"ok", "Periksa izin notifikasi Ork Notifications di macOS.")


def _read(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
    return json.loads(row["value"]) if row else None


def target(s):
    return _read(s, _TARGET)


def status(s):
    state = _read(s, _STATE)
    return {
        "enabled": bool(state),
        "last_event": state["cursor"] if state else None,
        "last_error": state.get("error") if state else None,
    }


def _enable(s):
    need(sys.platform == "darwin", "Notifikasi desktop memerlukan macOS.")
    need((Path.home() / ".local/bin/ork").is_file(), "Jalankan python3 install.py lebih dulu.")
    _build(s)
    _native(s, "enable")
    with s.tx():
        state = _read(s, _STATE) or {"cursor": s.revision(), "issued": {}}
        state.pop("error", None)
        s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (_STATE, encode(state)))
    return status(s)


def _batch(s, cursor, end):
    # Match current state too, so a decision answered while Herdr was closed
    # cannot prompt again. Never copy a brief or report to the lock screen.
    return s.rows(
        """WITH latest AS (
               SELECT MAX(id) id FROM events
               WHERE id>? AND id<=? AND kind IN (SELECT value FROM json_each(?))
               GROUP BY task_id,kind
           )
           SELECT e.id,e.kind,e.task_id,t.project FROM latest JOIN events e ON e.id=latest.id
           JOIN tasks t ON t.id=e.task_id
           JOIN event_context c ON c.event_id=e.id AND c.attempt_id IS t.attempt_id
           LEFT JOIN schedules q ON q.task_id=t.id AND q.revision=t.revision
           WHERE (e.kind=t.state OR (e.kind='queue_error' AND
               (t.state='starting' OR (t.state='queued' AND q.error IS NOT NULL))))
           AND (e.kind!='needs_decision' OR EXISTS (
               SELECT 1 FROM decisions d WHERE d.task_id=t.id AND d.attempt_id=t.attempt_id
               AND d.status='open'))
           AND (e.kind!='review' OR EXISTS (
               SELECT 1 FROM json_each(c.detail,'$.checks') WHERE value LIKE '% · FAIL'))
           ORDER BY e.id LIMIT 20""",
        cursor,
        end,
        encode(list(_LABELS)),
    )


def _claim(s):
    state = _read(s, _STATE)
    if not state or state["cursor"] >= (end := s.revision()):
        return []
    old = encode(state)
    rows = _batch(s, state["cursor"], end)
    state["cursor"] = rows[-1]["id"] if len(rows) == 20 else end
    batch = []
    for row in rows:
        token = uid("n")
        state["issued"][token] = row["id"]
        batch.append(
            {
                "token": token,
                "title": "Ork · " + _LABELS[row["kind"]],
                "body": row["project"] + " · " + row["task_id"],
            }
        )
    # Bound click history. JSON object order is sorted by key on disk.
    if len(state["issued"]) > 256:
        state["issued"] = dict(sorted(state["issued"].items(), key=lambda item: item[1])[-256:])
    # Claim before delivery. A lost native response must not replay a banner.
    changed = s.sql(
        "UPDATE metadata SET value=? WHERE key=? AND value=?", (encode(state), _STATE, old)
    )
    return batch if changed.rowcount else []


def poll(s):
    """The monitor must still sample CPU/disk when the notification app fails."""
    try:
        batch = _claim(s)
        if not batch:
            return
        try:
            _native(s, "send", encode(batch))
            error = None
        except _ERRORS:
            error = "Pengiriman belum terkonfirmasi. Periksa izin dan ork notifications enable."
        state = _read(s, _STATE)
        if state and batch[-1]["token"] in state["issued"] and state.get("error") != error:
            old = encode(state)
            state["error"] = error
            s.sql(
                "UPDATE metadata SET value=? WHERE key=? AND value=?", (encode(state), _STATE, old)
            )
    except _ERRORS:
        return


def _open(s, token):
    with s.tx():
        state = _read(s, _STATE)
        event_id = state and state["issued"].get(slug(token))
        need(event_id, "Notifikasi sudah usang atau berasal dari lokasi data lain.")
        event = s.one(
            "SELECT e.kind,t.id FROM events e JOIN tasks t ON t.id=e.task_id WHERE e.id=?",
            event_id,
        )
        need(event["kind"] in _LABELS, "Event bukan notifikasi tugas.")
        click = {"token": uid("c"), "task_id": event["id"]}
        s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (_TARGET, encode(click)))
    # Only navigate. Never send input, focus an agent or answer a decision.
    subprocess.run(["/usr/bin/open", "-a", "Herdr"], check=True, timeout=10)
    show = ["herdr-app", "do", "layout.show", "--id", "ork-codex"]
    if subprocess.run(show, check=False, capture_output=True, timeout=10).returncode:
        subprocess.run(
            ["herdr-app", "do", "layout.switch", "--name", "ork-codex"],
            capture_output=True,
            check=True,
            timeout=10,
        )
        subprocess.run(show, capture_output=True, check=True, timeout=10)
    return click


def handle(s, a):
    if a.action == "enable":
        return _enable(s)
    if a.action == "disable":
        with s.tx():
            s.sql("DELETE FROM metadata WHERE key IN (?,?)", (_STATE, _TARGET))
    if a.action == "open":
        return _open(s, a.token)
    if a.action == "ack":
        result = s.sql(
            "DELETE FROM metadata WHERE key=? AND json_extract(value,'$.token')=?",
            (_TARGET, slug(a.token)),
        )
        return {"acknowledged": bool(result.rowcount)}
    return status(s)
