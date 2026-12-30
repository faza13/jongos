"""Per-home limits. Dispatch checks capacity inside its existing write transaction."""

import fcntl
from contextlib import contextmanager

DEFAULTS = {"max_workers": 4, "disk_percent": 90, "cpu_percent": 90, "auto_release": False}
MAX_WORKERS = 32


@contextmanager
def auto_release_lock(s):
    """Order a settings change against Core shutdown without holding a SQLite transaction."""
    with (s.home / "auto-release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def current(s):
    values = dict(DEFAULTS, version=0)
    for key, value in s.sql("SELECT key,value FROM metadata WHERE key LIKE 'limits:%'"):
        field = key.removeprefix("limits:")
        if field in values:
            values[field] = value == "1" if field == "auto_release" else int(value)
    used = s.sql("SELECT count(*) FROM sessions WHERE active AND task_id IS NOT NULL").fetchone()[0]
    return {
        **values,
        "active_workers": used,
        "available_workers": max(0, values["max_workers"] - used),
    }
