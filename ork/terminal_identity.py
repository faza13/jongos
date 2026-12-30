"""Match a Herdr terminal to a stored session without calling Core."""

import re
import shutil
from pathlib import Path

from . import models

READ_PYTHON_ENV = "PYTHONDONTWRITEBYTECODE=1"
HC = shutil.which("hc") or str(Path.home() / ".local/bin/hc")
APPS = {"codex": "codex", "claude": "claude-code", "agy": "antigravity"}


def session_provider(s, a):
    if "provider" in a:  # Preloaded before parallel probes (the SQLite handle is thread-local).
        return a["provider"]
    return models.saved(s, a["id"])["provider"]


def foreground_matches(provider, data):
    fg = data.get("foreground") or {}
    name = fg.get("name")
    if name == provider:
        return True
    # macOS reports the versioned target of the Claude CLI symlink.
    if provider != "claude" or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", str(name)):
        return False
    argv, active_argv = data.get("argv"), fg.get("argv")
    # Core retains the launch argv, while env execs the provider in the same process.
    if argv and argv[:2] == ["/usr/bin/env", READ_PYTHON_ENV]:
        argv = argv[2:]
    return bool(
        argv and active_argv and argv[0] == active_argv[0] and Path(argv[0]).name == "claude"
    )


def owned(s, a, data):
    labels = (data or {}).get("labels") or {}
    provider = session_provider(s, a)
    return bool(
        data
        and labels.get("ork") == s.instance
        and labels.get("ork.session") == a["id"]
        and labels.get("ork.provider", "codex") == provider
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
    provider = session_provider(s, a)
    return bool(
        same_terminal(s, a, data)
        and data.get("state") == "live"
        and foreground_matches(provider, data)
        and fg.get("pid") == a["pid"]
        and fg.get("cwd") == data["cwd"]
        and (data.get("status") or {}).get("app") == APPS[provider]
    )
