import argparse
import json
import shutil
import sqlite3
import subprocess
import sys

from . import (
    budgets,
    catalog,
    changes,
    cleanup,
    dashboard,
    delivery,
    graph,
    guidance,
    handoff,
    hc,
    inbox,
    integration,
    jobs,
    lab,
    limits,
    maintenance,
    mcp,
    memory,
    models,
    notifications,
    profiles,
    providers,
    qa,
    quality,
    recurring,
    reviews,
    scheduler,
    timeline,
    verify,
    worker_refresh,
    workflow,
)
from .store import Store, clean, need

MODULES = {
    "maintenance": maintenance,
    "refresh-worker": worker_refresh,
    "catalog": catalog,
    "lab": lab,
    "quality": quality,
    "verify": verify,
    "handoff": handoff,
    "notifications": notifications,
    "recurring": recurring,
    "models": models,
    "graph": graph,
    "qa": qa,
    "delivery": delivery,
    "budget": budgets,
    "integration": integration,
    "memory": memory,
    "profile": profiles,
    "timeline": timeline,
    "code-review": reviews,
    "diff": changes,
    "cleanup": cleanup,
    "workflow": workflow,
}


def _cli_version(name):
    path = shutil.which(name)
    if not path:
        return None
    try:
        return subprocess.check_output(
            [path, "--version"],
            text=True,
            timeout=8,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return "Versi tidak terbaca"


def handle(s, a):
    cmd = a.cmd
    if cmd == "limits":
        changes = {k: v for k, v in vars(a).items() if k in limits.DEFAULTS and v is not None}
        if "auto_release" in changes:
            changes["auto_release"] = changes["auto_release"] == "on"
        if not changes:
            return limits.current(s)
    monitor_only = cmd == "monitor" and not getattr(a, "reap_finished", False)
    if cmd == "maintenance" and a.action in (*maintenance.ACTIONS, "status"):
        # These actions check the *verified lead*, including on older MCP sessions.
        return maintenance.handle(s, a)
    if not monitor_only and cmd not in (
        "mcp",
        "doctor",
        "dashboard",
        "explorer",
        "status",
        "metrics",
        "inbox",
    ):
        import os

        terminal = os.getenv("HC_TERMINAL_ID")
        need(
            not terminal
            or not s.one(
                "SELECT id FROM sessions WHERE active AND terminal=?", terminal, optional=True
            ),
            "Gunakan terminal kontrol terpisah",
        )
    if cmd == "monitor":
        from .monitor import sample

        if not monitor_only and hc.reap_finished(s):
            scheduler.drain(s)
        reading = sample(s)
        notifications.poll(s)
        return reading
    if cmd in MODULES:
        return MODULES[cmd].handle(s, a)
    if cmd == "limits":
        return limits.configure(s, changes, expected_version=a.expected_version)
    if cmd == "usage":
        from .tracker import snapshot

        return snapshot(s)
    if cmd == "retry-read":
        return hc.retry_read(s, a.id, a.revision)
    if cmd == "resume-qa":
        from .steering import resume_qa

        return resume_qa(s, a.task_id, a.report_id, a.message_id, a.message)
    if cmd == "forget-missing":
        return hc.forget_missing(s, a.id)
    if cmd == "tools":
        from .feeds import configure, integrations

        if a.action == "list":
            need(a.source is None, "Gunakan ork tools")
            return integrations(s)
        return configure(s, a.source, a.action == "enable")
    if cmd == "sync":
        from .feeds import MINE, SOURCES, enabled, sync_feeds

        if a.mine:
            need(
                not (a.source or a.scope or a.public or a.direct),
                "Gunakan ork sync --mine tanpa opsi lain",
            )
            return sync_feeds(s, SOURCES)
        need(a.source in SOURCES, "Pilih github, gitlab, clickup atau --mine")
        if a.public or a.direct:
            need(enabled(s, a.source), "Sumber dinonaktifkan. Periksa ork tools.")
            need(a.scope and a.scope != MINE, "Gunakan cakupan repo atau list eksplisit")
            need(not a.public or a.source == "gitlab", "--public hanya untuk GitLab")
        else:
            result = sync_feeds(s, [a.source], a.scope or MINE)
            return result["sources"][0]
    if cmd in ("sync", "import", "metrics", "approve-write"):
        from .operations import approve_scope, metrics, sync_items

        if cmd == "metrics":
            return metrics(s)
        if cmd == "approve-write":
            return approve_scope(s, a.id, a.revision, a.base, a.path)
        rows = json.load(sys.stdin) if cmd == "import" else None
        need(
            cmd != "import" or isinstance(rows, list), "Sediakan snapshot lengkap dalam larik JSON"
        )
        return sync_items(s, a.source, a.scope, rows, getattr(a, "public", False))
    if cmd == "mcp":
        return mcp.serve(s, a.sid)
    if cmd == "doctor":
        return {
            "home": str(s.home),
            "core": subprocess.check_output([hc.HC, "--version"], text=True).strip(),
            **{name: _cli_version(name) for name in providers.NAMES},
            "app": shutil.which("herdr-app"),
            "database": s.sql("PRAGMA quick_check").fetchone()[0],
            "pstack": guidance.diagnostics(),
            "playwright_mcp": hc.BROWSERS,
            "version": sys.version.split()[0],
        }
    if cmd == "project":
        if a.action == "list":
            return s.projects()
        if a.action == "info":
            return s.project(a.alias)
        if a.action == "base":
            print(s.project_base(a.alias))
            return None
        if a.action == "remove":
            return s.remove_project(a.alias)
        return s.register(a.alias, a.root, no_git=a.no_git)
    if cmd == "start":
        from .startup import start

        return start(
            s, a.cwd, clean(a.brief) if a.brief else "", refresh=a.refresh, target=a.refresh_target
        )
    if cmd == "explorer":
        return dashboard.explorer(s)
    if cmd in ("dashboard", "status"):
        target = notifications.target(s) if cmd == "dashboard" else None
        detail = target["task_id"] if target else getattr(a, "detail", None)
        data = dashboard.status(s, True, detail=detail)
        if cmd == "dashboard":
            data["notification_target"] = target
            data["notifications"] = notifications.status(s)
            data["recurring"] = recurring.schedules(s)
            data["notify_dir"] = str(s.notify)
            if getattr(a, "timeline", None):
                data["timeline"] = timeline.read(s, a.timeline, latest=a.timeline_limit)
        return data
    if cmd == "idea":
        return dashboard.idea(s, a.text)
    if cmd == "inbox":
        return dashboard.decisions(s)
    if cmd == "ask":
        return inbox.notify(s, inbox.ask(s, a.id, a.revision, a.message))
    if cmd == "answer":
        return inbox.notify(
            s, jobs.answer(s, a.id, a.revision, a.option, text=getattr(a, "text", None))
        )
    if cmd == "recover":
        return hc.recover(s, a.apply)
    if cmd == "release":
        turn = getattr(a, "expected_turn", None)
        target = getattr(a, "expected_target", None)
        if turn is not None or target is not None:
            need(s.binding(a.id)["task_id"], "Pilih sesi worker.")
        hc.release(s, a.id, expected_turn=turn, expected_target=target)
        return {"closed": a.id}
    if cmd == "queue":
        mode = a.mode or ("write" if a.path else "read")
        return s.create(
            a.request,
            a.project,
            a.slice,
            a.brief,
            mode,
            depends_on=a.depends_on,
            job=a.job,
            paths=a.path,
            profile=a.profile,
            scenarios=a.scenario,
            plan_hash=a.plan_hash,
            qa_for=a.qa_for,
        )
    if cmd == "schedule":
        return scheduler.schedule(s, a.id, a.revision, a.priority, a.pause)
    if cmd == "run-queue":
        return {"started": scheduler.drain(s)}
    if cmd == "dispatch":
        return hc.dispatch(s, a.id, a.revision, paths=a.path)
    if cmd == "confirm-integration":
        return jobs.confirm_integration(s, a.request, a.checks, a.revision, run_id=a.run_id)
    if cmd == "review":
        return jobs.review(s, a.id, a.report, a.verdict)
    if cmd == "review-dependency":
        return jobs.review_dependency(s, a.id, a.report, a.verdict)
    if cmd == "follow-up":
        return jobs.follow_up(s, a.id, a.attempt, a.decision)
    if cmd == "cancel":
        t = s.task(a.id)
        with s.tx():
            need(
                not t["attempt_id"] or not hc.pending_refresh(s, t["attempt_id"]),
                "Selesaikan pembaruan worker terlebih dahulu.",
            )
            need(
                s.task(a.id)["revision"] == a.revision
                and t["state"] not in ("done", "cancelled", "failed"),
                "Revisi usang atau tugas selesai",
            )
            s.change(a.id, "cancelled", "Dibatalkan oleh pengguna")
            s.sql(
                "UPDATE decisions SET status='cancelled' WHERE task_id=? AND status='open'", (a.id,)
            )
            s.sql("UPDATE deliveries SET state='cancelled' WHERE target=?", (t["attempt_id"],))
        if t["attempt_id"] and s.one(
            "SELECT id FROM sessions WHERE id=? AND active", t["attempt_id"], optional=True
        ):
            session = s.binding(t["attempt_id"])
            info = hc.active(s, session)
            if info["status"]["state"] == "working":
                hc.call("interrupt", session["terminal"])
            elif info["status"]["state"] in ("idle", "done"):
                hc.release(s, session["id"], True)
        return s.task(a.id)
    raise ValueError("Perintah tidak dikenal")


def main():
    parser = argparse.ArgumentParser(prog="ork", description="Koordinator agen untuk Herdr")
    parser.add_argument("--home")
    commands = parser.add_subparsers(dest="cmd", required=True)

    def add(name, *fields):
        p = commands.add_parser(name)
        for field in fields:
            p.add_argument(field, type=int if field == "revision" else str)
        return p

    for module in MODULES.values():
        module.add_commands(commands)
    add("doctor")
    p = add("limits")
    p.description = "Lihat atau ubah kapasitas worker dan ambang peringatan di lokasi data Ork ini."
    p.add_argument("--max-workers", type=int, help=f"Sesi worker aktif (1–{limits.MAX_WORKERS})")
    p.add_argument("--disk-percent", type=int, help="Persentase disk terpakai (1–100)")
    p.add_argument("--cpu-percent", type=int, help="Persentase beban CPU (1–100)")
    p.add_argument(
        "--auto-release",
        choices=("on", "off"),
        help="Lepas otomatis worker siaga untuk tugas done, failed atau cancelled (bawaan off)",
    )
    p.add_argument("--expected-version", type=int, help=argparse.SUPPRESS)
    add("monitor").add_argument(
        "--reap-finished",
        action="store_true",
        help="Bebaskan slot worker yang sudah berhenti di Core",
    )
    add("usage")
    for cmd in ("dashboard", "explorer", "status", "inbox"):
        p = add(cmd)
        p.add_argument("--json", action="store_true")
        if cmd == "dashboard":
            p.add_argument("--detail")
            p.add_argument("--timeline")
            p.add_argument("--timeline-limit", type=int, default=40)
    add("mcp", "sid")
    projects = add("project").add_subparsers(dest="action", required=True)
    projects.add_parser("list")
    for action in ("info", "remove", "base"):
        projects.add_parser(action).add_argument("alias")
    p = projects.add_parser("add")
    p.add_argument("alias")
    p.add_argument("root")
    p.add_argument(
        "--no-git", action="store_true", help="Daftarkan folder biasa tanpa membuat repo Git"
    )
    p.add_argument("--mode", choices=["write"], help=argparse.SUPPRESS)
    p = add("start")
    p.description = (
        "Fokus ke Claudia atau mulai sesi baru. Claudia dan setiap worker baru memakai "
        "Full Access sesuai CLI provider."
    )
    p.add_argument("--cwd", help="Override workspace untuk koordinator baru")
    p.add_argument("--refresh-target", help=argparse.SUPPRESS)
    p.add_argument(
        "--refresh",
        action="store_true",
        help="Perbarui sesi Claudia lama saat idle dan lanjutkan percakapan yang tersimpan. Simpan draf lebih dahulu.",
    )
    p.add_argument("brief", nargs="?", default="")
    add("idea", "text")
    p = add("resume-qa", "task_id", "report_id", "message_id", "message")
    p.description = "Lanjutkan laporan BLOCKED pada sesi QA yang sama dari terminal kontrol."
    add("ask", "id", "revision", "message").description = "Tanya lagi tanpa memutuskan."
    p = add("answer", "id", "revision")
    p.description = "Konfirmasikan satu pilihan atau jawaban sendiri dan lanjutkan pekerjaan."
    p.add_argument("option", nargs="?")
    p.add_argument("--text", help="Jawaban sendiri sebagai pengganti ID opsi")
    group = add("recover").add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true")
    group.add_argument("--preview", action="store_true")
    p = add("release", "id")
    p.add_argument("--expected-turn", type=int)
    p.add_argument("--expected-target", help=argparse.SUPPRESS)
    add("retry-read", "id", "revision")
    add("forget-missing", "id").add_argument(
        "--confirmed-stopped", action="store_true", required=True
    )
    p = add("queue", "request", "project", "slice", "brief")
    p.add_argument("--mode", choices=["read", "write"])
    p.add_argument(
        "--path",
        action="append",
        help="File relatif untuk izin tulis otomatis. Ulangi untuk setiap file.",
    )
    p.add_argument("--profile", help="Nama dan revisi dari ork profile list, misalnya go@1")
    p.add_argument(
        "--scenario", action="append", help="Pilih ID opsional. Syarat wajib tetap dipakai."
    )
    p.add_argument("--plan-hash", help="Sidik jari dari ork verify preview")
    p.add_argument("--qa-for", help="ID tugas penulis untuk QA terpisah")
    p.add_argument("--job", help="Kode pekerjaan worker, misalnya FE, BE, QA, DOCS")
    p.add_argument("--depends-on", action="append", help="ID tugas prasyarat. Bisa diulang.")
    p = add("schedule", "id", "revision")
    p.description = "Jalankan otomatis saat tugas siap dan ada slot, atau atur ulang prioritas."
    options = p.add_mutually_exclusive_group()
    options.add_argument("--priority", type=int, help="0–100, angka besar lebih dulu. Bawaan 50.")
    options.add_argument("--pause", action="store_true", help="Kembalikan ke antrean manual.")
    add("run-queue").description = "Coba jalankan semua tugas terjadwal yang sudah siap."
    add("dispatch", "id", "revision").add_argument(
        "--path", action="append", help="Lengkapi daftar file tugas lama yang belum punya cakupan."
    )
    p = add("confirm-integration", "request")
    p.add_argument("checks", nargs="?")
    p.add_argument("--run-id")
    p.add_argument("--revision", type=int)
    add("review", "id", "report", "verdict")
    add(
        "review-dependency", "id", "report", "verdict"
    ).description = (
        "Izinkan hasil tulis yang sudah diperiksa sebagai rujukan untuk tugas berikutnya."
    )
    add("follow-up", "id", "attempt", "decision")
    add("cancel", "id", "revision")
    from .codex_apps import PROVIDERS

    p = add("tools")
    p.add_argument("action", nargs="?", choices=["list", "enable", "disable"], default="list")
    p.add_argument("source", nargs="?", choices=tuple(PROVIDERS))
    p = add("sync")
    p.add_argument("source", nargs="?", choices=tuple(PROVIDERS))
    p.add_argument("scope", nargs="?", help="grup/proyek, pemilik/repo atau ID list. Default @me")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--mine", action="store_true", help="Semua permintaan review dan tugas saya")
    mode.add_argument("--public", action="store_true", help="Baca repo publik GitLab secara anonim")
    mode.add_argument(
        "--direct",
        action="store_true",
        help="Gunakan gh, glab atau CLICKUP_TOKEN untuk cakupan eksplisit",
    )
    add("import", "source", "scope")
    add("metrics")
    p = add("approve-write", "id", "revision")
    p.add_argument("--base", required=True)
    p.add_argument("--path", action="append", required=True)
    args = parser.parse_args()
    try:
        store = Store(args.home)
        try:
            value = handle(store, args)
            if value is not None:
                print(json.dumps(value, ensure_ascii=False))
                if (
                    args.cmd == "integration"
                    and args.action in ("run", "retest")
                    and value["state"] != "PASS"
                ):
                    sys.exit(2)
                if args.cmd == "lab" and value.get("state") in (
                    "BLOCKED",
                    "REPRODUCED",
                    "REGRESSION",
                    "INCONCLUSIVE",
                    "ERROR",
                    "FAIL",
                    "STALE",
                    "CANCELLED",
                ):
                    sys.exit(2)
                if (
                    args.cmd == "verify"
                    and args.action in ("run", "manual")
                    and value["state"] != "PASS"
                ):
                    sys.exit(2)
                if args.cmd == "qa" and value["state"] != "PASS":
                    sys.exit(2)
                if args.cmd == "sync" and value.get("complete") is False:
                    sys.exit(2)
        finally:
            store.close()
    except (OSError, sqlite3.Error, RuntimeError, ValueError, subprocess.SubprocessError) as e:
        print(
            "ork:",
            type(e).__name__ if isinstance(e, subprocess.SubprocessError) else str(e),
            file=sys.stderr,
        )
        sys.exit(1)
