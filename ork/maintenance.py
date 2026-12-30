"""Operator-granted maintenance of this Ork installation by its verified coordinator."""

import fcntl
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import diff_files, diff_publish, hc, limits, scheduler
from .common import encode, need, uid
from .maintenance_checks import run_checks

_GRANT = "maintenance:grant"
_DRAFT = "maintenance:draft"
ACTIONS = ("diagnose", "repair", "prepare", "install")


def add_commands(commands):
    parser = commands.add_parser("maintenance", help="Izin perawatan Ork untuk Claudia")
    parser.add_argument("action", choices=("status", "enable", "disable", *ACTIONS))


def _installed(s):
    home = Path.home()
    if s.home != (home / ".local/share/ork").resolve():
        return False
    launcher = home / ".local/bin/ork"
    record = s.home / "installation.json"
    if launcher.is_symlink() or not launcher.is_file() or not record.is_file():
        return False
    try:
        script = launcher.read_bytes()
        installed = json.loads(record.read_text())
    except (ValueError, OSError):
        return False
    command = shlex.join([sys.executable, "-I", str(hc.ROOT / "bin/ork.py")])
    return (
        isinstance(installed, dict)
        and installed.get(str(launcher)) == hashlib.sha256(script).hexdigest()
        and script.endswith(f'exec {command} "$@"\n'.encode())
    )


@contextmanager
def _lock(s, name):
    with (s.home / name).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Perawatan Ork masih berlangsung. Coba lagi sebentar.") from None
        yield


def _get(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
    return json.loads(row["value"]) if row else {}


def status(s):
    granted = _get(s, _GRANT).get("source") == str(hc.ROOT)
    return {"enabled": granted and _installed(s), "source": str(hc.ROOT)}


def handle(s, a):
    if a.action == "status":
        return status(s)
    if a.action in ACTIONS:
        # Older MCP processes cannot discover new tools until a safe refresh.
        lead = s.lead()
        need(lead, "Claudia belum aktif.")
        return perform(s, lead["id"], a.action)
    need(a.action in ("enable", "disable"), "Pilihan perawatan tidak dikenal.")
    enabled = a.action == "enable"
    if enabled:
        need(_installed(s), "Aktifkan dari peluncur Ork yang terpasang di lokasi data utama.")
    with _lock(s, "maintenance-publish.lock"), s.tx():
        if enabled and status(s)["enabled"]:
            return status(s)
        s.sql("DELETE FROM metadata WHERE key IN (?,?)", (_GRANT, _DRAFT))
        if enabled:
            grant = {"source": str(hc.ROOT), "id": uid("g")}
            s.sql("INSERT INTO metadata VALUES(?,?)", (_GRANT, encode(grant)))
        s.event(None, "maintenance", "Izin perawatan " + ("diaktifkan" if enabled else "dicabut"))
    return status(s)


def _authorize(s, sid):
    lead = s.lead()
    need(
        lead
        and lead["id"] == sid
        and lead["registered"]
        and lead["terminal"]
        and os.getenv("HC_TERMINAL_ID") == lead["terminal"],
        "Perawatan hanya tersedia untuk Claudia yang terdaftar.",
    )
    hc.active(s, lead)
    grant = _get(s, _GRANT)
    need(
        grant.get("source") == str(hc.ROOT) and _installed(s),
        "Izin perawatan Ork belum aktif untuk instalasi ini.",
    )
    return grant["id"]


def _package(root):
    """Read the exact package, excluding Git metadata, local state and unlisted files."""
    manifest = diff_files._file(root, "SHA256SUMS")
    need(manifest, "SHA256SUMS tidak ditemukan.")
    files = {"SHA256SUMS": manifest}
    for row in manifest.data.decode().splitlines():
        digest, sep, name = row.partition("  ")
        need(
            sep
            and re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", name)
            and not any(part.lower() in (".", "..", ".git") for part in name.split("/"))
            and name not in files,
            "Jalur paket Ork tidak valid.",
        )
        file = diff_files._file(root, name)
        need(file and file.digest() == digest, f"Periksa SHA256SUMS untuk {name}.")
        files[name] = file
    need(
        {"install.py", "bin/ork.py", "docs/riwayat-pengembangan.md"} <= files.keys(),
        "Paket Ork tidak lengkap.",
    )
    return files


def _copy(files, root):
    for name, file in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(file.data)
        path.chmod(file.mode)


def _checkout(s, draft):
    folder = Path(draft["checkout"])
    need(
        folder.parent == s.home and folder.name.startswith("ork-fix-") and not folder.is_symlink(),
        "Salinan tidak valid.",
    )
    return folder


def _prepare(s, sid, grant):
    source = _package(hc.ROOT)
    base = source["SHA256SUMS"].digest()
    previous = _get(s, _DRAFT)
    if (
        previous.get("session") == sid
        and previous.get("base") == base
        and _checkout(s, previous).is_dir()
    ):
        return previous
    folder = Path(tempfile.mkdtemp(dir=s.home, prefix="ork-fix-"))
    _copy(source, folder)
    draft = {"session": sid, "base": base, "checkout": str(folder)}
    with s.tx():
        need(_get(s, _GRANT).get("id") == grant, "Izin berubah.")
        s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (_DRAFT, encode(draft)))
        s.event(None, "maintenance", f"{sid} menyiapkan perbaikan di {folder.name}")
    return draft


def _install(s, sid, grant):
    draft = _get(s, _DRAFT)
    need(draft.get("session") == sid, "Siapkan salinan perbaikan untuk sesi ini.")
    folder = _checkout(s, draft)
    before = _package(hc.ROOT)
    need(before["SHA256SUMS"].digest() == draft["base"], "Sumber berubah. Siapkan ulang.")
    after = _package(folder)
    need(before.keys() <= after.keys(), "Perbaikan tidak boleh menghapus berkas paket.")
    edits = []
    for name, file in after.items():
        original = before.get(name)
        if original == file:
            continue
        need(
            name
            not in {"install.py", "AGENTS.md", "ork/maintenance.py", "ork/maintenance_checks.py"},
            "Perubahan aturan izin atau pemasang membutuhkan operator.",
        )
        if original is None:
            need(
                name.startswith(("ork/", "herdr/mods/ork-codex/", "tests/", "docs/"))
                and file.mode in (0o600, 0o644),
                "Tambahkan hanya berkas kode, panel, tes atau dokumentasi biasa.",
            )
        else:
            need(file.mode == original.mode, "Pertahankan izin berkas asli.")
        edits.append(diff_files._Edit(name, original, file))
    names = [e.path for e in edits]
    need("docs/riwayat-pengembangan.md" in names, "Catat perbaikan di riwayat pengembangan.")
    # Test a private copy of the exact bytes to publish. No unlisted draft file can
    # influence the checks, and edits made while tests run cannot slip into an install.
    with tempfile.TemporaryDirectory(dir=s.home) as temp:
        _copy(after, Path(temp))
        checks = run_checks(Path(temp))
    digest = after["SHA256SUMS"].digest()
    # Revocation remains available during tests, serialized only with publication.
    with _lock(s, "maintenance-publish.lock"):
        need(_authorize(s, sid) == grant and _get(s, _DRAFT) == draft, "Izin atau salinan berubah.")
        need(
            _package(folder) == after and _package(hc.ROOT) == before, "Berkas berubah selama tes."
        )
        with diff_publish.publish_files(hc.ROOT, edits):
            subprocess.run(
                [sys.executable, "-I", "-B", "install.py", "--verified-package", digest],
                cwd=hc.ROOT,
                check=True,
                timeout=120,
                stdin=subprocess.DEVNULL,
                capture_output=True,
            )
        with s.tx():
            s.sql("DELETE FROM metadata WHERE key=? AND value=?", (_DRAFT, encode(draft)))
            s.event(None, "maintenance", f"{sid} memasang Ork {digest}")
    return {"installed": True, "checks": checks, "changed_files": names}


def perform(s, sid, action):
    need(action in ACTIONS, "Pilihan perawatan tidak dikenal.")
    grant = _authorize(s, sid)
    if action in ("diagnose", "repair"):
        result = {}
        if action == "repair":
            from .steering import reconcile_receipts

            result["retired"] = hc.reap_finished(s)
            result["receipts"] = reconcile_receipts(s)
            result["started"] = scheduler.drain(s)
        return {
            **result,
            "database": s.sql("PRAGMA quick_check").fetchone()[0],
            "sessions": hc.recover(s),
            "limits": limits.current(s),
            "queue": scheduler.allocation(s),
        }
    with _lock(s, "maintenance.lock"):
        return _prepare(s, sid, grant) if action == "prepare" else _install(s, sid, grant)
