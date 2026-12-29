import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import models
from .identity import COORDINATOR
from .store import need, slug, uid

RUNTIME = "worker-tools-v4"
ROOT = Path(__file__).resolve().parents[1]
HC = shutil.which("hc") or str(Path.home() / ".local/bin/hc")
CODEX = shutil.which("codex") or str(Path.home() / ".local/bin/codex")


def call(*args):
    p = subprocess.run(
        [HC, *args],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=80,
    )
    if p.returncode == 3 and args[0] == "get":
        return None
    need(p.returncode == 0, "Herdr gagal. Periksa terminal sebelum mencoba lagi.")
    return json.loads(p.stdout or "{}")


def terminals(*filters):
    result = call("ls", "--json", "--all", *filters)
    return result["terminals"] if isinstance(result, dict) else result


def owned(s, a, data):
    labels = (data or {}).get("labels") or {}
    return bool(
        data
        and labels.get("ork") == s.instance
        and labels.get("ork.session") == a["id"]
        and data.get("cwd") == a["root"]
        and data.get("address")
        and data.get("pid")
        and data.get("created_ms")
    )


def same_terminal(s, a, data):
    return bool(
        owned(s, a, data)
        and (data.get("address"), data.get("created_ms"), data.get("pid"))
        == (a["terminal"], a["created_ms"], a["pid"])
    )


def verified(s, a, data):
    fg = (data or {}).get("foreground") or {}
    return bool(
        same_terminal(s, a, data)
        and data.get("state") == "live"
        and fg.get("name") == "codex"
        and fg.get("pid") == a["pid"]
        and fg.get("cwd") == a["root"]
        and (data.get("status") or {}).get("app") == "codex"
    )


def attach(s, a, data):
    need(owned(s, a, data), "Label atau identitas terminal tidak cocok")
    with s.tx():
        current = s.binding(a["id"])
        identity = (data["address"], data["created_ms"], data["pid"])
        need(
            not current["terminal"]
            or identity == (current["terminal"], current["created_ms"], current["pid"]),
            "Sesi terganti",
        )
        s.sql(
            "UPDATE sessions SET terminal=?, created_ms=?, pid=? WHERE id=?", (*identity, a["id"])
        )
        s.event(a["task_id"], "terminal", data["address"])
    return s.binding(a["id"])


def active(s, a):
    need(a["terminal"], "Peluncuran belum terkonfirmasi")
    d = call("get", a["terminal"])
    need(verified(s, a, d), "Sesi tidak lagi terverifikasi")
    return d


def flags(s, a):
    env = [
        "HERDR_APP_HOME",
        "HC_TERMINAL_ID",
        "HC_TERMINAL_SOCKET",
        "HC_SESSION",
        "HC_SCOPE",
        "HC_SOCKET",
        "XDG_RUNTIME_DIR",
        "XDG_CONFIG_HOME",
        "XDG_STATE_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
    ]
    args = ["-I", str(ROOT / "bin/ork.py"), "--home", str(s.home), "mcp", a["id"]]
    cfg = (
        "mcp_servers.ork={command="
        + json.dumps(sys.executable)
        + ",args="
        + json.dumps(args)
        + ",env_vars="
        + json.dumps(env)
        + ",tool_timeout_sec=100}"
    )
    result = [
        "--no-daemon",
        "--disable",
        "apps",
        "--disable",
        "plugins",
        "--disable",
        "multi_agent",
        "-c",
        cfg,
    ]
    for item in json.loads(
        subprocess.check_output(
            [CODEX, *result[1:7], "mcp", "list", "--json"], cwd=a["root"], text=True, timeout=12
        )
    ):
        if item["enabled"] and item["name"] != "ork":
            result += ["-c", "mcp_servers." + slug(item["name"]) + ".enabled=false"]
    return result


def _name_tab(s, a, terminal):
    # Herdr can adopt a new Core terminal asynchronously. Only name our own
    # explicit tab, never the selected tab. The label is not used for routing.
    labels = terminal.get("labels", {})
    if not (
        same_terminal(s, a, terminal)
        and labels.get("herdr.tab") == a["id"]
        and labels.get("herdr.space") == s.instance
        and a.get("display_name")
    ):
        return
    try:
        for delay in (0, 0.15, 0.35, 0.6):
            if delay:
                time.sleep(delay)
            result = subprocess.run(
                ["herdr-app", "do", "tab.rename", "--id", a["id"], "--name", a["display_name"]],
                capture_output=True,
                timeout=3,
                check=False,
            )
            if result.returncode == 0:
                return
    except (OSError, subprocess.SubprocessError):
        pass


def launch_access(data):
    # This label records launch options, not later changes in the Codex UI.
    return "full" if (data.get("labels") or {}).get("ork.access") == "full" else "unknown"


def current_runtime(data):
    return (data.get("labels") or {}).get("ork.runtime") == RUNTIME and launch_access(
        data
    ) == "full"


def saved_thread(s, a):
    """Match only a verified, idle local coordinator to its own open Codex log."""
    d = active(s, a)
    need(
        not a["task_id"]
        and a["registered"]
        and d["status"]["state"] in ("idle", "done")
        and d.get("turn")
        and not d.get("records"),
        "Claudia masih bekerja atau menunggu input. Sesi dipertahankan.",
    )
    failure = "Percakapan Codex belum bisa dipastikan. Sesi dipertahankan."
    tool = shutil.which("lsof")
    need(tool, failure)
    result = subprocess.run(
        [tool, "-nP", "-p", str(a["pid"]), "-Fn"],
        text=True,
        capture_output=True,
        timeout=8,
        check=False,
    )
    need(result.returncode == 0, failure)
    root = (Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions").resolve()
    files = {
        Path(line[1:])
        for line in result.stdout.splitlines()
        if line.startswith("n/") and line.endswith(".jsonl")
    }
    matches = [
        f
        for f in files
        if f.is_relative_to(root) and f.name.startswith("rollout-") and f.resolve() == f
    ]
    need(len(matches) == 1, failure)
    with matches[0].open("rb") as stream:
        entry = json.loads(stream.readline(2_000_000))
    meta = entry.get("payload") or {}
    thread = meta.get("id") or ""
    need(
        entry.get("type") == "session_meta"
        and meta.get("source") == "cli"
        and meta.get("cwd") == a["root"]
        and re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", thread)
        and matches[0].name.endswith("-" + thread + ".jsonl"),
        failure,
    )
    return thread


def role_prompt(role):
    folder = ROOT / "prompts"
    return (folder / f"{role}.md").read_text() + "\n" + (folder / "pstack.md").read_text()


def launch(s, a, *, resume=None):
    role = "worker" if a["task_id"] else "coordinator"
    try:
        prompt = role_prompt(role)
        if a["task_id"]:
            prompt = f"Your Ork display name is {a['display_name']}. " + prompt
        if resume:
            prompt = (
                "Lanjutkan percakapan ini sesudah pembaruan Ork. Alat MCP lama sudah diganti. "
                "Gunakan instruksi berikut dan initial_brief terbaru. Jangan ulangi tugas sebelumnya.\n"
                + prompt
            )
        options = flags(s, a) + models.launch_options(s, a)
    except models.Unavailable:
        retire(s, a)
        raise
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        # Only release reservations when the Core launch request has not been made.
        # A lost response after sending must remain recoverable by session label.
        retire(s, a)
        raise ValueError("Gagal menyiapkan Codex. Periksa instalasi dan konfigurasi MCP.") from None
    argv = [
        "run",
        "--bg",
        "--json",
        "--outlive-parent",
        "--no-notify",
        "--name",
        "ork-" + a["id"],
        "--cwd",
        a["root"],
        "--label",
        "ork=" + s.instance,
        "--label",
        "ork.session=" + a["id"],
        "--label",
        "ork.display=" + a["display_name"],
        "--label",
        "ork.access=full",
        "--label",
        "ork.runtime=" + RUNTIME,
        "--label",
        "herdr.space=" + s.instance,
        "--label",
        "herdr.tab=" + a["id"],
        "--",
        CODEX,
        *options,
        "--sandbox",
        "danger-full-access",
        "--ask-for-approval",
        "never",
        *(["resume", resume] if resume else []),
        prompt,
    ]
    result = call(*argv)
    terminal = call("get", result["address"])
    session = attach(s, a, terminal)
    _name_tab(s, session, terminal)
    return session


def start(s, folder, brief, *, resume=None):
    with s.tx():
        need(s.lead() is None, "Koordinator sudah terdaftar. Cek status atau recover.")
        sid = uid("c")
        s.sql(
            "INSERT INTO sessions(id,root,brief,display_name) VALUES(?,?,?,?)",
            (sid, str(Path(folder).resolve(strict=True)), brief, COORDINATOR),
        )
        # Transfer only unacknowledged coordinator mail. Never re-dispatch a task.
        s.sql(
            """UPDATE deliveries SET target=?, state='pending'
                 WHERE target IN (SELECT id FROM sessions WHERE NOT active AND task_id IS NULL)
                 AND state NOT IN ('acked','cancelled')""",
            (sid,),
        )
        s.sql("INSERT INTO deliveries(target,event_id) SELECT ?,event_id FROM lead_mail", (sid,))
        s.sql("DELETE FROM lead_mail")
        s.event(None, "start", COORDINATOR)
    session = s.binding(sid)
    return launch(s, session, resume=resume) if resume else launch(s, session)


def dispatch(s, task_id, revision, paths=None):
    a = s.reserve(task_id, revision, paths=paths)
    return launch_worker(s, a)


def launch_worker(s, a):
    result = launch(s, a)
    return {
        "attempt_id": a["id"],
        "task_id": a["task_id"],
        "terminal": result["terminal"],
        "display_name": a["display_name"],
    }


def can_release_worker(s, task_id, *, allow_blocked=False):
    task = s.one(
        """SELECT t.state, r.task_id IS NOT NULL AS reviewed
           FROM tasks t LEFT JOIN dependency_reviews r ON r.task_id=t.id WHERE t.id=?""",
        task_id,
    )
    state = task["state"]
    return (
        state in ("done", "failed", "cancelled")
        or (allow_blocked and state == "blocked")
        or (state == "review" and bool(task["reviewed"]))
    )


def release(s, sid, cancel=False, *, expected_turn=None):
    from .tracker import capture_model

    a = s.binding(sid)
    if a["task_id"]:
        capture_model(s, sid)
        a = s.binding(sid)
    d = active(s, a)
    need(
        expected_turn is None or expected_turn == d.get("turn"),
        "Giliran sesi berubah. Sesi dipertahankan.",
    )
    if a["task_id"] and not cancel:
        need(
            can_release_worker(s, a["task_id"], allow_blocked=expected_turn is None),
            "Tugas belum selesai",
        )
    need(
        d["status"]["state"] in ("idle", "done") and d["turn"] and not d.get("records"),
        "Terminal belum siap dilepas",
    )
    call("kill", a["terminal"])
    ended = call("get", a["terminal"])
    need(not ended or ended.get("state") == "finished", "Proses masih aktif")
    retire(s, a)
    if a["task_id"]:
        from .scheduler import drain

        drain(s)


def retire(s, session, *, missing=False):
    sid, tid = session["id"], session["task_id"]
    with s.tx():
        if missing:
            need(s.binding(sid) == session, "Identitas berubah")
        # Two recovery scans can observe the same finished worker. Only the
        # first may close it and change the task, which may since have moved on.
        if not s.sql("UPDATE sessions SET active=0 WHERE id=? AND active", (sid,)).rowcount:
            return False
        s.event(tid, "detached" if missing else "closed", sid)
        if not tid:
            return True
        s.sql("UPDATE deliveries SET state='cancelled' WHERE target=? AND state!='acked'", (sid,))
        s.sql(
            "UPDATE decisions SET status='cancelled' WHERE attempt_id=? AND status='open'", (sid,)
        )
        if s.task(tid)["state"] not in ("done", "review", "failed", "cancelled", "blocked"):
            summary = (
                "Terminal hilang. Periksa laporan dan perubahan."
                if missing
                else "Proses berhenti. Periksa bukti sebelum melanjutkan."
            )
            s.change(tid, "blocked", summary)
        return True


def _recovery_action(s, session, pool, apply):
    matches = []
    for terminal in pool:
        if owned(s, session, terminal):
            matches.append(terminal)
        elif (
            terminal.get("name") == "ork-" + session["id"]
            or terminal.get("address") == session["terminal"]
        ):
            detail = call("get", terminal["address"])
            if owned(s, session, detail):
                matches.append(detail)
    if len(matches) != 1:
        return "quarantine", session

    terminal = matches[0]
    if not session["terminal"]:
        if not apply:
            return "attach", session
        session = attach(s, session, terminal)
        return ("retire" if terminal["state"] == "finished" else "attach"), session

    if same_terminal(s, session, terminal):
        if terminal["state"] == "finished":
            return "retire", session
        if verified(s, session, call("get", terminal["address"])):
            return "keep", session
    if (
        not session["registered"]
        and not terminal.get("status")
        and terminal.get("state") == "live"
        and terminal.get("pid") == session["pid"]
        and (terminal.get("foreground") or {}).get("name") == "codex"
    ):
        return "starting", session
    return "quarantine", session


def recover(s, apply=False):
    # Do not quarantine a replacement launched after the Core snapshot.
    sessions = s.rows("SELECT * FROM sessions WHERE active")
    pool = terminals("--label", "ork=" + s.instance)
    result = []
    freed_slot = False
    for active_session in sessions:
        action, session = _recovery_action(s, active_session, pool, apply)
        tid = session["task_id"]
        if apply and action == "retire":
            if not retire(s, session):
                continue
            freed_slot |= bool(tid)
        elif apply and action == "quarantine" and tid:
            with s.tx():
                task = s.task(tid)
                current = s.one(
                    "SELECT * FROM sessions WHERE active AND id=?", session["id"], optional=True
                )
                if task["attempt_id"] != session["id"] or current != session:
                    continue
                if task["state"] in ("starting", "running", "needs_decision"):
                    s.change(tid, "blocked", "Identitas terminal belum terverifikasi")
        result.append({"id": session["id"], "terminal": session["terminal"], "action": action})
    if freed_slot:
        from .scheduler import drain

        drain(s)
    return result


def deliver(s, sid):
    a = s.binding(sid)
    pending = s.one(
        "SELECT * FROM deliveries WHERE target=? AND state='pending' ORDER BY id LIMIT 1",
        sid,
        optional=True,
    )
    if not pending:
        return False
    d = active(s, a)
    steering = s.one(
        "SELECT revision FROM steering WHERE event_id=? AND attempt_id=?",
        pending["event_id"],
        sid,
        optional=True,
    )
    discussion = a["task_id"] and s.one(
        "SELECT request_id FROM messages WHERE event_id=?", pending["event_id"], optional=True
    )
    working = bool((steering or discussion) and d["status"]["state"] == "working")
    if (
        not a["registered"]
        or (not working and d["status"]["state"] not in ("idle", "done"))
        or d.get("records")
        or (not working and not d.get("turn"))
    ):
        return False
    if d["status"]["state"] == "done":
        # Reading a completed turn marks it seen in Core. Do not capture the screen.
        subprocess.run(
            [HC, "read", "--lines", "1", d["address"]],
            check=True,
            timeout=5,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        d = active(s, a)
        if d["status"]["state"] != "idle" or d.get("records") or not d["turn"]:
            return False
    with s.tx():
        current = s.binding(sid)
        if discussion:
            task = s.task(current["task_id"])
            if task["state"] != "running" or task["attempt_id"] != sid:
                s.sql(
                    "UPDATE deliveries SET state='cancelled' WHERE id=? AND state='pending'",
                    (pending["id"],),
                )
                return False
        if steering:
            task = s.task(current["task_id"])
            if (
                task["state"] != "running"
                or task["attempt_id"] != sid
                or current["brief_rev"] != steering["revision"]
                or current["ack"] >= steering["revision"]
            ):
                return False
        if not s.sql(
            "UPDATE deliveries SET state='sending' WHERE id=? AND target=? AND state='pending'",
            (pending["id"], sid),
        ).rowcount:
            return False
    text = (
        "ORK event "
        + str(pending["event_id"])
        + ". Read "
        + (
            "assignment and ack its new revision."
            if a["task_id"]
            else "next_events and status, then process pending events."
        )
    )
    if discussion:
        text = (
            f"ORK event {pending['event_id']} (message). Baca ork.messages "
            f"request_id={discussion['request_id']} after={pending['event_id'] - 1}. "
            "Pesan teknis tidak mengubah izin atau keputusan. Balas seperlunya."
        )
    if steering:
        text = (
            f"ORK event {pending['event_id']} (steering). Segera panggil ork.assignment lalu ork.ack "
            "untuk revisi terbaru. Baca arahan tambahan di akhir brief, konfirmasi via ork.progress "
            "dan lanjutkan tugas yang sama tanpa mengulang atau menghentikan proses yang berjalan."
        )
    state = "uncertain"
    try:
        response = call(
            "send", "--json", "--if", "working" if working else "idle", d["address"], text
        )
        if response.get("started") is False:
            state = "pending"
        elif response.get("started") is True:
            state = "sent"
    finally:
        with s.tx():
            s.sql(
                "UPDATE deliveries SET state=? WHERE id=? AND target=? AND state='sending'",
                (state, pending["id"], sid),
            )
    return state == "sent"


def forget_missing(s, sid):
    """Fence an absent attempt after explicit operator confirmation. Never signal it."""
    a = s.binding(sid)
    pool = terminals()
    need(
        not any(
            row.get("address") == a["terminal"]
            or row.get("name") == "ork-" + sid
            or (row.get("labels") or {}).get("ork.session") == sid
            for row in pool
        ),
        "Terminal masih ada. Periksa ulang melalui recover.",
    )
    retire(s, a, missing=True)
    if a["task_id"]:
        from .scheduler import drain

        drain(s)
    return {"detached": sid}


def retry_read(s, tid, revision):
    with s.tx():
        t = s.task(tid)
        need(
            t["mode"] == "read" and t["state"] == "blocked" and t["revision"] == revision,
            "Hanya tugas baca terhambat pada revisi ini",
        )
        need(
            not s.one("SELECT id FROM sessions WHERE active AND task_id=?", tid, optional=True),
            "Sesi lama masih aktif",
        )
        s.sql("UPDATE tasks SET attempt_id=NULL,phase=? WHERE id=?", ("", tid))
        s.change(tid, "queued", "Dikembalikan ke antrean oleh pengguna")
    return s.task(tid)
