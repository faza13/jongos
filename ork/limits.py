"""Per-home limits. Dispatch checks capacity inside its existing write transaction."""

import fcntl
from contextlib import contextmanager, nullcontext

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


def configure(s, changes, *, expected_version=None):
    if not changes:
        return current(s)
    for name, value in changes.items():
        if name == "auto_release":
            if type(value) is not bool:
                raise ValueError("Pilihan lepas otomatis tidak valid.")
            continue
        maximum = MAX_WORKERS if name == "max_workers" else 100
        if name not in DEFAULTS or type(value) is not int or not 1 <= value <= maximum:
            raise ValueError(f"Gunakan bilangan bulat 1–{maximum} untuk {name}.")
    with auto_release_lock(s) if "auto_release" in changes else nullcontext(), s.tx():
        old = current(s)
        if expected_version is not None and expected_version != old["version"]:
            raise ValueError("Batas sudah berubah. Segarkan dan coba lagi.")
        if any(old[k] != v for k, v in changes.items()):
            for key, value in dict(changes, version=old["version"] + 1).items():
                s.sql(
                    "INSERT OR REPLACE INTO metadata VALUES(?,?)",
                    ("limits:" + key, str(int(value))),
                )
            updated = current(s)
            mode = "aktif" if updated["auto_release"] else "nonaktif"
            s.event(
                None,
                "limits",
                f"Batas {updated['max_workers']} worker · Disk {updated['disk_percent']}% "
                f"· CPU {updated['cpu_percent']}% · Lepas otomatis {mode}",
            )
    if changes.get("max_workers", old["max_workers"]) > old["max_workers"]:
        from .scheduler import drain

        drain(s)
    return current(s)
