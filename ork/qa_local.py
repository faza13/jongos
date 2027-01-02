"""Jalankan server QA milik operator dari input lokal yang telah diverifikasi."""

import json
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import evidence, folders, integration, probes, qa_plan, testplan, verify
from .common import clean, need, slug
from .evidence import _input, dependencies
from .qa_server import _check_files, _server
from .snapshots import _write_snapshot


def _refinement(s, tid, previous, plan):
    """Only refine table targeting before the first assertion ever ran."""
    if previous is None:
        return None
    qa_plan._validate(previous)
    name = "qa-" + testplan.digest(previous)
    rows = s.rows(
        "SELECT body FROM verification_runs WHERE task_id=? AND scenario=? ORDER BY rowid",
        tid,
        name,
    )
    need(rows, "Tidak ada riwayat untuk rencana awal.")
    for row in rows:
        failure = json.loads(row["body"])
        steps = failure.get("steps", [])
        need(
            failure["state"] == "ERROR"
            and failure["cause"] == "environment"
            and failure["kind"] == "qa"
            and not failure.get("build_id")
            and steps
            and steps[0]["action"] == "open"
            and steps[0]["state"] == "FAIL"
            and any(st["action"] == "build" and st["state"] == "FAIL" for st in steps)
            and all(st["action"] in ("open", "build", "screenshot") for st in steps),
            "Hanya rencana langsung yang belum melewati pembukaan tanpa build boleh diperinci.",
        )
    # Do not permit changing the URL, viewport, text, order or number of assertions.
    normalized, changes = [], []
    for i, step in enumerate(plan["steps"]):
        if (
            step["action"] == "scroll_into_view"
            and i + 1 < len(plan["steps"])
            and plan["steps"][i + 1] == dict(step, action="expect_in_viewport")
        ):
            changes.append({"before": len(normalized) + 1, "scroll": step["selector"]})
            continue
        if step["action"] == "expect_cell":
            changes.append(
                {"step": len(normalized) + 1, "row": step["row"], "column": step["column"]}
            )
            step = {"action": "expect_text", "selector": step["selector"], "text": step["text"]}
        normalized.append(step)
    need(changes and dict(plan, steps=normalized) == previous, "Perincian mengubah rencana awal.")
    return {"scenario_id": name, "run_id": failure["run_id"], "changes": changes}


def run(s, tid, plan, config, previous=None):
    task = s.task(slug(tid))
    selected = testplan.plan(s, tid)
    need(
        task["mode"] == "write"
        and task["state"] in ("running", "review", "done")
        and selected
        and not testplan.qa_worker(s, tid)
        and not testplan.qa_owner(s, tid)
        and verify._review_owner(s, tid) == tid,
        "Pilih tugas tulis aktif tanpa worker QA terpisah.",
    )
    need(
        isinstance(config, dict)
        and {"argv"} <= config.keys() <= {"argv", "timeout"}
        and isinstance(config["argv"], list)
        and config["argv"]
        and all(isinstance(arg, str) and arg for arg in config["argv"]),
        "Isi argv server uji dengan larik argumen.",
    )
    clean(" ".join(config["argv"]))
    origin, _, _ = qa_plan._validate(plan)
    need(urlsplit(origin).port, "Periksa port server uji.")
    rules = [c for c in selected["scenarios"] if c["kind"] == "qa"]
    if rules:
        matches = [c for c in rules if c["plan"] == plan]
        need(len(matches) == 1 and previous is None, "Gunakan rencana QA yang ditinjau.")
        item = matches[0]
    else:
        name = "qa-" + testplan.digest(plan)
        need(all(x["id"] != name for x in selected["scenarios"]), "ID skenario sudah digunakan.")
        item = testplan._rule(
            {
                "id": name,
                "kind": "qa",
                "plan": plan,
                "required": True,
                "expected": "QA server lokal · " + name,
                "reason": "QA langsung",
            }
        )
    need(
        not s.one("SELECT 1 FROM metadata WHERE key=?", "diff:" + tid, optional=True),
        "Keputusan sudah dicatat.",
    )
    if task["state"] != "running":
        need(
            evidence._last_server(s, tid, item["id"]),
            "Setelah laporan, hanya skenario yang sudah diuji dengan --server dapat diulang.",
        )
        submitted = _write_snapshot(s, task)
    refined = _refinement(s, tid, previous, plan)
    initial = _input(s, task, selected)
    group, pins = dependencies(s, task)
    with tempfile.TemporaryDirectory(prefix="qa-local-", dir=s.home) as tmp:
        root = Path(tmp) / task["project"]
        inputs = integration._assemble(s, [*group, task], Path(tmp), pending_qa=tid)
        integration.verify_sources(s, inputs)
        manifest = folders._scan(folders._directory(root), set(), checkout=True)
        build = folders._fingerprint(manifest).removeprefix("folder:")
        need(
            _input(s, task, selected) == initial and dependencies(s, task)[1] == pins,
            "Salinan berubah saat menyiapkan server QA.",
        )
        with _server(config, root, origin, build, plan) as process, verify._executor(s) as run_id:
            _check_files(root, manifest)

            def ready(owner, current):
                need(
                    owner["state"] == task["state"]
                    and owner["revision"] == task["revision"]
                    and current == initial
                    and dependencies(s, owner)[1] == pins
                    and process.poll() is None,
                    "Input atau server berubah saat menyiapkan QA.",
                )
                if owner["state"] != "running":
                    need(_write_snapshot(s, owner) == submitted, "Laporan tugas berubah.")
                if previous is not None:
                    need(_refinement(s, tid, previous, plan) == refined, "Rencana awal berubah.")

            server = {
                "build_hash": build,
                "dependencies": pins,
                "config_digest": testplan.digest(config),
            }
            _, _, record = verify._begin(
                s,
                run_id,
                tid,
                item["id"],
                None,
                None,
                item,
                ready=ready,
                server=server,
                refines=refined,
            )
            return _measure(s, task, item, root, process, manifest, record)


def _measure(s, task, item, root, process, manifest, record):
    started = time.monotonic()
    build = record["server"]["build_hash"]
    try:
        # The browser must identify the exact assembled tree. The verification record
        # retains the individual task fingerprint separately for subsequent reviews.
        record.update(probes.execute(s, task, root, item, dict(record, content_hash=build)))
        _check_files(root, manifest)
        need(process.poll() is None, "Server berhenti saat pengujian.")
    except KeyboardInterrupt:
        record.update(state="CANCELLED", cause="cancelled", actual="Tes dibatalkan.")
    except verify.INVALID + (RuntimeError,) as exc:
        record.update(state="ERROR", cause="environment", actual=probes.safe(str(exc)))
    return verify._finish(s, record, started)
