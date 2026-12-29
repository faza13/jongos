"""Sample host pressure independently of task events and the dashboard revision."""

import json
import time

from . import limits, system_monitor

# Two normal ten-second poll intervals, with a little timer jitter.
CPU_HOLD_SECONDS = 18
MAX_GAP_SECONDS = 25


def _cpu(previous, threshold):
    start = time.time()
    elapsed = start - previous.get("at", 0)
    same_limit = previous.get("threshold") == threshold
    if same_limit and 0 <= elapsed < 1:
        return previous
    current = system_monitor.cpu_ticks()
    continuous = same_limit and previous.get("ticks") and 1 <= elapsed <= MAX_GAP_SECONDS
    before = previous.get("ticks") if continuous else None
    if before is None and current is not None:
        # The CLI should have a reading even if Herdr is not running.
        before = current
        time.sleep(0.2)
        current = system_monitor.cpu_ticks()
    percent = system_monitor.cpu_percent(before, current)
    high_seconds = 0
    if continuous and percent is not None and percent >= threshold:
        high_seconds = previous.get("high_seconds", 0) + elapsed
    return {
        "at": time.time(),
        "ticks": current,
        "percent": percent,
        "threshold": threshold,
        "high_seconds": high_seconds,
    }


def sample(s):
    settings = limits.current(s)
    row = s.one("SELECT value FROM metadata WHERE key='cpu_sample'", optional=True)
    previous = json.loads(row["value"]) if row else {}
    cpu = _cpu(previous, settings["cpu_percent"])
    if cpu is not previous:
        # Only advance this sample. Never wake the dashboard watcher on a timer.
        if row:
            s.sql(
                "UPDATE metadata SET value=? WHERE key='cpu_sample' AND value=?",
                (json.dumps(cpu), row["value"]),
            )
        else:
            s.sql("INSERT OR IGNORE INTO metadata VALUES('cpu_sample',?)", (json.dumps(cpu),))
    disk = system_monitor.disk_info(s.home)
    alerts = []
    if disk is not None and disk["used_percent"] >= settings["disk_percent"]:
        alerts.append("disk")
    if cpu["high_seconds"] >= CPU_HOLD_SECONDS:
        alerts.append("cpu")
    return {
        "sampled_at": int(time.time()),
        "cpu_percent": cpu["percent"],
        "cpu_high_seconds": int(cpu["high_seconds"]),
        "disk": disk,
        "alerts": alerts,
        "limits": settings,
    }
