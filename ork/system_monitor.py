"""Non-blocking host measurements for the Ork data volume and all CPUs."""

import shutil
import sys
from pathlib import Path


def _darwin_ticks():
    import ctypes as c

    lib = c.CDLL("/usr/lib/libSystem.B.dylib")
    # mach/host_info.h: HOST_CPU_LOAD_INFO returns user, system, idle, nice.
    host_cpu_load_info = 3
    ticks = (c.c_uint * 4)()
    count = c.c_uint(len(ticks))
    task = c.c_uint.in_dll(lib, "mach_task_self_")
    lib.mach_host_self.restype = c.c_uint
    host = lib.mach_host_self()
    if not host:
        return None
    try:
        result = lib.host_statistics(host, host_cpu_load_info, ticks, c.byref(count))
        if result or count.value != len(ticks):
            return None
        total = sum(ticks)
        return total - ticks[2], total
    finally:
        lib.mach_port_deallocate(task, host)


def _linux_ticks():
    with Path("/proc/stat").open("rb") as source:
        fields = source.readline(1024).split()
    if len(fields) < 5 or fields[0] != b"cpu":
        return None
    # Guest times already count towards user/nice. Count iowait with idle.
    ticks = [int(value) for value in fields[1:9]]
    if min(ticks) < 0:
        return None
    total = sum(ticks)
    return total - sum(ticks[3:5]), total


def cpu_ticks() -> tuple[int, int] | None:
    """Return cumulative (busy, total) CPU ticks, or None if unavailable."""
    try:
        if sys.platform == "darwin":
            return _darwin_ticks()
        if sys.platform == "linux":
            return _linux_ticks()
    except (OSError, AttributeError, ValueError):
        return None
    return None


def cpu_percent(previous, current) -> float | None:
    """Calculate utilization between polls, ignoring missing or reset counters."""
    for sample in (previous, current):
        if not isinstance(sample, (tuple, list)) or len(sample) != 2:
            return None
        busy, total = sample
        if type(busy) is not int or type(total) is not int or not 0 <= busy <= total:
            return None
    elapsed = current[1] - previous[1]
    worked = current[0] - previous[0]
    if elapsed <= 0 or not 0 <= worked <= elapsed:
        return None
    return round(100 * worked / elapsed, 1)


def disk_info(path) -> dict | None:
    """Report capacity unavailable to Ork, including any reserved space."""
    try:
        usage = shutil.disk_usage(path)
    except (OSError, ValueError):
        return None
    if usage.total <= 0 or not 0 <= usage.free <= usage.total:
        return None
    return {
        "total_bytes": usage.total,
        "free_bytes": usage.free,
        "used_percent": round(100 * (usage.total - usage.free) / usage.total, 1),
    }
