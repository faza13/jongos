"""Read only numeric Codex usage snapshots from bounded local rollout tails."""

import json
import os
import re
import stat
from datetime import date, datetime, timedelta
from itertools import islice
from pathlib import Path

_TAIL = 512 * 1024
_BLOCK = 64 * 1024
_TOKENS = (
    "total_tokens",
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def _integer(value):
    if type(value) is int and 0 <= value < 2**53:
        return value
    return None


def _window(data):
    if not isinstance(data, dict):
        return None
    percent = data.get("used_percent")
    if type(percent) not in (int, float) or not 0 <= percent <= 100:
        return None
    reset = _integer(data.get("resets_at"))
    return {
        "used_percent": percent,
        "window_minutes": _integer(data.get("window_minutes")) or None,
        "resets_at": reset if reset is not None and reset <= 253402300799 else None,
    }


def _timestamp(value):
    if isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|[+-]\d\d:\d\d)", value
    ):
        try:
            datetime.fromisoformat(value)
            return value
        except ValueError:
            pass
    return None


def _snapshot(line):
    if len(line) > _BLOCK or b'"token_count"' not in line:
        return None
    try:
        event = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(event, dict) or event.get("type") != "event_msg":
        return None
    payload = event.get("payload")
    if not isinstance(payload, dict) or payload.get("type") != "token_count":
        return None
    info = payload.get("info")
    totals = info.get("total_token_usage") if isinstance(info, dict) else None
    totals = totals if isinstance(totals, dict) else {}
    tokens = {key: _integer(totals.get(key)) for key in _TOKENS}
    limits = payload.get("rate_limits")
    if not isinstance(limits, dict) or limits.get("limit_id") not in (None, "codex"):
        limits = {}
    windows = {key: _window(limits.get(key)) for key in ("primary", "secondary")}
    if not any(value is not None for value in tokens.values()) and not any(windows.values()):
        return None
    return {**tokens, "timestamp": _timestamp(event.get("timestamp")), "rate_limits": windows}


def _tail_lines(fd, end):
    stop = max(0, end - _TAIL)
    partial = b""
    while end > stop:
        start = max(stop, end - _BLOCK)
        chunk = os.pread(fd, end - start, start)
        if len(chunk) != end - start:
            return  # File truncated during the read.
        lines = (chunk + partial).split(b"\n")
        # A leading fragment can only be parsed at the start of the file.
        partial = lines.pop(0)[: _BLOCK + 1] if start else b""
        yield from reversed(lines)
        end = start


def _read(path, *, quota=False, require_total=False):
    try:
        path = Path(path).absolute()
        if not path.match("rollout-*.jsonl") or path.resolve(strict=True) != path:
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                return None
            for line in _tail_lines(fd, info.st_size):
                row = _snapshot(line)
                if not row or (require_total and row["total_tokens"] is None):
                    continue
                if quota and not (row["timestamp"] and any(row["rate_limits"].values())):
                    continue
                return row
        finally:
            os.close(fd)
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def read_usage(path, *, require_total=False):
    """Latest session snapshot, skipping quota-only events when a total is required."""
    return _read(path, require_total=require_total)


def _recent_files(root):
    today = date.today()
    days = [root / (today - timedelta(days=n)).strftime("%Y/%m/%d") for n in range(7)]
    for folder in [root, *days]:
        try:
            if folder.resolve(strict=True) != folder:
                continue
            with os.scandir(folder) as entries:
                for entry in islice(entries, 512):
                    if not entry.name.startswith("rollout-") or not entry.name.endswith(".jsonl"):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if stat.S_ISREG(info.st_mode):
                        yield info.st_mtime_ns, entry.path
        except (OSError, RuntimeError, ValueError):
            continue


def latest_usage():
    """Latest dated quota snapshot across recent local Codex sessions, including non-Ork."""
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute() / "sessions"
    latest = None
    for _, path in sorted(_recent_files(root), reverse=True)[:8]:
        row = _read(path, quota=True)
        if row and (
            latest is None
            or datetime.fromisoformat(row["timestamp"])
            > datetime.fromisoformat(latest["timestamp"])
        ):
            latest = row
    return latest
