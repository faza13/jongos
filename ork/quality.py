"""Local measurements. Read pinned plans and history without re-running any check."""

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from . import budgets, capacity, models, testplan
from .architecture import architecture, rules
from .common import need, now, slug

__all__ = ["add_commands", "add_tools", "architecture", "decide", "handle", "report", "rules"]


def add_commands(commands):
    actions = commands.add_parser("quality", help="Mutu, usulan alat dan kapasitas").add_subparsers(
        dest="action", required=True
    )
    view = actions.add_parser("report", help="Ringkas riwayat tugas dan usulan alat.")
    view.add_argument("--project")
    for key, label in (
        ("since", "Awal"),
        ("until", "Akhir eksklusif"),
        ("compare-at", "Adopsi alat"),
    ):
        view.add_argument("--" + key, help=label + " dalam ISO 8601, bawaan UTC")
    decision = actions.add_parser("decide", help="Tandai usulan tanpa membuat tugas.")
    decision.add_argument("id")
    decision.add_argument("decision", choices=["review", "reject"])
    replay = actions.add_parser("capacity", help="Simulasikan antrean lokal tanpa mengubah batas.")
    replay.add_argument(
        "--workers", type=int, nargs="+", default=[2, 1, 4], help="Batas awal lalu alternatif"
    )
    replay.add_argument("--workload", help="File JSON daftar durasi dan dependensi tugas")


def handle(s, a):
    if a.action == "capacity":
        tasks = capacity.EXAMPLE
        if a.workload:
            tasks = json.loads(Path(a.workload).read_text(encoding="utf-8"))
        return capacity.compare(tasks, a.workers)
    if a.action == "decide":
        return decide(s, a.id, a.decision)
    return report(s, a.project, a.since, a.until, a.compare_at)


def add_tools(add, s, sid):
    if not s.binding(sid)["task_id"]:
        fields = {k: {"type": "string"} for k in ("project", "since", "until", "compare_at")}
        add(
            "quality_report",
            "Read local task cohorts, recorded evidence and tool suggestions. ISO dates in UTC. "
            "No execution, approval or scheduling.",
            lambda **kw: report(s, **kw),
            fields,
            tuple(fields),
        )


def _date(value):
    if value is None:
        return None
    need(isinstance(value, str), "Gunakan waktu ISO 8601.")
    when = datetime.fromisoformat(value)
    return (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(UTC)


def _measure(values):
    known = [x for x in values if x is not None]
    return {
        "sum": sum(known) if known else None,
        "measured": len(known),
        "missing": len(values) - len(known),
        "mean": sum(known) / len(known) if known else None,
    }


def _first_pass(plan, runs):
    required = {
        c["id"] for c in plan.get("scenarios", []) if c["required"] and c["kind"] != "manual"
    }
    first = {}
    for run in runs:
        if run["mode"] != "manual" and run["scenario_id"] in required:
            first.setdefault(run["scenario_id"], run)
    if any(r["state"] not in ("PASS", "RUNNING") for r in first.values()):
        return False
    if (
        not required
        or required != first.keys()
        or any(r["state"] == "RUNNING" for r in first.values())
    ):
        return None
    # A mix of green results for different revisions is not a passing attempt.
    return len(
        {
            (r["content_hash"], r["attempt_id"], r["revision"], r["plan_hash"])
            for r in first.values()
        }
    ) == 1 and all(r["plan_hash"] == plan["hash"] for r in first.values())


def _summarize(items):
    successes = sum(i["passed"] is True for i in items)
    measured = sum(i["passed"] is not None for i in items)
    return {
        "tasks": len(items),
        "first_pass": {
            "passed": successes,
            "measured": measured,
            "missing": len(items) - measured,
            "rate": successes / measured if measured else None,
        },
        **{
            k: _measure([item[k] for item in items])
            for k in ("repairs", "queue_ms", "verification_ms", "tokens")
        },
        "sessions_without_latest_usage": sum(i["gaps"] for i in items),
        "recorded_tokens_including_partial": _measure([i["recorded"] for i in items])["sum"],
        "requests": sorted({i["request_id"] for i in items}),
        "models": [m for item in items for m in item["models"]],
        "reopened": [item["id"] for item in items if item["reopened"]],
    }


def _proposal(key, runs, decisions):
    project, feature, kind, cause, scenario, mode = key
    task_ids = {r["task_id"] for r in runs}
    refs = sorted({r["tool_ref"] for r in runs if r.get("tool_ref")})
    repeated = len(task_ids) > 1
    topic = {
        "project": project,
        "feature": feature,
        "kind": kind,
        "cause": cause,
        "scenario": scenario,
        "mode": mode,
    }
    proposal = None
    if repeated:
        identifier = testplan.digest(topic)[:24]
        proposal = {
            "id": identifier,
            "decision": decisions.get(identifier),
            "need": f"Ulangi {scenario} dengan kondisi setara pada beberapa tugas.",
            "reuse": refs or ["Skenario " + scenario],
            "minimum_change": (
                "Tambahkan pemeriksaan prasyarat sebelum tes."
                if cause in {"environment", "missing", "timeout"}
                else "Jadikan kasus gagal sebagai tes regresi dengan input tetap."
                if cause == "behavior"
                else "Simpan langkah pemanggilan kasus ini di panduan verifikasi."
            ),
            "measure": "Bandingkan durasi per tugas dan proporsi lulus pertama untuk jenis tugas yang sama.",
        }
    return {
        **topic,
        "tasks": len(task_ids),
        "runs": len(runs),
        "repeat_runs": len(runs) - len(task_ids),
        "duration_ms": _measure([r.get("duration_ms") for r in runs]),
        "examples": [
            {k: r[k] for k in ("run_id", "task_id", "state", "started_at")} for r in runs[:3]
        ],
        "proposal": proposal,
    }


def _compare(cohorts):
    results = []
    for (alias, job, mode, role, scenarios), periods in cohorts.items():
        before, after = periods["before"], periods["after"]
        if not before or not after:
            continue
        results.append(
            {
                "project": alias,
                "job": job,
                "mode": mode,
                "role": role,
                "scenarios": scenarios,
                **{
                    label: {
                        "tool_versions": sorted({v for i in items for v in i["tools"]}),
                        **_summarize(items),
                    }
                    for label, items in (("before", before), ("after", after))
                },
            }
        )
    return results


def report(s, project=None, since=None, until=None, compare_at=None):
    start, stop, cut = map(_date, (since, until, compare_at))
    need(not start or not stop or start < stop, "Periksa periode tugas.")
    need(
        not cut or ((not start or start < cut) and (not stop or cut < stop)),
        "Periksa tanggal adopsi.",
    )
    if project is not None:
        slug(project)
    tasks = s.rows(
        """
        SELECT t.id,t.project,t.mode,t.job,t.request_id,min(CASE WHEN e.kind='queued' THEN e.at END) created,
          min(CASE WHEN e.kind='starting' THEN e.at END) launched,
          count(CASE WHEN e.kind IN ('verification_repair','integration_repair','code_review_issues') THEN 1 END) repairs,
          max(CASE WHEN e.kind IN ('code_review_issues','workflow_return') THEN e.at END) reopened_at,
          max(CASE WHEN e.kind IN ('code_review_issues','workflow_return') THEN e.id END) reopen_event
        FROM tasks t LEFT JOIN events e ON e.task_id=t.id WHERE (? IS NULL OR t.project=?)
        GROUP BY t.id ORDER BY t.rowid""",
        project,
        project,
    )
    selected = [
        t
        for t in tasks
        if t["created"]
        and (not start or _date(t["created"]) >= start)
        and (not stop or _date(t["created"]) < stop)
    ]
    ids = json.dumps([t["id"] for t in selected])
    models.enrich(s, selected)
    usage = {
        r["task_id"]: r
        for r in s.rows(
            """
        SELECT a.task_id,sum(u.tokens) tokens,
          count(DISTINCT CASE WHEN g.session_id IS NOT NULL OR u.tokens IS NULL THEN a.id END) gaps
        FROM sessions a LEFT JOIN usage_totals u ON u.session_id=a.id
        LEFT JOIN usage_gaps g ON g.session_id=a.id
        WHERE a.task_id IN (SELECT value FROM json_each(?)) GROUP BY a.task_id""",
            ids,
        )
    }
    history = defaultdict(list)
    for row in s.sql(
        """SELECT task_id,json_remove(body, '$.actual', '$.artifacts', '$.log', '$.cases', '$.findings',
            '$.command', '$.steps', '$.screenshots') AS body FROM verification_runs
        WHERE task_id IN (SELECT value FROM json_each(?)) ORDER BY rowid""",
        (ids,),
    ):
        history[row["task_id"]].append(json.loads(row["body"]))
    plans = {
        tid: json.loads(data)
        for tid, data in s.sql(
            "SELECT task_id,body FROM verification_plans WHERE task_id IN (SELECT value FROM json_each(?))",
            (ids,),
        )
    }
    groups, patterns = defaultdict(list), defaultdict(list)
    cohorts = defaultdict(lambda: defaultdict(list))
    for task in selected:
        tid = task["id"]
        plan = plans.get(tid, {})
        checks = [r for r in history[tid] if r["mode"] != "manual"]
        for run in checks:
            if run["state"] == "RUNNING":
                continue
            key = (
                task["project"],
                run.get("feature") or run["scenario_id"],
                run["kind"],
                run.get("cause") or run["state"],
                run["scenario_id"],
                run["mode"],
            )
            patterns[key].append(run)
        tokens, gaps = usage.get(tid, {}).get("tokens"), usage.get(tid, {}).get("gaps", 0)
        started, created = _date(task["launched"]), _date(task["created"])
        tools = tuple(
            sorted(
                {
                    r.get("tool_ref") or f"{r['scenario_id']}@plan-{r['plan_version']}"
                    for r in checks
                    if r.get("tool_ref") or r.get("plan_version") is not None
                }
            )
        )
        durations = [r.get("duration_ms") for r in checks]
        reopened = bool(task["reopen_event"]) and any(
            r["state"] == "PASS"
            and (
                r["event_id"] < task["reopen_event"]
                if r.get("event_id")
                else r.get("finished_at") and _date(r["finished_at"]) < _date(task["reopened_at"])
            )
            for r in checks
        )
        item = {
            "id": tid,
            "request_id": task["request_id"],
            "tools": tools,
            "passed": _first_pass(plan, checks),
            "queue_ms": int((started - created).total_seconds() * 1000)
            if started and started >= created
            else None,
            "verification_ms": sum(durations) if durations and None not in durations else None,
            "tokens": tokens if not gaps else None,
            "gaps": gaps,
            "recorded": tokens,
            "repairs": task["repairs"],
            "reopened": reopened,
            "models": task["models"],
        }
        identity = (task["project"], task["job"], task["mode"], models._role(task["job"]))
        groups[(*identity, tools)].append(item)
        if cut:
            cases = tuple(sorted({(r["scenario_id"], r["kind"], r["mode"]) for r in checks}))
            if cases:
                cohorts[(*identity, cases)]["before" if created < cut else "after"].append(item)
    decisions = {
        k.partition(":")[2]: v
        for k, v in s.sql("SELECT key,value FROM metadata WHERE key LIKE 'quality:%'")
    }
    relevant = {
        "project": {t["project"] for t in selected},
        "request": {t["request_id"] for t in selected},
        "worker": {
            m["session_id"] for t in selected for m in t["models"] if m["task_id"] == t["id"]
        },
    }
    return {
        "lifetime_budgets": [b for b in budgets.usage(s) if b["key"] in relevant[b["scope"]]],
        "cohort": {
            "created_since": since,
            "created_until_exclusive": until,
            "compare_at": compare_at,
            "as_of": now(),
            "missing_creation": sum(not t["created"] for t in tasks),
        },
        "groups": [
            {
                "project": alias,
                "job": job,
                "mode": mode,
                "role": role,
                "tool_versions": list(refs),
                **_summarize(items),
            }
            for (alias, job, mode, role, refs), items in groups.items()
        ],
        "patterns": [_proposal(k, v, decisions) for k, v in patterns.items() if len(v) > 1],
        "comparisons": _compare(cohorts),
        "limitations": "Seluruh riwayat tugas menurut tanggal pembuatan. Nilai kosong tidak terukur. "
        "Kelompok sebelum dan sesudah bersifat deskriptif, tanpa estimasi penghematan.",
    }


def decide(s, proposal_id, decision):
    need(decision in ("review", "reject"), "Pilih review atau reject.")
    need(
        any(p["proposal"] and p["proposal"]["id"] == proposal_id for p in report(s)["patterns"]),
        "Usulan tidak ditemukan. Baca ulang laporan.",
    )
    with s.tx():
        s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", ("quality:" + proposal_id, decision))
        s.event(None, "quality_decision", f"Usulan {proposal_id} · {decision}")
    return {"id": proposal_id, "decision": decision}
