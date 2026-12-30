"""Attribute cumulative Codex counts to verified Ork threads, never to a whole folder."""

import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import budget_usage, models, terminal_identity, usage
from .common import encode, now

COUNTS = (
    "total_tokens",
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def _verified(s, sessions):
    # Each session gets a chance even if some terminals stop responding. Only
    # probe the Core in parallel. The SQLite connection stays on the caller.
    def probe(a):
        if not a["terminal"] or type(a["pid"]) is not int or a["pid"] <= 0:
            return False
        try:
            result = subprocess.run(
                [terminal_identity.HC, "get", a["terminal"]],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=0.5,
                check=True,
            )
            return terminal_identity.verified(s, a, json.loads(result.stdout))
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError, RecursionError):
            return False

    # Usage, rollout paths and process measurements are specific to Codex.
    sessions = [
        dict(a, provider="codex")
        for a in sessions
        if terminal_identity.session_provider(s, a) == "codex"
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for session, valid in zip(sessions, pool.map(probe, sessions), strict=True):
            if valid:
                yield session


def _logs(verified):
    """Associate PIDs and open files in a single lsof query. Ambiguity fails closed."""
    tool = shutil.which("lsof")
    if not tool:
        return {}
    pids = Counter(a["pid"] for a in verified)
    files = {pid: set() for pid, n in pids.items() if n == 1}
    if not files:
        return {}
    try:
        root = (Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "sessions").resolve()
        result = subprocess.run(
            [tool, "-nP", "-p", ",".join(map(str, files)), "-Fn"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
        pid = None
        for line in result.stdout.splitlines():
            if line.startswith("p"):
                pid = int(line[1:])
            elif pid in files and line.startswith("n/") and line.endswith(".jsonl"):
                path = Path(line[1:])
                if path.is_relative_to(root) and path.name.startswith("rollout-"):
                    files[pid].add(path)
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
        return {}
    return {
        a["id"]: next(iter(files[a["pid"]])) for a in verified if len(files.get(a["pid"], ())) == 1
    }


def _thread(path, cwd, *, sample=None):
    try:
        if path.resolve(strict=True) != path:
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            entry = json.loads(stream.readline(2_000_000))
            if sample is not None:
                # Same file descriptor as the header, even during log rotation.
                sample.extend(
                    line
                    for line in usage._tail_lines(fd, os.fstat(fd).st_size)
                    if b'"token_usage_record"' in line or b'"turn_context"' in line
                )
        meta = entry.get("payload")
        thread = meta.get("id")
        if (
            entry.get("type") == "session_meta"
            and meta.get("source") == "cli"
            and meta.get("cwd") == cwd
            and isinstance(thread, str)
            and re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", thread)
            and path.name.endswith("-" + thread + ".jsonl")
        ):
            return thread
    except (OSError, ValueError, RuntimeError, AttributeError):
        pass
    return None


def capture_model(s, sid):
    """Best effort outside Monitor. Never change a successful MCP response or release."""
    try:
        sessions = s.rows(
            "SELECT id,task_id,root,terminal,pid,created_ms FROM sessions WHERE active AND pid>0"
        )
        session = next((a for a in sessions if a["id"] == sid), None)
        if not session or not list(_verified(s, [session])):
            return
        logs = _logs(sessions)
        path = logs.get(sid)
        if not path or list(logs.values()).count(path) != 1:
            return
        lines = []
        thread = _thread(path, session["root"], sample=lines)
        if thread:
            models.observe(s, session, thread, lines)
    except (
        OSError,
        sqlite3.Error,
        RuntimeError,
        ValueError,
        TypeError,
        LookupError,
        AttributeError,
        subprocess.SubprocessError,
    ):
        return


def _processes(verified):
    counts = Counter(a["pid"] for a in verified)
    owners = {a["pid"]: a["id"] for a in verified if a["task_id"] and counts[a["pid"]] == 1}
    if not owners:
        return {}
    try:
        output = subprocess.run(
            ["ps", "-p", ",".join(map(str, owners)), "-o", "pid=,etime=,pcpu=,rss=,comm="],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    rows = {}
    for line in output.splitlines():
        fields = line.split(maxsplit=4)
        if len(fields) != 5 or Path(fields[4]).name != "codex":
            continue
        pid, elapsed, cpu, rss, _ = fields
        match = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)", elapsed)
        if not (
            match
            and pid.isdecimal()
            and int(pid) in owners
            and rss.isdecimal()
            and re.fullmatch(r"\d+(?:\.\d+)?", cpu)
        ):
            continue
        days, hours, minutes, seconds = map(int, match.groups("0"))
        rows[owners[int(pid)]] = {
            "cpu_percent": float(cpu),
            "rss_bytes": int(rss) * 1024,
            "duration_seconds": ((days * 24 + hours) * 60 + minutes) * 60 + seconds,
        }
    return rows


def snapshot(s):
    sessions = s.rows(
        "SELECT id,task_id,display_name,root,terminal,pid,created_ms FROM sessions "
        "WHERE active ORDER BY task_id IS NOT NULL,rowid"
    )
    verified = list(_verified(s, sessions))
    processes = _processes(verified)
    logs = _logs(verified)
    samples = {sid: [] for sid in logs}
    threads = {
        a["id"]: _thread(logs[a["id"]], a["root"], sample=samples[a["id"]])
        for a in sessions
        if a["id"] in logs
    }
    owners = Counter(threads.values())
    latest = usage.latest_usage()
    rows, totals = [], []
    for a in sessions:
        sid = a["id"]
        thread = threads.get(sid)
        data = {}
        if thread and owners[thread] == 1:
            models.observe(s, a, thread, samples[sid])
            # Long-lived threads can be outside the recent directory scan. A
            # quota-only event must not obscure the latest cumulative count.
            data = usage.read_usage(logs[sid]) or {}
            if (
                data.get("timestamp")
                and any(data["rate_limits"].values())
                and (
                    not latest
                    or datetime.fromisoformat(data["timestamp"])
                    > datetime.fromisoformat(latest["timestamp"])
                )
            ):
                latest = data
            if data and data.get("total_tokens") is None:
                data = usage.read_usage(logs[sid], require_total=True) or {}
        counts = {key: data.get(key) for key in COUNTS}
        rows.append(
            dict(
                session_id=sid,
                task_count=int(a["task_id"] is not None),
                duration_seconds=processes.get(sid, {}).get("duration_seconds"),
                cpu_percent=processes.get(sid, {}).get("cpu_percent"),
                rss_bytes=processes.get(sid, {}).get("rss_bytes"),
                cost=None,
                display_name=a["display_name"],
                task_id=a["task_id"],
                timestamp=data.get("timestamp"),
                **counts,
            )
        )
        if counts["total_tokens"] is None:
            if a["task_id"]:
                s.sql("INSERT OR IGNORE INTO usage_gaps VALUES(?)", (sid,))
            continue
        if a["task_id"]:
            s.sql("DELETE FROM usage_gaps WHERE session_id=?", (sid,))
        totals.append(counts["total_tokens"])
        # A resumed conversation keeps its UUID. A concurrent older poll must not
        # overwrite a newer counter. No task revision or watcher notifications.
        s.sql(
            """INSERT INTO usage_totals(thread,session_id,tokens,counts,sampled_at)
               VALUES(?,?,?,?,?) ON CONFLICT(thread) DO UPDATE SET
               session_id=excluded.session_id,tokens=excluded.tokens,
               counts=excluded.counts,sampled_at=excluded.sampled_at
               WHERE excluded.tokens > usage_totals.tokens""",
            (thread, sid, counts["total_tokens"], encode(counts), data.get("timestamp") or now()),
        )
    return {
        "total_tokens": s.one("SELECT SUM(tokens) AS n FROM usage_totals")["n"],
        "budgets": budget_usage.usage(s),
        "active_tokens": sum(totals) if totals else None,
        "measured": len(totals),
        "active": len(sessions),
        "sessions": rows,
        "quota": {"timestamp": latest["timestamp"], **latest["rate_limits"]} if latest else None,
    }
