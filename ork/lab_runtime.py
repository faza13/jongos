"""Run a trusted, operator-selected adapter against throwaway application data."""

import fcntl
import http.client
import json
import os
import platform
import re
import secrets
import signal
import socket
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager, suppress

from .common import clean, encode, need, slug
from .probe_files import safe


def validate(plan):
    required = {"feature_id", "scenario_id", "report", "start", "steps", "observed"}
    optional = {"migrate", "seed", "timeout", "single_instance", "performance"}
    need(
        isinstance(plan, dict) and required <= plan.keys() <= required | optional,
        "Lengkapi rencana lab. Jangan sertakan kolom tambahan.",
    )
    clean(encode(plan), 32768)
    for key in ("feature_id", "scenario_id", "report"):
        slug(plan[key])
    for name in ("migrate", "seed", "start"):
        if name in plan:
            cmd = plan[name]
            need(isinstance(cmd, list) and 1 <= len(cmd) <= 32, f"Periksa argumen {name}.")
            for arg in cmd:
                clean(arg, 1024)
    timeout = plan.get("timeout", 30)
    need(type(timeout) is int and 1 <= timeout <= 300, "Batas waktu 1 sampai 300 detik.")
    need(type(plan.get("single_instance", False)) is bool, "single_instance harus boolean.")
    steps = plan["steps"]
    need(isinstance(steps, list) and 1 <= len(steps) <= 24, "Gunakan 1 sampai 24 langkah.")
    for step in steps:
        required = {"path", "expect"}
        need(
            isinstance(step, dict) and required <= step.keys() <= required | {"post"},
            "Isi path, expect dan opsional post.",
        )
        need(
            re.fullmatch(r"/[a-zA-Z0-9_./-]*", clean(step["path"], 300))
            and not step["path"].startswith("//")
            and ".." not in step["path"],
            "Gunakan path API lokal.",
        )
        need(isinstance(step.get("post", {}), dict), "Isi post dengan objek data fiktif.")
        clean(step["expect"], 300)
        need(safe(step["expect"]) == step["expect"], "Jangan gunakan data sensitif.")
        need(
            not any(
                re.search(r"(?i)(?:password|secret|token|authorization|api.?key)", key)
                for key in step.get("post", {})
            ),
            "Gunakan hanya data uji tanpa kredensial.",
        )
    need(
        clean(plan["observed"], 300) != steps[-1]["expect"],
        "Bedakan gejala yang dilaporkan dari harapan.",
    )
    need(safe(plan["observed"]) == plan["observed"], "Jangan gunakan data sensitif.")
    if "performance" in plan:
        p = plan["performance"]
        keys = {"metric", "unit", "direction", "samples", "warmup", "max_cv", "threshold_pct"}
        need(
            isinstance(p, dict)
            and keys == p.keys()
            and (p["metric"], p["unit"], p["direction"]) == ("api_latency", "ms", "lower"),
            "Gunakan metrik api_latency, satuan ms, arah lower dan batas lengkap.",
        )
        for key, low, high in (
            ("samples", 3, 100),
            ("warmup", 1, 20),
            ("max_cv", 0.001, 1),
            ("threshold_pct", 0.001, 100),
        ):
            types = (int,) if key in ("warmup", "samples") else (int, float)
            need(
                type(p[key]) in types and low <= p[key] <= high,
                f"Gunakan {key} antara {low} dan {high}.",
            )
        need("post" not in steps[-1], "Ukur hanya GET yang aman diulang.")
    return plan


@contextmanager
def _slot(home, project, single, result, check_cancel):
    # Cooperating runs take a shared or exclusive lock. Never stop an existing app.
    with (home / f"lab-{slug(project)}.lock").open("a") as lock:
        start = time.monotonic()
        mode = fcntl.LOCK_EX if single else fcntl.LOCK_SH
        while True:
            check_cancel()
            try:
                fcntl.flock(lock, mode | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.1)
        result["queue_ms"] = round((time.monotonic() - start) * 1000, 2)
        yield


@contextmanager
def _process(argv, root, env, fds=()):
    process = subprocess.Popen(
        argv,
        cwd=root,
        env=env,
        pass_fds=fds,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        # The foreground adapter owns its process group, including test helpers.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def _request(port, path, body, remaining, identity):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=remaining())
    try:
        payload = encode(body).encode() if body is not None else None
        conn.request(
            "POST" if payload else "GET", path, payload, {"Content-Type": "application/json"}
        )
        with conn.getresponse() as response:
            need(response.status == 200, f"HTTP {response.status} pada {path}.")
            need(response.getheader("X-Ork-Build") == identity["build"], "Build berbeda.")
            raw = response.read(16385)
        need(len(raw) <= 16384, "Respons terlalu besar.")
        obj = json.loads(raw)
        need(isinstance(obj, dict), "Respons harus berupa objek JSON.")
        remaining()
        return obj
    finally:
        conn.close()


def _probe(plan, result, process, identity, remaining):
    def call(path, post=None):
        need(process.poll() is None, "Proses server telah berhenti.")
        return _request(identity["port"], path, post, remaining, identity)

    def ready():
        info = call("/__ork")
        need(
            all(info.get(k) == v for k, v in identity.items()),
            "Identitas proses, port, build atau eksekusi berbeda.",
        )

    ready()
    p = plan.get("performance")
    if p:
        result["trace"] = {"origin": "ork.lab.local_api", "requests": []}
    for index, step in enumerate(plan["steps"]):
        last = index == len(plan["steps"]) - 1
        runs = p["warmup"] + p["samples"] if p and last else 1
        result["phase"] = f"langkah {index + 1}"
        record = {"path": step["path"], "expected": step["expect"]}
        result["steps"].append(record)
        for i in range(runs):
            start = time.perf_counter_ns()
            obj = call(step["path"], step.get("post"))
            elapsed = (time.perf_counter_ns() - start) / 1_000_000
            if p:
                result["trace"]["requests"].append(
                    {
                        "path": step["path"],
                        "ms": elapsed,
                        "step": index + 1,
                        "phase": "prepare"
                        if not last
                        else "warmup"
                        if i < p["warmup"]
                        else "sample",
                    }
                )
            actual = obj.get("result")
            need(isinstance(actual, str), "Field result harus berupa teks.")
            record["actual"] = safe(clean(actual, 300))
            if actual != step["expect"]:
                ready()
                if last and actual == plan["observed"]:
                    result.update(state="REPRODUCED", reason="Gejala sama dengan laporan.")
                else:
                    result.update(state="BLOCKED", reason="Hasil berbeda dari kondisi uji.")
                return
            if p and last and i >= p["warmup"]:
                result["samples"].append(elapsed)
    ready()
    result.update(state="NOT_REPRODUCED", reason="Semua harapan terpenuhi pada kondisi ini.")


def execute(home, root, data, plan, result, check_cancel):
    """Mutate result even on early failure. Caller owns and removes temporary folders."""
    result.update(phase="antrean", steps=[], samples=[], state="BLOCKED")
    result["machine"] = [platform.system(), platform.release(), platform.machine(), os.cpu_count()]
    with _slot(home, result["project"], plan.get("single_instance"), result, check_cancel):
        end = time.monotonic() + plan.get("timeout", 30)

        def remaining():
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError
            return left

        profile = data / "profile"
        profile.mkdir(mode=0o700)
        env = {
            "HOME": str(profile),
            "TMPDIR": str(data),
            "PATH": os.environ.get("PATH", os.defpath),
            "ORK_PROFILE": str(profile),
            "ORK_DATABASE": str(data / "test.sqlite3"),
            "ORK_BUILD": result["build"],
            "ORK_NONCE": secrets.token_hex(16),
            "ORK_TEST": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        for key in ("migrate", "seed"):
            if key in plan:
                result["phase"] = key
                with _process(plan[key], root, env) as process:
                    while process.poll() is None:
                        check_cancel()
                        with suppress(subprocess.TimeoutExpired):
                            process.wait(timeout=min(0.1, remaining()))
                    need(process.returncode == 0, f"{key} gagal dengan kode {process.returncode}.")
        result["phase"] = "kesiapan"
        # Reserve the actual listening socket until the child inherits it. No free-port race.
        with ThreadPoolExecutor(1) as pool, socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            env.update(ORK_PORT=str(port), ORK_LISTEN_FD=str(server.fileno()))
            with _process(plan["start"], root, env, (server.fileno(),)) as process:
                server.close()
                result.update(pid=process.pid, port=port)
                identity = {
                    "pid": process.pid,
                    "port": port,
                    "build": result["build"],
                    "nonce": env["ORK_NONCE"],
                }
                # Poll the task lock from the store thread even while HTTP is blocked.
                probe = pool.submit(_probe, plan, result, process, identity, remaining)
                while not probe.done():
                    check_cancel()
                    wait([probe], timeout=min(0.1, remaining()))
                probe.result()


def compare(base, candidate, policy):
    """Summarize the same probe on two builds, retaining all raw observations."""
    result = {"policy": policy, "base": base, "candidate": candidate, "state": "INCONCLUSIVE"}
    for name, sample in (("before", base), ("after", candidate)):
        values = sample["samples"]
        if values:
            mean = statistics.mean(values)
            result[name] = {
                "median": statistics.median(values),
                "cv": statistics.pstdev(values) / mean if mean > 0 else None,
            }
    if any(x["state"] == "CANCELLED" for x in (base, candidate)):
        return dict(result, state="CANCELLED", reason="Pengukuran dibatalkan.")
    if any(x["state"] == "REPRODUCED" for x in (base, candidate)):
        return dict(result, state="FAIL", reason="Gejala laporan muncul selama pengukuran.")
    if any(x["state"] != "NOT_REPRODUCED" for x in (base, candidate)):
        return dict(result, reason="Kondisi uji terhambat atau versi berubah. Periksa bukti.")
    if any(x.get("performance", policy) != policy for x in (base, candidate)):
        return dict(result, reason="Aturan pengukuran berbeda.")
    if any(len(x["samples"]) != policy["samples"] for x in (base, candidate)):
        return dict(result, reason="Jumlah sampel tidak cukup.")
    if any(base[k] != candidate[k] for k in ("machine", "plan_hash", "base_sha", "project")):
        return dict(result, reason="Kondisi mesin, data uji atau basis berbeda.")
    before, after = result["before"], result["after"]
    if before["median"] <= 0:
        return dict(result, reason="Median dasar tidak valid.")
    delta = 100 * (after["median"] - before["median"]) / before["median"]
    result["delta_pct"] = delta
    if any(row["cv"] is None or row["cv"] > policy["max_cv"] for row in (before, after)):
        return dict(result, reason="Variasi sampel terlalu tinggi.")
    limit = policy["threshold_pct"]
    result["state"] = "REGRESSION" if delta >= limit else "FASTER" if delta <= -limit else "STABLE"
    return result
