"""Resume an idle worker's Codex conversation without retiring the Ork attempt."""

import os
import subprocess
import time
from pathlib import Path

from . import hc, models, providers, tracker
from .common import encode, need, uid

_CHANGED = "Sesi atau giliran worker berubah. Segarkan Board."
_UNCERTAIN = (
    "Terminal pengganti belum bisa dipastikan. Periksa tab worker lalu lanjutkan pembaruan."
)
_THREAD = "Percakapan Codex worker belum bisa dipastikan. Periksa terminal dan riwayat lokal."


def add_commands(commands):
    p = commands.add_parser(
        "refresh-worker", help="Perbarui worker siaga dan lanjutkan percakapannya"
    )
    p.add_argument("session_id")
    p.add_argument("--refresh-target", help="Nilai refresh_target dari ork status")


def handle(s, a):
    return refresh(s, a.session_id, a.refresh_target)


def _target(s, a, d, *, current=None):
    if not (
        a["task_id"]
        and a["registered"]
        and not hc.pending_cancel(s, a["id"])
        and hc.session_provider(s, a) == "codex"
        and hc.verified(s, a, d)
        and d.get("turn")
        and not d.get("records")
        and d["status"]["state"] in ("idle", "done")
        and a["ack"] == a["brief_rev"]
    ):
        return None
    if current is None:
        current = hc.session_current(s, a, d)
    if current is not False:
        return None
    task = s.task(a["task_id"])
    if task["job"] == "INTEGRATION" and s.one(
        """SELECT 1 FROM integration_runs WHERE request_id=?
           AND json_extract(body,'$.runner_attempt_id')=?
           AND json_extract(body,'$.state')='RUNNING'""",
        task["request_id"],
        a["id"],
        optional=True,
    ):
        return None
    if task["attempt_id"] != a["id"] or s.one(
        """SELECT 1 FROM deliveries d JOIN events e ON e.id=d.event_id
            WHERE d.target=? AND d.state NOT IN ('acked','cancelled')
            AND NOT (d.state IN ('pending','inbox_pending') AND e.kind='decision_ask')""",
        a["id"],
        optional=True,
    ):
        return None
    return f"{a['id']}/{a['terminal']}/{a['created_ms']}/{d['turn']}/{task['revision']}/{a['brief_rev']}"


def describe(s, a, d, row):
    pending = hc.pending_refresh(s, a["id"])
    if pending:
        row.update(refresh_pending=True, refresh_target=pending["token"], runtime_current=False)
    elif target := _target(s, a, d, current=row["runtime_current"]):
        row["refresh_target"] = target
    elif row["verified"] and not a["registered"] and d["labels"].get("ork.refresh"):
        row["awaiting_registration"] = True


def _log(s, a):
    # A single matching CLI log, open exclusively by this Ork session.
    sessions = s.rows("SELECT id,pid FROM sessions WHERE active AND pid>0 AND id!=?", a["id"])
    logs = tracker._logs([*sessions, a])
    path = logs.get(a["id"])
    need(path and list(logs.values()).count(path) == 1, _THREAD)
    return path


def _check_log(a, pending):
    root = (Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions").resolve()
    path = Path(pending["log"])
    need(
        path.is_relative_to(root) and tracker._thread(path, a["root"]) == pending["thread"], _THREAD
    )


def _options(s, a):
    # Reuse the model selected for this attempt. A new dispatch would also replace its brief.
    config = models.resume_config(s, a["id"])
    return hc.flags(s, a) + providers.codex_options(config)


def _prepare(s, a, target):
    d = hc.active(s, a)
    initial = _target(s, a, d)
    need(initial, "Pilih worker versi lama yang siaga dan sudah mengonfirmasi semua arahan.")
    need(target is None or initial == target, _CHANGED)
    path = _log(s, a)
    thread = tracker._thread(path, a["root"])
    need(thread, _THREAD)
    pending = {
        "token": uid("u"),
        "log": str(path),
        "thread": thread,
        "target": initial,
        "previous": a["terminal"],
        "created_ms": a["created_ms"],
        "pid": a["pid"],
    }
    return pending


def _archive(data):
    # Finished terminals remain visible to hc ls --all. Keep scrollback but remove
    # the two routing labels so recovery can only ever see one current binding.
    hc.call(
        "label",
        data["address"],
        "ork.previous-session=" + data["labels"]["ork.session"],
        "ork.session=",
        "ork=",
    )


def _stop(s, a, pending, *, retry):
    sid = a["id"]
    old = hc.call("get", a["terminal"])
    if retry and (not old or old.get("state") == "finished"):
        if old and old.get("labels", {}).get("ork.session") == sid:
            need(hc.same_terminal(s, a, old), _CHANGED)
            _archive(old)
        return
    if retry and hc.verified(s, a, old) and _target(s, a, old) != pending["target"]:
        # An interrupted preflight must not lock a still-live, subsequently used worker.
        with s.tx():
            s.sql(
                "DELETE FROM metadata WHERE key=? AND value=?",
                ("worker_refresh:" + sid, encode(pending)),
            )
        raise ValueError(_CHANGED)
    need(_target(s, a, old) == pending["target"] and str(_log(s, a)) == pending["log"], _CHANGED)
    matches = hc.terminals("--label", "ork.session=" + sid)
    need(
        len(matches) == 1 and matches[0]["address"] == a["terminal"],
        "Terminal worker tidak unik. Periksa ork recover --preview.",
    )
    # Commit the recovery pointer before closing. Never free the worker slot or run the queue.
    with s.tx():
        need(s.binding(sid) == a and _target(s, a, hc.active(s, a)) == pending["target"], _CHANGED)
        if not retry:
            s.sql("INSERT INTO metadata VALUES(?,?)", ("worker_refresh:" + sid, encode(pending)))
    try:
        need(_target(s, a, hc.active(s, a)) == pending["target"], _CHANGED)
        hc.call("kill", a["terminal"])
    finally:
        ended = hc.call("get", a["terminal"])
        if hc.same_terminal(s, a, ended) and ended["state"] == "live":
            with s.tx():
                s.sql("DELETE FROM metadata WHERE key=?", ("worker_refresh:" + sid,))
    if ended:
        need(hc.same_terminal(s, a, ended) and ended["state"] == "finished", _UNCERTAIN)
        _archive(ended)


def _replacement(s, a, pending, options):
    sid = a["id"]
    candidates = hc.terminals("--label", "ork.session=" + sid)
    # A previous run may have succeeded even though its caller timed out.
    need(len(candidates) <= 1, _UNCERTAIN)
    address = None
    if candidates:
        d = hc.call("get", candidates[0]["address"])
        need(hc.owned(s, a, d) and d["labels"].get("ork.refresh") == pending["token"], _UNCERTAIN)
        if d["state"] == "finished":
            _archive(d)
        else:
            address = d["address"]
    if not address:
        args = hc.launch_args(
            s, a, options, None, resume=pending["thread"], refresh_id=pending["token"]
        )
        address = hc.call(*args)["address"]
    deadline = time.monotonic() + 10
    while True:
        d = hc.call("get", address)
        need(
            hc.owned(s, a, d)
            and d["state"] == "live"
            and hc.current_runtime(d)
            and d["labels"].get("ork.refresh") == pending["token"]
            and d.get("argv", [])[-2:] == ["resume", pending["thread"]],
            _UNCERTAIN,
        )
        candidate = dict(a, terminal=address, pid=d["pid"], created_ms=d["created_ms"])
        if hc.verified(s, candidate, d):
            try:
                log = _log(s, candidate)
            except ValueError:
                pass  # Codex can appear before opening the requested rollout.
            else:
                need(str(log) == pending["log"], _THREAD)
                _check_log(a, pending)
                return candidate
        need(time.monotonic() < deadline, _UNCERTAIN)
        time.sleep(0.25)


def _connect(s, a, pending, candidate, instructions):
    sid = a["id"]
    with s.tx():
        need(
            s.binding(sid) == a
            and s.task(a["task_id"])["attempt_id"] == sid
            and hc.pending_refresh(s, sid) == pending,
            _CHANGED,
        )
        d = hc.active(s, candidate)
        need(
            hc.current_runtime(d) and d["labels"].get("ork.refresh") == pending["token"], _UNCERTAIN
        )
        s.sql(
            "UPDATE sessions SET terminal=?,created_ms=?,pid=?,registered=0 WHERE id=?",
            (d["address"], d["created_ms"], d["pid"], sid),
        )
        s.sql("DELETE FROM metadata WHERE key=?", ("worker_refresh:" + sid,))
        s.event(
            a["task_id"],
            "terminal",
            d["address"],
            detail={"previous_terminal": a["terminal"], "runtime": hc.RUNTIME},
        )
    hc._name_tab(s, candidate, d)
    # Registration happens on the first authorized MCP call. Never ask for an ACK or a
    # new report here. A task may already be in review or waiting for a decision.
    result = {
        "action": "resumed",
        "session_id": sid,
        "task_id": a["task_id"],
        "display_name": a["display_name"],
        "terminal": d["address"],
        "runtime_current": None,
    }
    try:
        d = hc.active(s, candidate)
        if d["status"]["state"] == "idle" and not d.get("turn") and not d.get("records"):
            hc.call("send", "--if", "idle", d["address"], instructions)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # Never repeat a possibly accepted send.
    deadline = time.monotonic() + 8
    while True:
        current = s.binding(sid)
        need(
            current["terminal"] == candidate["terminal"] and current["pid"] == candidate["pid"],
            _CHANGED,
        )
        if current["registered"]:
            need(hc.session_current(s, current, hc.active(s, current)), _CHANGED)
            return dict(result, action="refreshed", runtime_current=True)
        if time.monotonic() >= deadline:
            return dict(
                result,
                notice="Percakapan dilanjutkan. Tunggu koneksi MCP. Jika belum tersambung, minta worker membaca assignment saja di tabnya.",
            )
        time.sleep(0.25)


def refresh(s, sid, target=None):
    with hc.worker_lock(s):
        a = s.binding(sid)
        need(
            a["task_id"] and a["terminal"] and s.task(a["task_id"])["attempt_id"] == sid,
            "Pilih sesi worker aktif pada tugas ini.",
        )
        pending = hc.pending_refresh(s, sid)
        retry = pending is not None
        if pending:
            need(
                (target is None or target == pending["token"])
                and (a["terminal"], a["created_ms"], a["pid"])
                == (pending["previous"], pending["created_ms"], pending["pid"]),
                _CHANGED,
            )
        else:
            pending = _prepare(s, a, target)
        options = _options(s, a)
        instructions = (
            "Pembaruan Ork. Untuk giliran ini hanya panggil MCP ork assignment sekali, "
            "konfirmasikan status lalu berhenti. Dilarang mengulang tugas, mengubah berkas, "
            "ack, progress atau submit_report. Tunggu arahan baru. Petunjuk berikut hanya "
            "untuk pekerjaan berikutnya, bukan perintah pada giliran ini.\n"
            + hc.role_prompt("worker")
            + "\nAkhir petunjuk. Sekarang hanya baca assignment sekali lalu berhenti."
        )
        _check_log(a, pending)
        hc.require_current_source(a)
        _stop(s, a, pending, retry=retry)
        replacement = _replacement(s, a, pending, options)
        return _connect(s, a, pending, replacement, instructions)
