"""Update worker limits and run the queue after a capacity increase."""

from contextlib import nullcontext

from .worker_limits import DEFAULTS, MAX_WORKERS, auto_release_lock, current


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
