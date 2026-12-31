"""Optional, versioned Playwright MCP installation for Ork's Codex sessions."""

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .common import need, slug

PACKAGE = Path(__file__).resolve().parents[1] / "integrations/playwright-mcp"
LOCKFILE = "pnpm-lock.yaml"
VERSION = "0.0.88"
ROOT = Path.home() / ".local/share/ork/playwright-mcp"
ENTRY = Path("node_modules/@playwright/mcp/cli.js")
SETTINGS = "settings.json"
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def valid_profile(name):
    return isinstance(name, str) and (
        not name or re.fullmatch(r"[\w][\w .-]{0,79}", name) is not None
    )


def _version_matches(node, tree):
    if not (tree / ENTRY).is_file():
        return False
    try:
        version = subprocess.check_output(
            [node, str(tree / ENTRY), "--version"],
            text=True,
            timeout=15,
            cwd=tree,
            stderr=subprocess.PIPE,
        ).strip()
    except subprocess.CalledProcessError:
        return False
    return version == "Version " + VERSION


def install(profile=None):
    """Keep the existing installation available while preparing a replacement."""
    node, pnpm = shutil.which("node"), shutil.which("pnpm")
    need(node and pnpm, "Playwright MCP memerlukan Node.js 20+ dan pnpm.")
    # mkdir(parents=True) applies mode only to the leaf. Store also requires
    # the parent of playwright-mcp to be private, even on the first install.
    ROOT.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    need(not (ROOT.parent.stat().st_mode & 0o077), "Folder data harus privat (0700)")
    ROOT.mkdir(exist_ok=True, mode=0o700)
    with (ROOT / "install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _install(node, pnpm, profile)


def _install(node, pnpm, profile):
    dest = ROOT / VERSION
    need(
        not dest.is_symlink() and (not dest.exists() or dest.is_dir()),
        "Periksa folder Playwright MCP.",
    )
    settings = dest / SETTINGS
    if profile is None:
        # A removed Node version should not silently switch the user's Chrome account.
        profile = ""
        if settings.is_file():
            try:
                profile = json.loads(settings.read_text())["profile"]
            except (KeyError, TypeError, ValueError):
                raise ValueError("Pengaturan rusak. Pilih ulang --chrome-profile.") from None
    need(valid_profile(profile), "Gunakan nama folder profil, misalnya Profile 1.")
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp)
        installed_lock = dest / LOCKFILE
        reuse = (
            installed_lock.is_file()
            and installed_lock.read_bytes() == (PACKAGE / LOCKFILE).read_bytes()
            and _version_matches(node, dest)
        )
        if not reuse:
            for name in ("package.json", LOCKFILE):
                shutil.copyfile(PACKAGE / name, stage / name)
            subprocess.run(
                [
                    pnpm,
                    "install",
                    "--frozen-lockfile",
                    "--ignore-scripts",
                    "--config.engine-strict=true",
                    "--ignore-workspace",
                ],
                cwd=stage,
                check=True,
                timeout=180,
            )
            need(
                _version_matches(node, stage),
                "Paket Playwright MCP tidak lengkap atau versinya salah.",
            )
        with (stage / SETTINGS).open("x") as f:
            os.fchmod(f.fileno(), 0o600)
            json.dump({"node": node, "profile": profile}, f)
        if reuse:
            os.replace(stage / SETTINGS, settings)
        elif dest.exists():
            # Keep the previous installation for rollback, including npm installations.
            backup = ROOT / f"{VERSION}.backup-{stage.name}"
            dest.rename(backup)
            try:
                stage.rename(dest)
            except OSError:
                backup.rename(dest)
                raise
        else:
            stage.rename(dest)


def diagnostics():
    """Check the files, without starting a browser or claiming an extension connection."""
    folder = ROOT / VERSION
    settings = folder / SETTINGS
    if not settings.is_file():
        return {"installed": False}
    try:
        data = json.loads(settings.read_text())
        node, profile = data["node"], data["profile"]
        if (
            isinstance(node, str)
            and Path(node).is_absolute()
            and Path(node).is_file()
            and os.access(node, os.X_OK)
            and valid_profile(profile)
            and (folder / ENTRY).is_file()
        ):
            result = {"installed": True, "version": VERSION, "node": node, "profile": profile}
            # macOS can prevent the extension preflight from seeing the profile.
            # Let Chrome itself open the extension's consent page in that case.
            if sys.platform == "darwin" and os.access(MAC_CHROME, os.X_OK):
                result["chrome_executable"] = str(MAC_CHROME)
            return result
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return {
        "installed": False,
        "error": "Periksa Node.js dan jalankan install.py --playwright-mcp.",
    }


def runtime(config):
    if not config["installed"]:
        return "worker-tools-v9"
    fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:12]
    return "worker-tools-v10-" + fingerprint


def servers(home, session, config):
    if not config["installed"]:
        return {}
    sid = slug(session["id"])
    # Each stdio server belongs to one agent process. Never share a user-data directory.
    chrome = ["--extension", "--session-name", "Ork " + sid, "--cdp-timeout", "90000"]
    if config.get("chrome_executable"):
        chrome.extend(["--executable-path", config["chrome_executable"]])
    if config["profile"]:
        chrome.extend(["--profile-dir-name", config["profile"]])
    result = {}
    for name, options in (("ork_browser", ["--headless", "--isolated"]), ("ork_chrome", chrome)):
        output = Path(home) / "playwright" / sid / name
        args = [
            str(ROOT / VERSION / ENTRY),
            "--browser",
            "chrome",
            "--output-dir",
            str(output),
            "--file-paths",
            "absolute",
            *options,
        ]
        result[name] = {"command": config["node"], "args": args}
    return result


def flags(home, session, config):
    flags = []
    for name, server in servers(home, session, config).items():
        args = server["args"]
        # Codex accepts legacy -c overrides as TOML inline tables.
        cfg = (
            f"mcp_servers.{name}={{command={json.dumps(config['node'])},"
            f"args={json.dumps(args, ensure_ascii=False)},startup_timeout_sec=30,tool_timeout_sec=150}}"
        )
        flags.extend(["-c", cfg])
    return flags
