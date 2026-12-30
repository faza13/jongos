"""Install an independent launcher and an additional Herdr layout."""

import argparse
import hashlib
import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

src = Path(__file__).resolve().parent
home = Path.home()
target = home / ".config/herdr-app"
launcher = home / ".local/bin/ork"
record = home / ".local/share/ork/installation.json"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def _snapshot(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise SystemExit(f"File berbeda, dipertahankan: {path}")
    return path.read_bytes(), stat.S_IMODE(info.st_mode)


def put(path, data, mode, expected):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ExitStack() as cleanup:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            cleanup.callback(Path(temp.name).unlink, missing_ok=True)
            temp.write(data)
        os.chmod(temp.name, mode)
        if _snapshot(path) != expected:
            raise SystemExit(f"File berubah selama pemasangan, dipertahankan: {path}")
        os.replace(temp.name, path)
        cleanup.pop_all()


def _restore(path, previous, installed):
    if _snapshot(path) != installed:
        return  # A local edit made during installation takes precedence.
    if previous is None:
        path.unlink()
    else:
        put(path, *previous, expected=installed)


def _verify_herdr(files, expected):
    manifest = (src / "SHA256SUMS").read_bytes()
    if digest(manifest) != expected:
        raise SystemExit("SHA256SUMS berubah setelah tes.")
    listed = {}
    for line in manifest.decode().splitlines():
        checksum, _, name = line.partition("  ")
        if name.startswith("herdr/") and _asset(Path(name)):
            if name in listed:
                raise SystemExit(f"File Herdr tercatat dua kali: {name}")
            listed[name] = checksum
    captured = {"herdr/" + p.relative_to(target).as_posix(): digest(b) for p, b in files.items()}
    if listed != captured:
        raise SystemExit("Berkas Herdr berbeda dari paket yang lulus tes.")


def _asset(path):
    return path.name != "jsconfig.json" and path.suffix in (".js", ".json", ".svg")


def install(*, playwright_mcp=False, chrome_profile=None, verified_package=None):
    if sys.version_info < (3, 12):  # noqa: UP036 - check before importing the runtime
        raise SystemExit("Gunakan Python 3.12 atau lebih baru")
    if not (target / "AGENTS.md").is_file():
        raise SystemExit("Buka Herdr App terlebih dulu")
    files = {}
    for f in (src / "herdr").rglob("*"):
        if _asset(f) and f.is_file():
            if verified_package is not None and f.resolve() != f:
                raise SystemExit(f"Tautan dalam paket Herdr: {f}")
            files[target / f.relative_to(src / "herdr")] = f.read_bytes()
    if verified_package is not None:
        _verify_herdr(files, verified_package)
    subprocess.run(
        ["herdr-app", "check", str(src / "herdr/mods/ork-codex")], check=True, timeout=30
    )
    cmd = shlex.join([sys.executable, "-I", str(src / "bin/ork.py")])
    files[launcher] = (
        '#!/bin/sh\nexport PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"\nexec '
        + cmd
        + ' "$@"\n'
    ).encode()
    before = {p: _snapshot(p) for p in (*files, record)}
    old = json.loads(before[record][0]) if before[record] else {}
    for p, b in files.items():
        if before[p] and before[p][0] != b and old.get(str(p)) != digest(before[p][0]):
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
    # Publish the registry last. If any replacement fails, undo earlier ones in reverse.
    files[record] = json.dumps({str(p): digest(b) for p, b in files.items()}).encode()
    with ExitStack() as undo:
        for p, b in files.items():
            if before[p] and before[p][0] == b and p != record:
                if _snapshot(p) != before[p]:
                    raise SystemExit(f"File berubah selama pemasangan, dipertahankan: {p}")
                continue
            mode = 0o700 if p == launcher else 0o600
            put(p, b, mode, expected=before[p])
            undo.callback(_restore, p, before[p], (b, mode))
        undo.pop_all()
    print(f"Launcher {launcher}. Layout ork-codex. Pertahankan folder {src}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pasang Ork di Herdr")
    parser.add_argument(
        "--playwright-mcp", action="store_true", help="Pasang Browser dan Chrome MCP"
    )
    parser.add_argument("--chrome-profile", help="Nama folder profil Chrome, misalnya Profile 1")
    parser.add_argument("--verified-package", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.chrome_profile is not None and not args.playwright_mcp:
        parser.error("--chrome-profile memerlukan --playwright-mcp")
    install(
        playwright_mcp=args.playwright_mcp,
        chrome_profile=args.chrome_profile,
        verified_package=args.verified_package,
    )
