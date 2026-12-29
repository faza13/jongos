"""Bounded local experiment with temporary stores and simulated actors."""

import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from ork import capacity, hc, jobs, limits, testplan, verify
from ork.store import Store, need


def _worker(home, task, stage, ready):
    start = time.monotonic()
    result = {"slot_and_launch": start - ready, "user": 0}
    with closing(Store(home)) as s:
        tid = task["id"]
        session = s.reserve(tid, task["revision"])
        agent = jobs.Agent(s, session["id"])
        agent.ack(1)
        if stage.get("decision_ms"):
            question = agent.request_decision("Lanjut?", ["Ya", "Tidak"], "Ya")
            before = time.monotonic()
            time.sleep(stage["decision_ms"] / 100000)
            jobs.answer(s, question["id"], 1, "1")
            result["user"] = time.monotonic() - before
            agent.ack(jobs.follow_up(s, tid, session["id"], question["id"])["revision"])
        time.sleep(stage["work_ms"] / 100000)
        path = Path(session["root"]) / "app.py"
        path.write_text(f"stage = {stage['id']!r}\n")
        record = verify.run(s, tid, "design", sid=session["id"])
        need(record["state"] == "PASS", "Percobaan gagal.")
        agent.submit_report(
            tid,
            "PASS",
            "Uji",
            session["base_sha"],
            [],
            [{"name": "design", "result": "PASS"}],
            [],
            ["app.py"],
        )
        before = time.monotonic()
        time.sleep(stage["review_ms"] / 100000)
        jobs.review(s, tid, tid, "Diperiksa")
        result["reviewer"] = time.monotonic() - before
        hc.retire(s, session)
        return result, time.monotonic()


def trial(maximum):
    with tempfile.TemporaryDirectory() as temp, closing(Store(Path(temp) / "data")) as s:
        limits.configure(s, {"max_workers": maximum})
        tasks = {}
        for stage in capacity.EXAMPLE:
            alias = stage["id"]
            root = s.home.parent / alias
            root.mkdir()
            (root / "app.py").write_text("stage = None\n")
            s.register(alias, root, no_git=True)
            testplan.approve(
                s,
                alias,
                [
                    {
                        "id": "design",
                        "kind": "architecture",
                        "expected": "Tanpa noqa",
                        "required": True,
                        "reason": "Perubahan Python",
                        "rules": [{"kind": "lint", "id": "lint", "required": True}],
                    }
                ],
            )
            parents = [tasks[key]["id"] for key in stage.get("depends_on", [])]
            tasks[alias] = s.create(
                alias, alias, alias, "Simulasi", "write", depends_on=parents, paths=["app.py"]
            )
        start = time.monotonic()
        results = {}
        waits = {"slot_and_launch": 0, "user": 0, "reviewer": 0, "dependencies": 0}
        with ThreadPoolExecutor(max_workers=maximum) as workers:
            for stage in capacity.EXAMPLE:
                deps = stage.get("depends_on", [])
                at = max((results[k].result(timeout=15)[1] for k in deps), default=start)
                waits["dependencies"] += at - start
                task = tasks[stage["id"]]
                results[stage["id"]] = workers.submit(_worker, s.home, task, stage, at)
            for future in results.values():
                for key, duration in future.result(timeout=15)[0].items():
                    waits[key] += duration
        need(limits.current(s)["active_workers"] == 0, "Sesi uji masih aktif.")
        return {
            "workers": maximum,
            "elapsed_ms": round((time.monotonic() - start) * 1000),
            "wait_ms": {k: round(v * 1000) for k, v in waits.items()},
            "passed": len(results),
            "failures": 0,
            "cost": None,
        }


if __name__ == "__main__":
    print(json.dumps([trial(n) for n in (1, 2, 4)], indent=2))
