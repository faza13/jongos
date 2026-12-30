"""Install an independent launcher and an additional Herdr layout."""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

src = Path(__file__).resolve().parent
home = Path.home()
target = home / ".config/herdr-app"
launcher = home / ".local/bin/ork"
record = home / ".local/share/ork/installation.json"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def put(path, data, mode):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.chmod(f.name, mode)
    os.replace(f.name, path)


def install(*, playwright_mcp=False, chrome_profile=None):
    if sys.version_info < (3, 12):  # noqa: UP036 - check before importing the runtime
        raise SystemExit("Gunakan Python 3.12 atau lebih baru")
    if not (target / "AGENTS.md").is_file():
        raise SystemExit("Buka Herdr App terlebih dulu")
    subprocess.run(
        ["herdr-app", "check", str(src / "herdr/mods/ork-codex")], check=True, timeout=30
    )
    cmd = shlex.join([sys.executable, "-I", str(src / "bin/ork.py")])
    files = {
        launcher: (
            '#!/bin/sh\nexport PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"\nexec '
            + cmd
            + ' "$@"\n'
        ).encode()
    }
    for f in (src / "herdr").rglob("*"):
        if f.is_file() and f.name != "jsconfig.json" and f.suffix in (".js", ".json", ".svg"):
            files[target / f.relative_to(src / "herdr")] = f.read_bytes()
    old = json.loads(record.read_text()) if record.exists() else {}
    for p, b in files.items():
        if p.is_symlink() or (
            p.exists() and p.read_bytes() != b and old.get(str(p)) != digest(p.read_bytes())
        ):
            raise SystemExit(f"File berbeda, dipertahankan: {p}")
    if playwright_mcp:
        from ork import browser_mcp

        try:
            browser_mcp.install(chrome_profile)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise SystemExit(f"Pemasangan Playwright MCP gagal. {exc}") from None
    subprocess.run(
        [sys.executable, "-I", str(src / "bin/ork.py"), "doctor"],
        check=True,
        env={k: v for k, v in os.environ.items() if k != "ORK_HOME"},
    )
    for p, b in files.items():
        if not p.exists() or p.read_bytes() != b:
            put(p, b, 0o700 if p == launcher else 0o600)
    put(record, json.dumps({str(p): digest(b) for p, b in files.items()}).encode(), 0o600)
    print(f"Launcher {launcher}. Layout ork-codex. Pertahankan folder {src}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pasang Ork di Herdr")
    parser.add_argument(
        "--playwright-mcp", action="store_true", help="Pasang Browser dan Chrome MCP"
    )
    parser.add_argument("--chrome-profile", help="Nama folder profil Chrome, misalnya Profile 1")
    args = parser.parse_args()
    if args.chrome_profile is not None and not args.playwright_mcp:
        parser.error("--chrome-profile memerlukan --playwright-mcp")
    install(playwright_mcp=args.playwright_mcp, chrome_profile=args.chrome_profile)
