"""Register one stable MCP entry for AGY. Session identity never goes into global settings."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from .common import need

BRIDGE = Path(__file__).resolve().parents[1] / "bin/agy_mcp.py"


def _entry():
    path = Path.home() / ".gemini/config/mcp_config.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        need(
            stat.S_ISREG(info.st_mode) and info.st_size <= 8 * 1024 * 1024,
            "Periksa konfigurasi MCP AGY.",
        )
        data = json.load(f)
    servers = data.get("mcpServers", {}) if isinstance(data, dict) else None
    need(isinstance(servers, dict), "Periksa konfigurasi MCP AGY.")
    if "ork" not in servers:
        return None
    need(isinstance(servers["ork"], dict), "Nama ork sudah digunakan.")
    return servers["ork"]


def connected():
    try:
        server = _entry()
        return bool(
            server
            and server.get("command") == sys.executable
            and server.get("args") == ["-I", str(BRIDGE)]
            and not server.get("disabled")
            and not any(k in server for k in ("serverUrl", "url", "env"))
        )
    except (OSError, ValueError, RecursionError):
        return False


def connect(s, executable):
    if connected():
        return
    try:
        existing = _entry()
    except (OSError, ValueError, RecursionError):
        raise ValueError(
            "Periksa ~/.gemini/config/mcp_config.json sebelum menghubungkan AGY."
        ) from None
    need(
        existing is None,
        "Nama ork sudah digunakan atau dinonaktifkan. Periksa agy mcp list. Pengaturan lama dipertahankan.",
    )
    need(BRIDGE.is_file(), "Pasang ulang Ork. Berkas MCP AGY tidak ditemukan.")
    try:
        subprocess.run(
            [executable, "mcp", "add", "ork", "--", sys.executable, "-I", str(BRIDGE)],
            cwd=s.home,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError("Gagal menghubungkan MCP AGY. Periksa agy mcp list.") from None
    need(connected(), "Koneksi MCP AGY belum terkonfirmasi. Periksa agy mcp list.")
