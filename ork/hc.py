import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

from . import (
    browser_mcp,
    models,
    providers,
    queue_dispatch,
    runtime,
    terminal_identity,
    worker_limits,
)
from .common import clean, need, uid
from .identity import COORDINATOR
from .terminal_identity import (
    HC,
    foreground_matches,
    owned,
    same_terminal,
    session_provider,
    verified,
)

APPS = terminal_identity.APPS
BROWSERS = browser_mcp.diagnostics()
RUNTIME = browser_mcp.runtime(BROWSERS) + "-qa2-mp4"
COORDINATOR_RUNTIME = RUNTIME + "-pr2-release-maint"
ROOT = Path(__file__).resolve().parents[1]
# Keep the launcher and MCP fingerprints fixed for their entire process lifetimes.
LOADED_BUILDS = runtime.builds(ROOT)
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


def _mcp_args(s, a):
    return ["-I", str(ROOT / "bin/ork.py"), "--home", str(s.home), "mcp", a["id"]]


def mcp_servers(s, a):
    return {
        "ork": {"command": sys.executable, "args": _mcp_args(s, a)},
        **browser_mcp.servers(s.home, a, BROWSERS),
    }


def flags(s, a):
    env = [
        "CODEX_HOME",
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
    args = _mcp_args(s, a)
    # Maintenance can run the full local test suite before installation.
    timeout = 100
    if not a.get("task_id"):
        env.extend(("SSH_AUTH_SOCK", "GH_CONFIG_DIR", "GLAB_CONFIG_DIR"))
        timeout = 1200
    cfg = (
        "mcp_servers.ork={command="
        + json.dumps(sys.executable)
        + ",args="
        + json.dumps(args)
        + ",env_vars="
        + json.dumps(env)
        + f",tool_timeout_sec={timeout}}}"
    )
    # Inherit Codex's configured tools. Ork owns delegation and its session binding.
    return [
        "--no-daemon",
        "--disable",
        "multi_agent",
        *browser_mcp.flags(s.home, a, BROWSERS),
        "-c",
        cfg,
    ]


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


def current_runtime(data, *, coordinator=False, builds=None):
    expected = COORDINATOR_RUNTIME if coordinator else RUNTIME
    labels = data.get("labels") or {}
    if labels.get("ork.runtime") != expected or launch_access(data) != "full":
        return False
    if builds is None:
        builds = runtime.builds(ROOT)
    build = builds.get("coordinator" if coordinator else "worker")
    return bool(build and labels.get("ork.build") == build)


def session_current(s, a, data, *, builds=None):
    if builds is None:
        builds = runtime.builds(ROOT)
    if not current_runtime(data, coordinator=not a["task_id"], builds=builds):
        return False
    if not a["registered"]:
        return None  # Launch labels alone cannot confirm which MCP process answered.
    return runtime.matches(s, a, builds[runtime.role(a)])


def require_current_source(a):
    role = runtime.role(a)
    build = LOADED_BUILDS.get(role)
    need(
        build and build == runtime.builds(ROOT).get(role),
        "Sumber Ork berubah atau tidak lengkap. Periksa instalasi sebelum memperbarui sesi.",
    )


def supports_decision_threads(data):
    # v8 already understands Inbox discussions while waiting for a tools refresh.
    runtime = (data.get("labels") or {}).get("ork.runtime")
    compatible = (
        runtime == "worker-tools-v8"
        or re.fullmatch(
            r"worker-tools-v(?:9|10-[0-9a-f]{12})(?:-qa(?:-pr)?|-qa2(?:-mp[234]?)?(?:-pr2(?:-release(?:-maint)?)?)?)?",
            str(runtime),
        )
        is not None
    )
    return compatible and launch_access(data) == "full"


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
            if not a["task_id"] and not a["brief"]:
                prompt += (
                    "\nSetelah pembaruan, baca status lewat MCP ork dan "
                    "konfirmasikan bahwa percakapan dilanjutkan. Periksa juga Inbox lewat "
                    "next_events(timeout_s=0). Tindak lanjuti decision_ask dan decision_confirm "
                    "yang belum ditangani lewat decision_thread sesuai panduan. Jangan mengulang "
                    "pekerjaan lama atau menganggap pertanyaan sebagai persetujuan."
                )
        config = models.launch_config(s, a)
        provider = config["provider"]
        if provider == "codex":
            options = flags(s, a) + providers.codex_options(config)
        else:
            from . import provider_args

            need(not resume, "Percakapan Codex tidak bisa dipindahkan ke provider lain.")
            options = provider_args.options(s, a, config, mcp_servers)
        args = launch_args(s, a, options, prompt, resume=resume, provider=provider)
    except providers.Unavailable:
        retire(s, a)
        raise
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        # Only release reservations when the Core launch request has not been made.
        # A lost response after sending must remain recoverable by session label.
        retire(s, a)
        raise ValueError("Gagal menyiapkan agen. Periksa instalasi dan konfigurasi MCP.") from None
    result = call(*args)
    terminal = call("get", result["address"])
    session = attach(s, a, terminal)
    _name_tab(s, session, terminal)
    return session


def launch_args(s, a, options, prompt, *, resume=None, refresh_id=None, provider="codex"):
    build = LOADED_BUILDS.get(runtime.role(a))
    need(build, "Periksa instalasi Ork sebelum meluncurkan sesi.")
    if provider == "codex":
        command = [
            CODEX,
            *options,
            "--sandbox",
            "danger-full-access",
            "--ask-for-approval",
            "never",
            *(["resume", resume] if resume else []),
            *([prompt] if prompt else []),
        ]
    else:
        need(not resume and prompt, "Buka sesi baru untuk provider ini.")
        command = [
            providers.executable(provider),
            *options,
            *(["--prompt-interactive"] if provider == "agy" else []),
            prompt,
        ]
    env = []
    if a["task_id"] and s.task(a["task_id"])["mode"] == "read":
        env.append(terminal_identity.READ_PYTHON_ENV)
    if provider == "codex" and "--profile" in options:
        env.append(f"CODEX_HOME={providers.codex_home().absolute()}")
    if provider == "agy":
        env.extend(("ORK_AGY_HOME=" + str(s.home), "ORK_AGY_SESSION=" + a["id"]))
    if env:
        command = ["/usr/bin/env", *env, *command]
    return [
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
        "ork.provider=" + provider,
        "--label",
        "ork=" + s.instance,
        "--label",
        "ork.session=" + a["id"],
        "--label",
        "ork.display=" + a["display_name"],
        "--label",
        "ork.access=full",
        "--label",
        "ork.runtime=" + (RUNTIME if a["task_id"] else COORDINATOR_RUNTIME),
        "--label",
        "ork.build=" + build,
        "--label",
        "herdr.space=" + s.instance,
        "--label",
        "herdr.tab=" + a["id"],
        *(["--label", "ork.refresh=" + refresh_id] if refresh_id else []),
        "--",
        *command,
    ]


def pending_refresh(s, sid):
    row = s.one("SELECT value FROM metadata WHERE key=?", "worker_refresh:" + sid, optional=True)
    return json.loads(row["value"]) if row else None


def start(s, folder, brief, *, resume=None, resume_from=None):
    with s.tx():
        need(s.lead() is None, "Koordinator sudah terdaftar. Cek status atau recover.")
        model = (
            {"effective": models.resume_config(s, resume_from), "source": "planner"}
            if resume
            else models.selection(s)
        )
        sid = uid("c")
        s.sql(
            "INSERT INTO sessions(id,root,brief,display_name) VALUES(?,?,?,?)",
            (sid, str(Path(folder).resolve(strict=True)), brief, COORDINATOR),
        )
        models.pin(s, sid, model)
        # A coordinator thread can outlive a terminal or an interrupted refresh.
        s.sql(
            """UPDATE decisions SET attempt_id=?
                 WHERE task_id IS NULL AND status IN ('open','answered')
                   AND attempt_id IN (SELECT id FROM sessions WHERE NOT active AND task_id IS NULL)""",
            (sid,),
        )
        # Do not re-send a thread event that may already have reached the conversation.
        # The new lead can inspect unresolved deliveries through next_events.
        s.sql(
            """UPDATE deliveries SET target=?, state=CASE
                    WHEN event_id IN (SELECT id FROM events WHERE kind IN
                                      ('decision_ask','decision_confirm'))
                    THEN CASE WHEN state='sending' THEN 'uncertain' ELSE state END
                    ELSE 'pending' END
                 WHERE target IN (SELECT id FROM sessions WHERE NOT active AND task_id IS NULL)
                 AND state NOT IN ('acked','cancelled')""",
            (sid,),
        )
        s.sql(
            """INSERT INTO deliveries(target,event_id,state)
                 SELECT ?,e.id,CASE WHEN e.kind IN ('decision_ask','decision_confirm')
                                   THEN 'inbox_pending' ELSE 'pending' END
                 FROM lead_mail l JOIN events e ON e.id=l.event_id""",
            (sid,),
        )
        s.sql("DELETE FROM lead_mail")
        s.event(None, "start", COORDINATOR)
    session = s.binding(sid)
    return launch(s, session, resume=resume) if resume else launch(s, session)


def dispatch(s, task_id, revision, paths=None):
    a = s.reserve(task_id, revision, paths=paths)
    return launch_worker(s, a)


def launch_worker(s, a):
    result = launch(s, a)
    stop_cancelled(s, a["id"])
    return {
        "attempt_id": a["id"],
        "task_id": a["task_id"],
        "terminal": result["terminal"],
        "display_name": a["display_name"],
    }


_FINAL_STATES = ("done", "failed", "cancelled")


def can_release_worker(s, task_id, *, allow_blocked=False):
    task = s.one(
        """SELECT t.state, r.task_id IS NOT NULL AS reviewed
           FROM tasks t LEFT JOIN dependency_reviews r ON r.task_id=t.id WHERE t.id=?""",
        task_id,
    )
    state = task["state"]
    return (
        state in _FINAL_STATES
        or (allow_blocked and state == "blocked")
        or (state == "review" and bool(task["reviewed"]))
    )


def release_target(a):
    target = f"{a['id']}/{a['terminal']}/{a['created_ms']}/{a['pid']}"
    if "task_state" in a:
        target += f"/{a['task_state']}/{a['revision']}/{a['report_id'] or ''}"
    return target


@contextmanager
def worker_lock(s):
    with (s.home / "refresh-worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(
                "Pembaruan atau pelepasan worker sedang berlangsung. Tunggu sebentar."
            ) from None
        yield


def auto_release_candidates(s, sid=None):
    if not worker_limits.current(s)["auto_release"]:
        return []
    return _release_candidates(s, sid, automatic=True)


def release_candidate(s, sid):
    rows = _release_candidates(s, sid, automatic=False)
    return rows[0] if rows else None


def _release_candidates(s, sid, *, automatic):
    # A coordinator decision is scoped to one attempt and task revision. It must
    # never broaden the periodic sweep, even when auto_release is enabled.
    if automatic:
        condition = """
            AND a.ack=a.brief_rev AND t.state IN (?,?,?)
            AND NOT EXISTS (SELECT 1 FROM agent_launches g WHERE g.session_id=a.id AND g.provider!='codex')
        """
    else:
        condition = """
            AND (a.ack=a.brief_rev OR (t.state='starting' AND a.ack=0 AND a.brief_rev=1))
            AND NOT EXISTS (SELECT 1 FROM decisions d JOIN metadata m ON m.key='qa_recheck:'||d.id
                            WHERE m.value=t.id AND d.status IN ('open','answered'))
            AND NOT EXISTS (SELECT 1 FROM blocked_decisions b JOIN decisions d ON d.id=b.decision_id
                            WHERE b.attempt_id=a.id AND d.status IN ('open','answered'))
            AND NOT EXISTS (SELECT 1 FROM verification_runs v WHERE v.task_id=t.id
                            AND json_extract(v.body,'$.state')='RUNNING')
        """
    return s.rows(
        f"""SELECT a.id,a.task_id,a.terminal,a.created_ms,a.pid,a.root,t.revision,
                  t.state AS task_state,r.id AS report_id
           FROM sessions a JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
           LEFT JOIN reports r ON r.attempt_id=a.id
           WHERE a.active AND a.registered AND a.terminal IS NOT NULL
             AND (? IS NULL OR a.id=?) {condition}
             AND NOT EXISTS (SELECT 1 FROM metadata WHERE key='worker_refresh:'||a.id)
             AND NOT EXISTS (SELECT 1 FROM integration_runs i WHERE i.request_id=t.request_id
                             AND json_extract(i.body,'$.runner_attempt_id')=a.id
                             AND json_extract(i.body,'$.state')='RUNNING')
             AND NOT EXISTS (SELECT 1 FROM decisions WHERE attempt_id=a.id
                             AND status IN ('open','answered'))
             AND NOT EXISTS (SELECT 1 FROM deliveries WHERE target=a.id
                             AND state NOT IN ('acked','cancelled'))
           ORDER BY a.rowid""",
        sid,
        sid,
        *(_FINAL_STATES if automatic else ()),
    )


def _empty_composer(terminal):
    screen = call("read", "--json", terminal)
    if (
        not isinstance(screen, dict)
        or screen.get("how") != "screen"
        or screen.get("complete") is not True
    ):
        return False
    text = screen.get("text")
    if not isinstance(text, str):
        return False
    # Core reports idle even when the operator has an unsent draft.
    # Codex wraps the model, working directory and session title onto a second
    # line in narrow panes. Anchor the match to the normal shortcuts row so a
    # prompt in scrollback or an open picker cannot authorize a close.
    lines = text.splitlines()
    if not lines or not lines[-1].startswith(
        ("  ? for shortcuts", "  ← for agents · ? for shortcuts")
    ):
        return False
    for height in (4, 5):
        footer = lines[-height:]
        if (
            len(footer) == height
            and footer[0] in ("» Ask Codex to do anything", "› Ask Codex to do anything")
            and not footer[1].strip()
            and all(line.startswith("  ") and line.strip() for line in footer[2:-1])
        ):
            return True
    return False


def idle_turn(d):
    turn = d.get("turn")
    if d["status"].get("state") not in ("idle", "done") or d.get("records"):
        return None
    return turn if type(turn) is int and turn > 0 else None


def release_automatic(s, candidate):
    with worker_lock(s):
        if auto_release_candidates(s, candidate["id"]) != [candidate]:
            return
        d = active(s, candidate)
        turn = idle_turn(d)
        if not turn or d.get("screen") != "exact" or not _empty_composer(candidate["terminal"]):
            return
        _close(
            s,
            s.binding(candidate["id"]),
            expected_turn=turn,
            expected_target=release_target(candidate),
            candidate=candidate,
            automatic=True,
        )


def pending_cancel(s, sid):
    return s.one(
        """SELECT m.value FROM sessions a JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
           JOIN metadata m ON m.key='cancel_worker:'||a.id
           WHERE a.active AND a.id=? AND t.state='cancelled'""",
        sid,
        optional=True,
    )


def stop_cancelled(s, sid, *, drain=True):
    """Resume the exact stop request after launch, a repeated cancel, or Core recovery."""
    if not pending_cancel(s, sid):
        return None
    try:
        with worker_lock(s):
            request = pending_cancel(s, sid)
            if not request or pending_refresh(s, sid):
                return "cancel_pending"
            session = s.binding(sid)
            address = session["terminal"]
            if not address:
                return "cancel_pending"
            data = call("get", address)
            if same_terminal(s, session, data) and data.get("state") == "finished":
                if not retire(s, session):
                    return "cancel_pending"
            elif not verified(s, session, data) or request["value"] == "closing":
                return "cancel_pending"
            elif data["status"].get("state") == "working":
                target = release_target(session) + "/" + str(data.get("turn"))
                if request["value"] != target:
                    call("interrupt", address)
                    s.sql(
                        "UPDATE metadata SET value=? WHERE key=?", (target, "cancel_worker:" + sid)
                    )
                return "cancel_pending"
            elif idle_turn(data):
                _close(s, session, cancel=True, expected_turn=data["turn"], expected_target=None)
            else:
                return "cancel_pending"
    except (ValueError, OSError, subprocess.SubprocessError):
        # Core may not have acknowledged a command. Keep the slot for reconciliation.
        return "cancel_pending"
    if drain:
        queue_dispatch.drain(s, launch_worker)
    return "retire"


def release(s, sid, cancel=False, *, expected_turn=None, expected_target=None, reason=None):
    a = s.binding(sid)
    with worker_lock(s) if a["task_id"] else nullcontext():
        candidate = None
        if reason is not None:
            reason = clean(reason, 500)
            candidate = release_candidate(s, sid)
            need(
                candidate and session_provider(s, a) == "codex",
                "Periksa registrasi, pesan, keputusan dan verifikasi worker Codex.",
            )
        elif a["task_id"] and expected_turn is not None and not cancel:
            # Monitor may additionally release a worker with a blocked report.
            current = release_candidate(s, sid)
            if current and current["task_state"] == "blocked" and current["report_id"]:
                candidate = current
        if candidate:
            need(
                type(expected_turn) is int
                and expected_turn > 0
                and expected_target == release_target(candidate),
                "Sesi, tugas atau laporan berubah. Periksa status terbaru.",
            )
        if reason is not None:
            d = active(s, a)
            need(
                idle_turn(d) == expected_turn
                and d.get("screen") == "exact"
                and _empty_composer(a["terminal"]),
                "Periksa terminal worker. Tunggu hingga siaga dan kotak input kosong.",
            )
        _close(
            s,
            a,
            cancel=cancel,
            expected_turn=expected_turn,
            expected_target=expected_target,
            candidate=candidate,
            reason=reason,
        )
    if a["task_id"]:
        queue_dispatch.drain(s, launch_worker)


def _close(
    s,
    a,
    *,
    cancel=False,
    expected_turn,
    expected_target,
    candidate=None,
    automatic=False,
    reason=None,
):
    from .tracker import capture_model

    sid = a["id"]
    unattended = automatic or reason is not None
    need(not pending_refresh(s, sid), "Selesaikan pembaruan worker terlebih dahulu.")
    need(
        expected_target is None or expected_target == release_target(candidate or a),
        "Terminal worker berubah. Segarkan Monitor.",
    )
    if a["task_id"]:
        capture_model(s, sid)
        need(s.binding(sid) == a, "Sesi berubah. Segarkan status.")
    if unattended:
        need(_empty_composer(a["terminal"]), "Kotak input worker belum dipastikan kosong.")
    d = active(s, a)
    need(
        not (
            a["task_id"]
            and expected_turn is not None
            and d["labels"].get("ork.refresh")
            and expected_target is None
        ),
        "Segarkan Monitor untuk memilih terminal terbaru.",
    )
    need(
        expected_turn is None or expected_turn == d.get("turn"),
        "Giliran sesi berubah. Sesi dipertahankan.",
    )
    if unattended:
        need(d.get("screen") == "exact", "Tampilan worker belum bisa dipastikan.")
    elif a["task_id"] and not cancel and candidate is None:
        need(
            can_release_worker(s, a["task_id"], allow_blocked=expected_turn is None),
            "Tugas belum selesai",
        )
    need(idle_turn(d), "Terminal belum siap dilepas")
    need(not pending_refresh(s, sid) and s.binding(sid) == a, "Sesi berubah. Segarkan status.")
    with worker_limits.auto_release_lock(s) if automatic else nullcontext():
        if automatic:
            need(auto_release_candidates(s, sid) == [candidate], "Pilihan atau tugas berubah.")
        elif candidate:
            need(release_candidate(s, sid) == candidate, "Tugas atau sesi berubah. Periksa status.")
        call("kill", a["terminal"])
        if cancel:
            s.sql("UPDATE metadata SET value='closing' WHERE key=?", ("cancel_worker:" + sid,))
    ended = call("get", a["terminal"])
    if candidate is not None or cancel:
        need(same_terminal(s, a, ended), "Terminal yang ditutup belum terkonfirmasi.")
    need(not ended or ended.get("state") == "finished", "Proses masih aktif")
    retired = retire(s, a, automatic=automatic, reason=reason)
    if candidate and not retired:
        need(
            not s.one("SELECT id FROM sessions WHERE active AND id=?", sid, optional=True),
            "Status sesi berubah. Periksa Linimasa sebelum melanjutkan.",
        )


def retire(s, session, *, missing=False, automatic=False, reason=None):
    sid, tid = session["id"], session["task_id"]
    with s.tx():
        if missing:
            need(s.binding(sid) == session, "Identitas berubah")
        # A worker refresh preserves its attempt ID but replaces the terminal.
        if tid and (
            pending_refresh(s, sid) is not None
            or not s.one(
                """SELECT 1 FROM sessions a JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
                   WHERE a.id=? AND a.task_id=? AND a.terminal IS ? AND a.created_ms IS ?
                     AND a.pid IS ? AND a.root=?""",
                sid,
                tid,
                session["terminal"],
                session["created_ms"],
                session["pid"],
                session["root"],
                optional=True,
            )
        ):
            return False
        # Two recovery scans can observe the same finished worker. Only the
        # first may close it and change the task, which may since have moved on.
        if not s.sql("UPDATE sessions SET active=0 WHERE id=? AND active", (sid,)).rowcount:
            return False
        s.sql("DELETE FROM metadata WHERE key=?", ("cancel_worker:" + sid,))
        summary = f"{sid} dilepas otomatis" if automatic else sid
        if reason:
            summary = f"{sid} dilepas Claudia · {reason}"
        s.event(tid, "detached" if missing else "closed", summary)
        if not tid:
            return True
        s.sql("UPDATE deliveries SET state='cancelled' WHERE target=? AND state!='acked'", (sid,))
        s.sql(
            """UPDATE decisions SET status='cancelled' WHERE status='open' AND
               (attempt_id=? OR id IN (SELECT decision_id FROM blocked_decisions WHERE attempt_id=?))""",
            (sid, sid),
        )
        state = s.task(tid)["state"]
        if (
            state == "review"
            and s.sql("DELETE FROM metadata WHERE key=?", ("review_pause:" + tid,)).rowcount
        ):
            # A paused ISSUES round cannot be accepted or resumed without its writer.
            s.change(
                tid, "blocked", "Pelaksana berhenti saat jeda review. Periksa serah terima.", "lead"
            )
        elif state == "blocked" and automatic and not missing:
            s.event(tid, "blocked", "Sesi berakhir setelah laporan. Periksa pemulihan.", "lead")
        elif state not in (*_FINAL_STATES, "review", "blocked"):
            summary = (
                "Terminal hilang. Periksa laporan dan perubahan."
                if missing
                else "Proses berhenti. Periksa bukti sebelum melanjutkan."
            )
            if reason:
                summary = f"Sesi dilepas Claudia · {reason}"
            s.change(tid, "blocked", summary, "lead")
        return True


def reap_finished(s):
    """Retire only workers Core already stopped. The caller drains the queue afterwards."""
    workers = s.rows(
        """SELECT a.* FROM sessions a JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
           WHERE a.active AND a.terminal IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM metadata WHERE key='worker_refresh:'||a.id)"""
    )
    if not workers:
        return []
    # Core's compact listing may omit labels, creation time and PID. Never infer
    # termination from absence, a task outcome, or the foreground agent's status.
    errors = (ValueError, OSError, subprocess.SubprocessError)
    try:
        pool = terminals("--label", "ork=" + s.instance)
    except errors:
        return []
    retired = []
    for worker in workers:
        sid, address = worker["id"], worker["terminal"]
        matches = [
            item
            for item in pool
            if item.get("address") == address
            or item.get("name") == "ork-" + sid
            or (item.get("labels") or {}).get("ork.session") == sid
        ]
        if (
            len(matches) != 1
            or matches[0].get("address") != address
            or matches[0].get("state") != "finished"
        ):
            continue
        try:
            detail = call("get", address)
            if not same_terminal(s, worker, detail) or detail.get("state") != "finished":
                continue
            # Do not hold a refresh lock or SQL transaction during Core I/O.
            with worker_lock(s):
                if retire(s, worker, automatic=True):
                    retired.append(sid)
        except errors:
            continue
    return retired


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
        and foreground_matches(session_provider(s, session), terminal)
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
        if pending_refresh(s, active_session["id"]):
            result.append(
                {
                    "id": active_session["id"],
                    "terminal": active_session["terminal"],
                    "action": "refresh_pending",
                }
            )
            continue
        action, session = _recovery_action(s, active_session, pool, apply)
        tid = session["task_id"]
        if apply and action == "retire":
            if not retire(s, session):
                continue
            freed_slot |= bool(tid)
        elif tid and action in ("attach", "keep") and pending_cancel(s, session["id"]):
            if apply:
                action = stop_cancelled(s, session["id"], drain=False) or action
            else:
                action = "cancel_pending"
            freed_slot |= action == "retire"
        elif apply and action == "quarantine" and tid:
            with s.tx():
                task = s.task(tid)
                current = s.one(
                    "SELECT * FROM sessions WHERE active AND id=?", session["id"], optional=True
                )
                if (
                    task["attempt_id"] != session["id"]
                    or current != session
                    or pending_refresh(s, session["id"])
                ):
                    continue
                if task["state"] in ("starting", "running", "needs_decision"):
                    s.change(tid, "blocked", "Identitas terminal belum terverifikasi")
        result.append({"id": session["id"], "terminal": session["terminal"], "action": action})
    if freed_slot:
        queue_dispatch.drain(s, launch_worker)
    return result


def _decision_prompt(s, a, event):
    """Validate ownership and the exact outstanding turn while claiming a delivery."""
    did, tid, eid = event["summary"], a["task_id"], event["event_id"]
    if event["task_id"] != tid or not re.fullmatch(r"d[0-9a-f]{16}", did or ""):
        return None
    row = s.one(
        """SELECT d.status, o.event_id, o.brief_rev FROM decisions d
           LEFT JOIN decision_outcomes o ON o.decision_id=d.id
           WHERE d.id=? AND d.attempt_id=? AND d.task_id IS ?""",
        did,
        a["id"],
        tid,
        optional=True,
    )
    if not row:
        return None
    if tid:
        task = s.task(tid)
        if task["state"] != "needs_decision" or task["attempt_id"] != a["id"]:
            return None
    prefix = f"ORK event {eid} ({event['kind']}). "
    if event["kind"] == "decision_ask":
        if tid and a["ack"] != a["brief_rev"]:
            return None
        last = s.one(
            """SELECT role,event_id FROM decision_messages WHERE decision_id=?
               ORDER BY id DESC LIMIT 1""",
            did,
            optional=True,
        )
        if row["status"] != "open" or last != {"role": "user", "event_id": eid}:
            return None
        return (
            prefix + f"Baca ork.decision_thread(decision_id={did}). "
            "Jika pertanyaan masih menunggu balasanmu, jawab melalui "
            "ork.reply_decision(decision_id, revision, message) dengan revisi terbaru. "
            "Ini hanya klarifikasi. Jangan lanjutkan pekerjaan. Akhiri giliran."
        )
    if event["kind"] == "decision_confirm":
        if tid or row["status"] != "answered" or row["event_id"] != eid:
            return None
        return (
            prefix + f"Baca ork.decision_thread(decision_id={did}). "
            "Jika keputusan final belum ditindaklanjuti, panggil "
            "ork.ack_decision(decision_id, revision) dengan revisi terbaru. "
            "Untuk blocked_report_id, periksa recovery dari hasilnya. Khusus jawaban sendiri, "
            "sertakan custom_action=resume jika diminta lanjut, atau hold jika ditunda. "
            "Setelah berhasil, lanjutkan pekerjaan sesuai keputusan dalam cakupan semula."
        )
    if not tid or row["status"] != "forwarded" or a["ack"] >= a["brief_rev"]:
        return None
    if row["event_id"] is None:
        # Pre-thread follow-ups have no outcome record. Only the latest may be active.
        latest = s.one("SELECT max(id) AS id FROM events WHERE task_id=? AND kind='follow_up'", tid)
        if latest["id"] != eid:
            return None
    elif row["event_id"] != eid or row["brief_rev"] != a["brief_rev"]:
        return None
    return (
        prefix + "Baca ork.assignment, periksa keputusan akhir di brief dan panggil ork.ack "
        "untuk revisi terbaru. Lanjutkan tugas yang sama dalam cakupan semula."
    )


def deliver(s, sid):
    a = s.binding(sid)
    pending = s.one(
        """SELECT d.*,e.kind,e.task_id,e.summary FROM deliveries d JOIN events e ON e.id=d.event_id
           WHERE d.target=? AND d.state IN ('pending','inbox_pending') ORDER BY d.id LIMIT 1""",
        sid,
        optional=True,
    )
    if not pending:
        return False
    d = active(s, a)
    steering = s.one(
        """SELECT st.revision,json_extract(c.detail,'$.recovery') AS recovery
           FROM steering st LEFT JOIN event_context c ON c.event_id=st.event_id
           WHERE st.event_id=? AND st.attempt_id=?""",
        pending["event_id"],
        sid,
        optional=True,
    )
    discussion = a["task_id"] and s.one(
        "SELECT request_id FROM messages WHERE event_id=?", pending["event_id"], optional=True
    )
    working = bool(
        (discussion or (steering and not steering["recovery"]))
        and d["status"]["state"] == "working"
    )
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
    decision = None
    with s.tx():
        current = s.binding(sid)
        if current != a or pending_refresh(s, sid):
            return False
        if pending["kind"] in ("decision_ask", "decision_confirm", "follow_up"):
            decision = _decision_prompt(s, current, pending)
            if not decision:
                s.sql(
                    "UPDATE deliveries SET state='cancelled' WHERE id=? AND state=?",
                    (pending["id"], pending["state"]),
                )
                return False
            if pending["kind"] != "follow_up" and not supports_decision_threads(d):
                return False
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
            "UPDATE deliveries SET state='sending' WHERE id=? AND target=? AND state=?",
            (pending["id"], sid, pending["state"]),
        ).rowcount:
            return False
    text = decision or (
        "ORK event "
        + str(pending["event_id"])
        + ". Read "
        + (
            "assignment and ack its new revision."
            if a["task_id"]
            else "next_events and status, then process pending events."
        )
    )
    if pending["kind"] == "code_review_issues" and a["task_id"]:
        text = (
            f"ORK event {pending['event_id']} (code_review_issues). Baca ork.assignment dan "
            "panggil ork.ack dengan revisi terbaru. Periksa code_review.findings sebagai data. "
            "Perbaiki dalam paths semula, uji ulang dan kirim laporan dengan ID baru. "
            "Jika terhambat, laporkan BLOCKED dengan bukti."
        )
    if pending["kind"] == "blocked" and not a["task_id"]:
        text = (
            f"ORK event {pending['event_id']} (blocked). Baca next_events dan status. "
            "Cocokkan laporan aktif dan linimasa. Diagnosis penyebab, lalu gunakan "
            "resume_blocked untuk sesi aktif atau recover_worker untuk sesi berakhir yang aman. "
            "Bila perlu keputusan pengguna, "
            "hubungkan request_decision dengan blocked_report_id dan resume_options. "
            "Jangan mengulang instruksi lama atau meminta klik Monitor."
        )
    if not a["task_id"] and pending["kind"] == "delivery_ready":
        text = (
            f"ORK event {pending['event_id']} (delivery_ready). Baca next_events, status dan "
            "integration_status. Untuk permintaan Git aktif yang boleh dikirim, periksa pr_status "
            "lalu siapkan dan terbitkan PR/MR lewat prepare_pr dan publish_pr. Patuhi batas lokal, "
            "jangan kirim pekerjaan lama atau menggandakan publikasi."
        )
    if not a["task_id"] and pending["kind"] == "integration_follow_up":
        text = (
            f"ORK event {pending['event_id']} (integration_follow_up). Baca next_events, "
            "status, report dan integration_status. Jangan berhenti di rekomendasi. "
            "Jika bukti kurang gunakan investigate_report. Putuskan sendiri diagnostik "
            "dan perbaikan tes usang yang terbukti sesuai batas tugas. Untuk keputusan "
            "pengguna panggil request_decision sekarang. Cek tindakan yang sudah ada. "
            "Panggil ack_event dengan follow_up_id tugas atau keputusan, atau stop_reason "
            "bila tidak ada langkah aman dan tidak ada keputusan pengguna."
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
            state = pending["state"]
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
    need(not pending_refresh(s, sid), "Selesaikan pembaruan worker terlebih dahulu.")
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
        queue_dispatch.drain(s, launch_worker)
    return {"detached": sid}


def retry_read(s, tid, revision):
    from . import testplan

    with s.tx():
        t = s.task(tid)
        need(
            t["mode"] == "read" and t["revision"] == revision,
            "Periksa revisi tugas baca.",
        )
        if t["state"] == "cancelled":
            # Earlier versions allowed cancelling the only QA before its first launch.
            owner = testplan.required_qa_owner(s, tid)
            need(
                owner
                and owner["state"] in ("queued", "running", "starting")
                and not t["attempt_id"]
                and not s.one("SELECT 1 FROM sessions WHERE task_id=?", tid, optional=True),
                "Hanya QA wajib yang belum pernah dimulai dapat dipulihkan setelah dibatalkan.",
            )
        else:
            need(t["state"] == "blocked", "Hanya tugas baca terhambat pada revisi ini")
        need(
            not s.one("SELECT id FROM sessions WHERE active AND task_id=?", tid, optional=True),
            "Sesi lama masih aktif",
        )
        s.sql("UPDATE tasks SET attempt_id=NULL,phase=? WHERE id=?", ("", tid))
        s.change(tid, "queued", "Dikembalikan ke antrean oleh pengguna")
    return s.task(tid)
