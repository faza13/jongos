"""Deterministic local queue replay. No settings, jobs or sessions are changed."""

from graphlib import TopologicalSorter
from heapq import heappop, heappush, heapreplace

from .common import need, slug
from .limits import MAX_WORKERS

# Synthetic times, in milliseconds. Each task releases its slot after review.
EXAMPLE = [
    {"id": "api", "work_ms": 4000, "review_ms": 3000, "decision_ms": 2000},
    {"id": "docs", "work_ms": 2000, "review_ms": 1000},
    {"id": "ui", "depends_on": ["api"], "work_ms": 3000, "review_ms": 2000},
    {"id": "qa", "depends_on": ["ui", "docs"], "work_ms": 2000, "review_ms": 1000},
]


def _validate(tasks):
    need(isinstance(tasks, list) and 0 < len(tasks) <= 500, "Pakai daftar 1–500 tugas.")
    keys = set()
    fields = {"id", "work_ms", "review_ms", "decision_ms", "depends_on"}
    for task in tasks:
        need(isinstance(task, dict) and not task.keys() - fields, "Periksa kolom beban uji.")
        key = slug(task.get("id"))
        need(key not in keys, "ID beban uji ganda.")
        keys.add(key)
        deps = task.get("depends_on", [])
        need(isinstance(deps, list) and all(slug(k) for k in deps), "Periksa daftar dependensi.")
        for field in ("work_ms", "review_ms", "decision_ms"):
            value = task.get(field, 0)
            need(
                type(value) is int and int(field == "work_ms") <= value <= 86_400_000,
                "Gunakan durasi milidetik hingga satu hari dan work_ms positif.",
            )


def _replay(tasks, workers):
    # FIFO by readiness then input order. Slots remain occupied while waiting
    # for a decision and review. Do not attribute either phase to queue time.
    free, done = [0] * workers, {}
    queued = {task["id"]: (i, task) for i, task in enumerate(tasks)}
    graph = TopologicalSorter()
    for task in tasks:
        deps = task.get("depends_on", [])
        need(all(d in queued for d in deps), "Dependensi tidak dikenal.")
        graph.add(task["id"], *deps)
    graph.prepare()
    ready = []
    waits = {"dependencies": 0, "slots": 0, "reviewer": 0, "user": 0}
    while graph:
        for tid in graph.get_ready():
            i, task = queued[tid]
            at = max((done[d] for d in task.get("depends_on", [])), default=0)
            heappush(ready, (at, i, task))
        at, _, task = heappop(ready)
        start = max(at, free[0])
        review, user = task.get("review_ms", 0), task.get("decision_ms", 0)
        waits["dependencies"] += at
        waits["slots"] += start - at
        waits["reviewer"] += review
        waits["user"] += user
        finish = start + task["work_ms"] + review + user
        done[task["id"]] = finish
        graph.done(task["id"])
        heapreplace(free, finish)
    return {"workers": workers, "elapsed_ms": max(free), "wait_ms": waits}


def compare(tasks, workers):
    _validate(tasks)
    need(
        all(type(n) is int and 1 <= n <= MAX_WORKERS for n in workers)
        and 2 <= len(set(workers)) == len(workers),
        "Bandingkan minimal dua batas berbeda dari 1 sampai 32.",
    )
    runs = [_replay(tasks, n) for n in workers]
    base = runs[0]
    waits = base["wait_ms"]
    slot_limited = waits["slots"] * 2 > sum(waits.values()) and any(
        r["workers"] > base["workers"] and r["elapsed_ms"] < base["elapsed_ms"] for r in runs
    )
    return {
        "mode": "simulation",
        "tasks": len(tasks),
        "runs": runs,
        "remote_available": False,
        "cost": None,
        "failures": None,
        "decision": "trial_local" if slot_limited else "keep_local",
        "reason": (
            "Slot mendominasi waktu tunggu dan tambahan slot mempercepat simulasi. "
            "Uji kapasitas lokal lebih dulu."
            if slot_limited
            else "Belum ada bukti bahwa slot mendominasi dan penambahan slot mempercepat alur."
        ),
    }
