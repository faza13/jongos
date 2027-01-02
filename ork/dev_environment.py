"""Disposable development checks. Only the operator's catalog supplies commands."""

import errno
import json
import shutil
import socket
import sqlite3
import time
import tomllib
from contextlib import closing
from pathlib import Path

from . import catalog_data, folders, probe_files, qa_server, testplan
from .common import clean, encode, need
from .recurring_checks import _identity

MANIFESTS = {
    "package.json": "node",
    "pnpm-lock.yaml": "pnpm",
    "pyproject.toml": "python3",
    "requirements.txt": "python3",
    "composer.json": "php",
    "go.mod": "go",
    "Cargo.toml": "cargo",
    "Gemfile": "ruby",
    "pom.xml": "java",
}
LOCKS = {
    "package-lock.json",
    "yarn.lock",
    "composer.lock",
    "uv.lock",
    "poetry.lock",
    "Cargo.lock",
    "Gemfile.lock",
    "go.sum",
}


def validate(tool):
    cfg = tool["preflight"]
    need(
        tool["required"] and not (tool.get("integration") or tool.get("simulation")),
        "Preflight hanya untuk tes langsung wajib per tugas.",
    )
    if cfg is False:
        return
    need(
        isinstance(cfg, dict)
        and cfg.keys() <= {"requires", "config", "sqlite", "prepare", "server"},
        "Periksa kolom preflight.",
    )
    files = []
    for key in ("requires", "config"):
        files.extend(catalog_data._strings(cfg.get(key, [])))
    if "sqlite" in cfg:
        files.append(clean(cfg["sqlite"], 500))
    need(len(set(files)) == len(files), "Gunakan nama berkas berbeda untuk setiap pemeriksaan.")
    for name in files:
        path = Path(name)
        need(
            path.parts
            and not path.is_absolute()
            and path.as_posix() == name
            and ".." not in path.parts
            and ".git" not in name.casefold().split("/"),
            "Gunakan berkas relatif tanpa tautan atau metadata Git.",
        )
    need(
        files
        == cfg.get("requires", [])
        + cfg.get("config", [])
        + ([cfg["sqlite"]] if "sqlite" in cfg else []),
        "Hapus spasi di tepi nama berkas.",
    )
    if "prepare" in cfg:
        need(cfg.get("requires") or cfg.get("sqlite"), "Tentukan dependensi atau SQLite uji.")
        clean(" ".join(catalog_data._strings(cfg["prepare"])), 8000)
    if "server" in cfg:
        server = cfg["server"]
        need(
            isinstance(server, dict) and {"argv"} <= server.keys() <= {"argv", "port", "timeout"},
            "Periksa server preflight.",
        )
        clean(" ".join(catalog_data._strings(server["argv"])), 8000)
        port = server.get("port", 1024)
        timeout = server.get("timeout", 10)
        need(
            type(port) is int
            and 1024 <= port <= 65535
            and type(timeout) is int
            and 1 <= timeout <= 30,
            "Gunakan port 1024–65535 dan batas waktu server 1–30 detik.",
        )


def inspect(root):
    files = sorted(name for name in MANIFESTS if (root / name).is_file())
    runtimes = {MANIFESTS[name] for name in files}
    return {"manifests": files, "runtimes": {k: bool(shutil.which(k)) for k in sorted(runtimes)}}


def _configuration(root, name):
    path = root / name
    need(path.is_file(), "Konfigurasi uji tidak tersedia: " + name)
    if path.suffix.lower() in {".json", ".toml"}:
        need(path.stat().st_size <= 1024 * 1024, "Konfigurasi uji melebihi 1 MiB.")
        try:
            parser = json.loads if path.suffix.lower() == ".json" else tomllib.loads
            parser(path.read_text(encoding="utf-8"))
        except (ValueError, RecursionError):
            raise ValueError("Format konfigurasi uji tidak valid: " + name) from None


def _signature(s, root, item, project, manifest, trace):
    cfg = item.get("preflight", {})
    paths = set(MANIFESTS) | LOCKS | set(cfg.get("config", [])) | set(cfg.get("requires", []))
    if "sqlite" in cfg:
        paths.add(cfg["sqlite"])
    runtimes = {}
    trace["programs"] = {}
    for purpose, argv in (
        ("test", item["argv"]),
        ("prepare", cfg.get("prepare")),
        ("server", cfg.get("server", {}).get("argv")),
    ):
        if not argv:
            continue
        paths.update(Path(arg).as_posix() for arg in argv)
        exe = argv[0]
        if "/" in exe and not Path(exe).is_absolute():
            exe = str(root / exe)
        resolved = shutil.which(exe)
        trace["programs"][purpose] = bool(resolved)
        if resolved:
            info = Path(resolved).stat()
            runtimes[purpose] = (argv[0], info.st_size, info.st_mtime_ns)
    return testplan.digest(
        [
            _identity(s, project),
            item["tool_ref"],
            runtimes,
            {name: manifest.get(name) for name in paths},
        ]
    )


def _missing(root, cfg):
    missing = [p for p in cfg.get("requires", []) if not (root / p).is_file()]
    if name := cfg.get("sqlite"):
        path = root / name
        if not path.exists():
            missing.append(name)
        else:
            need(
                path.is_file() and path.stat().st_size >= 100, "SQLite uji kosong atau tidak valid."
            )
            try:
                with closing(
                    sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
                ) as db:
                    need(
                        db.execute("PRAGMA quick_check(1)").fetchone() == ("ok",),
                        "SQLite uji rusak.",
                    )
            except sqlite3.Error:
                raise ValueError(
                    "SQLite uji tidak dapat dibaca. Basis data tidak diperbaiki."
                ) from None
    return missing


def _port(preferred, trace):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
        except OSError as exc:
            if not preferred or exc.errno != errno.EADDRINUSE:
                raise
            trace["actions"].append("port_busy")
            sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def execute(s, root, item, record, *, deadline=None):
    cfg = item.get("preflight")
    if deadline is None and (not item["required"] or item.get("simulation") or cfg is False):
        return probe_files.command(root, item, store=s, run_id=record["run_id"])
    cfg = cfg or {}
    trace = {"actions": [], "attempts": []}
    record["environment"] = trace

    def budget(seconds):
        if deadline is None:
            return seconds
        remaining = int(deadline - time.monotonic())
        need(remaining > 0, "Anggaran waktu pemeriksaan awal habis.")
        return min(remaining, seconds)

    def active():
        budget(1)
        catalog_data.check_ref(s, record["project"], item["tool_ref"])
        task = s.task(record["task_id"])
        session = s.one("SELECT brief_rev,active FROM sessions WHERE id=?", record["attempt_id"])
        need(
            task["state"] in ("running", "review", "done")
            and task["attempt_id"] == record["attempt_id"]
            and session["brief_rev"] == record["revision"]
            and (deadline is None or (session["active"] and task["state"] == "running"))
            and not s.one(
                "SELECT 1 FROM metadata WHERE key=?", "cancel:" + record["run_id"], optional=True
            ),
            "Tugas atau revisi berubah atau tes dibatalkan.",
        )

    def run(command, env=None):
        active()
        return probe_files.command(
            root,
            dict(command, timeout=budget(command.get("timeout", 300))),
            store=s,
            run_id=record["run_id"],
            environment=env,
        )

    active()
    manifest = folders._scan(folders._directory(root), set(), checkout=True)
    key = "dev-hint:" + record["project"] + ":" + item["id"]
    sig = _signature(s, root, item, record["project"], manifest, trace)
    saved = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
    hint = json.loads(saved["value"]) if saved else {}
    matches = hint.get("signature") == sig
    trace.update(
        signature=sig, knowledge="matched" if matches else "invalidated" if saved else "new"
    )
    for name in cfg.get("config", []):
        _configuration(root, name)
    missing = _missing(root, cfg)
    for purpose, available in trace["programs"].items():
        if purpose != "prepare" or missing:
            need(available, "Program " + purpose + " tidak tersedia di lingkungan uji.")
    if missing:
        trace["missing"] = missing
        need(
            cfg.get("prepare"),
            "Dependensi atau SQLite uji belum tersedia dan prepare belum disetujui.",
        )
        trace["actions"].append("prepare")
        setup = run({"argv": cfg["prepare"], "timeout": min(30, item.get("timeout", 300))})
        trace["prepare_state"] = setup["state"]
        need(setup["state"] == "PASS", "Persiapan lokal gagal. Periksa perintah prepare.")
        prepared = folders._scan(folders._directory(root), set(), checkout=True)
        qa_server._check_files(root, manifest)
        need(not _missing(root, cfg), "Dependensi atau SQLite uji tetap tidak tersedia.")
    server = cfg.get("server")
    dynamic = matches and hint.get("dynamic_port", False)
    if not server:
        result = run(item)
    else:
        if dynamic:
            trace["actions"].append("reuse_dynamic_port")
        server_inputs = prepared if missing else manifest
        for attempt in range(2):
            active()
            port = _port(0 if attempt or dynamic else server.get("port", 0), trace)
            origin = f"http://127.0.0.1:{port}"
            plan = {"url": origin + "/", "steps": [{"action": "layout"}], "timeout_ms": 500}
            config = dict(server, timeout=budget(server.get("timeout", 10)))
            build = record["content_hash"]
            with qa_server._server(config, root, origin, build, plan) as child:
                qa_server._check_files(root, server_inputs)
                result = run(item, {"ORK_QA_ORIGIN": origin, "ORK_QA_BUILD": build})
                died = child.poll() is not None
                trace["attempts"].append(
                    {
                        "port": port,
                        "server_exited": died,
                        "state": result["state"],
                        "exit_code": result["exit_code"],
                    }
                )
            qa_server._check_files(root, manifest)
            if not died:
                break
            if (
                attempt
                or result["exit_code"] != 75
                or result["state"] != "FAIL"
                or result["cause"] != "unknown"
            ):
                need(result["state"] != "PASS", "Server berhenti saat tes.")
                break
            qa_server._check_files(root, server_inputs)
            trace["actions"].append("restart_after_exit_75")
    if cfg:
        qa_server._check_files(root, manifest)
    if deadline is not None and result["state"] not in ("TIMEOUT", "CANCELLED"):
        active()
    if result["state"] == "PASS":
        if deadline is None:
            active()
        value = {"signature": sig, "dynamic_port": dynamic or "port_busy" in trace["actions"]}
        s.sql("INSERT OR REPLACE INTO metadata(key,value) VALUES(?,?)", (key, encode(value)))
    return result
