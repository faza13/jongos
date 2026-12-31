"""Start or focus one verified coordinator per Ork home."""

import fcntl
import json
import shutil
import subprocess
import time
from pathlib import Path

from . import hc, models, providers
from .common import need


def workspace(s, override):
    if override is not None:
        folder = Path(override).expanduser().resolve(strict=True)
        need(folder.is_dir(), "Gunakan direktori untuk --cwd")
        return folder
    path = s.home / "workspace"
    path.mkdir(mode=0o700, exist_ok=True)
    need(not path.is_symlink() and path.is_dir(), "Periksa direktori workspace Ork")
    return path


def _app_status(app):
    p = subprocess.run([app, "status"], check=False, capture_output=True, timeout=5, text=True)
    if p.returncode:
        need("no Herdr window" in p.stderr, "Status Herdr tidak tersedia")
        return None
    return json.loads(p.stdout)


def _action(app, *args):
    p = subprocess.run([app, "do", *args], check=False, capture_output=True, timeout=10)
    need(p.returncode == 0, f"Herdr gagal menjalankan {args[0]}. Periksa jendela Herdr.")


def _wait(app, key, value, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        state = _app_status(app)
        if state is not None and (not key or state.get(key) == value):
            return state
        time.sleep(0.2)
    raise ValueError(f"Herdr belum siap ({value}). Jalankan ork start lagi.")


def prepare(folder):
    need(shutil.which(hc.HC), "Herdr Core tidak ditemukan")
    subprocess.run([hc.HC, "--version"], cwd=folder, check=True, capture_output=True, timeout=10)
    app = shutil.which("herdr-app")
    need(app, "Herdr App tidak ditemukan")
    state = _app_status(app)
    if state is None:
        subprocess.Popen(
            [app],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        state = _wait(app, None, "jendela", 25)
    if state.get("layout") != "ork-codex":
        _action(app, "layout.switch", "--name", "ork-codex")
        _wait(app, "layout", "ork-codex", 8)
    return app


def _existing(s):
    a = s.lead()
    if not a:
        return None
    # Only reconcile the coordinator. In particular, leave blocked workers alone.
    pool = hc.terminals("--label", "ork=" + s.instance)
    matches = [
        d
        for d in pool
        if d.get("address") == a["terminal"]
        or d.get("name") == "ork-" + a["id"]
        or (d.get("labels") or {}).get("ork.session") == a["id"]
    ]
    warning = "Koordinator dikarantina. Periksa ork recover --preview sebelum melanjutkan."
    need(len(matches) == 1, warning)
    data = hc.call("get", matches[0]["address"])
    need(hc.owned(s, a, data), warning)
    if not a["terminal"]:
        a = hc.attach(s, a, data)
    need(hc.same_terminal(s, a, data), warning)
    if data["state"] == "finished":
        hc.retire(s, a)
        return None
    return a


def _focus(s, a, app):
    provider = hc.session_provider(s, a)
    deadline = time.monotonic() + 12
    while True:
        data = hc.call("get", a["terminal"])
        need(
            hc.same_terminal(s, a, data) and data["state"] == "live",
            "Terminal berubah atau berhenti. Periksa ork recover --preview.",
        )
        fg = data.get("foreground") or {}
        need(
            (fg.get("name") is None or hc.foreground_matches(provider, data))
            and fg.get("pid") in (None, a["pid"]),
            "Proses koordinator berubah. Terminal dikarantina.",
        )
        if hc.verified(s, a, data):
            break
        need(
            not a["registered"] and time.monotonic() < deadline,
            f"{provider} belum terverifikasi di {a['terminal']}. Periksa dialog lalu jalankan ork start lagi.",
        )
        time.sleep(0.25)
    _action(app, "agent.focus", "--terminal", a["terminal"])
    _wait(app, "agent", a["terminal"], 8)
    return hc.active(s, a)


def start(s, override=None, brief="", *, refresh=False, target=None):
    folder = workspace(s, override)
    with (s.home / "start.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        app = prepare(folder)
        previous = _existing(s)
        resumed = resume_from = None
        live = hc.active(s, previous) if previous and refresh else None
        turn = live.get("turn") if live else None
        if target is not None:
            need(
                live and turn and target == f"{previous['id']}/{turn}",
                "Sesi atau giliran Claudia berubah. Segarkan Board.",
            )
        if live and hc.session_current(s, previous, live) is False:
            need(turn, "Claudia belum siap. Sesi dipertahankan.")
            need(
                override is None or str(folder) == previous["root"],
                "Jangan pindahkan workspace saat memperbarui sesi.",
            )
            folder = Path(previous["root"])
            # Verify everything needed to relaunch before ending the stale process.
            resume_from = previous["id"]
            providers.codex_options(models.resume_config(s, resume_from))
            hc.flags(s, previous)
            hc.role_prompt("coordinator")
            hc.require_current_source(previous)
            resumed = hc.saved_thread(s, previous)
            # Keep the original conversation recoverable even if Core stops the
            # process but its response never reaches us.
            s.sql(
                "INSERT OR REPLACE INTO metadata VALUES('resume_pending',?)",
                (json.dumps([str(folder), resumed, resume_from]),),
            )
            hc.release(s, previous["id"], expected_turn=turn)
            previous = None
        elif not previous:
            pending = s.one("SELECT value FROM metadata WHERE key='resume_pending'", optional=True)
            if pending:
                root, resumed, *saved = json.loads(pending["value"])
                resume_from = saved[0] if saved else None
                need(override is None or str(folder) == root, "Lanjutkan dulu dengan ork start.")
                folder = workspace(s, root)
        a = previous or hc.start(s, folder, brief, resume=resumed, resume_from=resume_from)
        terminal = _focus(s, a, app)
        current = hc.session_current(s, s.binding(a["id"]), terminal)
        if current is not False:
            s.sql("DELETE FROM metadata WHERE key='resume_pending'")
        result = {key: a[key] for key in ("id", "terminal", "root", "display_name")}
        result["action"] = "refreshed" if resumed else ("focused" if previous else "started")
        result["runtime_current"] = current
        result["launch_access"] = hc.launch_access(terminal)
        config = models.saved(s, a["id"])
        result.update(
            provider=config["provider"], requested=config["model"], effort=config["effort"]
        )
        notices = []
        if current is None:
            notices.append("Menunggu registrasi MCP. Periksa kembali melalui ork status.")
        elif not current and config["provider"] != "codex":
            notices.append(
                "Sesi lama. Setelah Claudia siaga, simpan draf, akhiri sesi lalu jalankan ork start."
            )
        elif not current:
            notices.append(
                "Claudia memakai sesi lama. Perbarui untuk meminta revisi saat ditinjau, "
                "memuat konteks keputusan Inbox, melanjutkan pekerjaan setelah konfirmasi, "
                "verifikasi tugas, pengiriman PR/MR, pelepasan otomatis worker, perawatan Ork, "
                "katalog proyek, pemilihan provider dan panduan PStack terbaru. "
                "Simpan draf dan jalankan ork start --refresh saat idle untuk melanjutkan percakapan, "
                "atau /exit lalu ork start untuk sesi baru."
            )
        if previous and (brief or str(folder) != a["root"]):
            notices.append(
                "Sesi aktif dipertahankan di folder asalnya. Workspace baru atau --cwd berlaku "
                "setelah sesi ini berakhir. Ketik permintaan di tab koordinator."
            )
        if notices:
            result["notice"] = " ".join(notices)
        return result
