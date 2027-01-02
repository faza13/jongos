import json
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

from . import (
    conflicts,
    hc,
    integration,
    integration_review,
    integration_runner,
    limits,
    models,
    report_contracts,
    runtime,
    scheduler,
    semantics,
    worker_refresh,
)
from .inbox import decisions, idea

__all__ = ["explorer", "idea", "lead_view", "panel", "status"]


def _identity(a):
    return a["id"], a["terminal"], a["created_ms"], a["pid"], a["root"]


@contextmanager
def _read(s, live=True):
    # Don't pin a WAL snapshot while waiting for Herdr. Only reuse a probe for
    # the exact binding that is still present in the subsequent SQLite snapshot.
    probes = {}
    if s.db.in_transaction:
        yield probes
        return
    if live:
        rows = s.rows("""SELECT id,terminal,created_ms,pid,root FROM sessions a
            WHERE active AND terminal IS NOT NULL AND terminal!=''
              AND (task_id IS NULL OR EXISTS (
                  SELECT 1 FROM tasks t WHERE t.id=a.task_id AND t.attempt_id=a.id))
            ORDER BY a.rowid""")
        for a in rows:
            try:
                data = hc.call("get", a["terminal"]) or {}
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
            probes[_identity(a)] = {k: v for k, v in data.items() if k != "screen"}
    with s.db:
        s.sql("BEGIN")
        yield probes


def _session(s, a, probes):
    config = models.saved(s, a["id"])
    d = probes.get(_identity(a), {})
    verified = hc.verified(s, dict(a, provider=config["provider"]), d)
    if not verified:
        d = {}
    status = (d.get("status") or {}).get("state", "unknown")
    if any(r.get("state") == "blocked" for r in (d.get("records") or {}).values()):
        status = "blocked"
    return {
        "terminal": a["terminal"],
        "provider": config["provider"],
        "requested": config["model"],
        "effort": config["effort"],
        "verified": verified,
        "session_id": a["id"],
        "status": status,
        "task_id": a["task_id"],
        "display_name": a["display_name"],
    }, d


def _short_title(text):
    # Structured briefs often start with a quoted request followed by instructions.
    first = text.strip().splitlines()[0] if text.strip() else ""
    quote = re.search(r'(?:^|:)\s*["“]([^"”]+)["”]', first)
    return (quote[1].strip() if quote and quote[1].strip() else first)[:160]


def explorer(s):
    """Only the active sidebar rows. Never materialize inbox items, reports or grants."""
    with _read(s) as probes:
        return _explorer(s, probes)


def _explorer(s, probes):
    data = {
        "revision": s.revision(),
        "notify_dir": str(s.notify),
        "coordinator": None,
        "workers": [],
        "tasks": [],
        "decisions": [],
    }
    rows = s.rows("""SELECT a.id,a.terminal,a.created_ms,a.pid,a.root,a.task_id,a.display_name,
            t.attempt_id,t.project,t.job,t.title,t.summary,t.state,t.phase,t.updated_at,
            d.id AS decision_id,p.root AS project_root,
            (SELECT role FROM decision_messages WHERE decision_id=d.id ORDER BY id DESC LIMIT 1) AS last_role
        FROM sessions a
        LEFT JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
        LEFT JOIN projects p ON p.alias=t.project
        LEFT JOIN decisions d ON d.task_id IS a.task_id AND d.attempt_id=a.id AND d.status='open'
        WHERE a.active AND (a.task_id IS NULL OR t.id IS NOT NULL)
        ORDER BY a.rowid,d.rowid""")
    seen = set()
    for a in rows:
        if a["decision_id"]:
            data["decisions"].append(
                {
                    "id": a["decision_id"],
                    "task_id": a["task_id"],
                    "status": "open",
                    "phase": {"user": "waiting_agent", "agent": "discussing"}.get(
                        a["last_role"], "waiting_user"
                    ),
                }
            )
        if a["id"] in seen:
            continue
        seen.add(a["id"])
        row, _ = _session(s, a, probes)
        row["created_ms"] = a["created_ms"]
        if not a["task_id"]:
            data["coordinator"] = row
            continue
        row.update(project=a["project"], project_name=Path(a["project_root"]).name, job=a["job"])
        data["workers"].append(row)
        data["tasks"].append(
            {
                "id": a["task_id"],
                "attempt_id": a["attempt_id"],
                "project": a["project"],
                "display_name": a["display_name"],
                "job": a["job"],
                "title": _short_title(a["title"]),
                "summary": (a["summary"] or "")[:280],
                "state": a["state"],
                "phase": a["phase"],
                "updated_at": a["updated_at"],
            }
        )
    return data


def _sessions(s, probes, coordinator):
    builds = runtime.builds(hc.ROOT) if probes else {}
    workers = []
    lead = None
    sessions = s.rows("""SELECT a.*,t.project,t.job,t.state,
        (SELECT json_object('message_id',st.message_id,'revision',st.revision,
                            'event_id',st.event_id,'state',d.state)
         FROM steering st JOIN deliveries d ON d.event_id=st.event_id AND d.target=st.attempt_id
         WHERE st.attempt_id=a.id ORDER BY st.revision DESC LIMIT 1) AS steering
        FROM sessions a LEFT JOIN tasks t ON t.id=a.task_id
        WHERE a.active ORDER BY a.rowid""")
    for a in sessions:
        row, d = _session(s, a, probes)
        valid = row["verified"]
        row["launch_access"] = hc.launch_access(d) if valid else "unknown"
        row["runtime_current"] = hc.session_current(s, a, d, builds=builds) if valid else None
        if a["task_id"]:
            worker_refresh.describe(s, a, d, row)
            row.update(
                project=a["project"],
                job=a["job"],
                brief_revision=a["brief_rev"],
                acknowledged_revision=a["ack"],
            )
            row["steering"] = json.loads(a["steering"]) if a["steering"] else None
            if (
                valid
                and not row.get("refresh_pending")
                and not row.get("awaiting_registration")
                and hc.idle_turn(d)
            ):
                if coordinator or a["state"] == "blocked":
                    candidate = hc.release_candidate(s, a["id"])
                    if candidate:
                        if a["state"] == "blocked" and candidate["report_id"]:
                            row["blocked_report"] = candidate["report_id"]
                        if (coordinator and row["provider"] == "codex") or row.get(
                            "blocked_report"
                        ):
                            row.update(
                                release_turn=d["turn"], release_target=hc.release_target(candidate)
                            )
                elif hc.can_release_worker(s, a["task_id"]):
                    row.update(release_turn=d["turn"], release_target=hc.release_target(a))
            workers.append(row)
        else:
            row["root"] = a["root"]
            row["registered"] = bool(a["registered"])
            if (
                valid
                and row["provider"] == "codex"
                and row["runtime_current"] is False
                and a["registered"]
                and row["status"] in ("idle", "done")
                and d.get("turn")
                and not d.get("records")
            ):
                row["refresh_target"] = f"{a['id']}/{d['turn']}"
            lead = row
    return lead, workers


def _integration_groups_by_request(s, request_ids):
    if not request_ids:
        return {}
    rows = s.rows(
        """SELECT t.request_id,t.project,t.state,g.checkout,t.id task_id,r.id report_id FROM tasks t
           LEFT JOIN reports r ON r.attempt_id=t.attempt_id
           LEFT JOIN grants g ON g.task_id=t.id
           WHERE t.request_id IN (SELECT value FROM json_each(?))
           AND t.mode='write' AND t.state!='cancelled' ORDER BY t.project,t.id""",
        json.dumps(sorted(request_ids)),
    )
    groups = {}
    for row in rows:
        groups.setdefault(row.pop("request_id"), []).append(row)
    return {request: group for request, group in groups.items() if len(group) > 1}


def _integrations(s, tasks):
    states = {}
    for task in tasks:
        group = task.get("integration_group")
        request = task["request_id"]
        if not group or request in states:
            continue
        if integration.confirmed(s, request):
            states[request] = {"state": "CONFIRMED"}
            continue
        run = integration.latest(s, request)
        if runner := integration_runner.pending(s, request, run):
            states[request] = {
                "state": "RUNNER_BLOCKED" if runner["state"] == "BLOCKED" else "RUNNER",
                "runner": runner,
            }
            continue
        if run:
            state = run["state"]
            if run.get("repair") or integration.extended(s, run):
                state = "REPAIRING"
            elif {t["task_id"]: t["report_id"] for t in run["tasks"]} != {
                t["task_id"]: t["report_id"] for t in group
            } and not integration.matches_tasks(s, run, require_addition=True):
                state = "STALE"
            try:
                integration.check_approval(s, run)
            except (ValueError, OSError):
                state = "STALE"
            info = states[request] = {"state": state, "run": dict(run, state=state)}
            if state == "PASS" and integration_review.delegated(s, run):
                readers = integration_review.reviewers(s, run)
                stopped = any(
                    r["queue_error"]
                    or r["state"] in ("blocked", "failed", "cancelled")
                    or (r["report_id"] and not r["passed"])
                    for r in readers
                )
                info.update(state="REVIEW_BLOCKED" if stopped else "REVIEWING", reviewers=readers)
            continue
        try:
            integration.approved(s, group)
            states[request] = {"state": "WAITING"}
        except (ValueError, OSError) as exc:
            states[request] = {"state": "UNCONFIGURED", "message": str(exc)}
    return states


def _tasks(s, include_reports, detail=None):
    report = ",r.body AS report" if include_reports else ""
    tasks = s.rows(
        f"""SELECT t.*,a.terminal,a.display_name,r.id report_id{report},rp.value report_policy,json_extract(r.body,'$.outcome') report_outcome,
        q.priority,q.error queue_error,dr.verdict dependency_verdict,
        h.previous_id handoff_from,json_extract(h.body,'$.next_steps') handoff_next,
        g.checkout,g.approval,g.paths,g.base_sha,tp.ref profile,
        cr.task_id review_enabled,rr.round review_round,rr.review_task_id,rt.state reviewer_state,
        pause.value review_paused,rr.review_report_id
        FROM tasks t
        LEFT JOIN sessions a ON t.attempt_id=a.id LEFT JOIN reports r ON a.id=r.attempt_id
        LEFT JOIN metadata rp ON rp.key='report_policy:'||t.id
        LEFT JOIN handoffs h ON h.session_id=t.attempt_id
        LEFT JOIN schedules q ON t.id=q.task_id AND t.revision=q.revision
        LEFT JOIN dependency_reviews dr ON dr.task_id=t.id AND dr.report_id=r.id
        LEFT JOIN grants g ON g.task_id=t.id
        LEFT JOIN task_profiles tp ON tp.task_id=t.id
        LEFT JOIN code_review_requests cr ON cr.task_id=t.id
        LEFT JOIN code_review_rounds rr ON rr.task_id=cr.task_id
            AND rr.round=(SELECT max(round) FROM code_review_rounds WHERE task_id=cr.task_id)
        LEFT JOIN tasks rt ON rt.id=rr.review_task_id
        LEFT JOIN metadata pause ON pause.key='review_pause:'||t.id AND t.state='review'
        WHERE t.id IN (SELECT id FROM tasks ORDER BY updated_at DESC,rowid DESC LIMIT 250)
           OR t.id=?
        ORDER BY t.updated_at DESC,t.rowid DESC""",
        detail,
    )
    review_requests = {
        t["request_id"] for t in tasks if t["mode"] == "write" and t["state"] == "review"
    }
    active_writes = {
        t["request_id"]
        for t in tasks
        if t["mode"] == "write" and t["state"] not in ("done", "cancelled")
    }
    failures = s.rows(
        """SELECT body FROM integration_runs i
           WHERE request_id IN (SELECT value FROM json_each(?))
           AND rowid=(SELECT max(rowid) FROM integration_runs WHERE request_id=i.request_id)
           AND json_extract(body,'$.state')='FAIL'""",
        json.dumps(sorted(active_writes)),
    )
    repairing = set()
    for row in failures:
        run = json.loads(row["body"])
        if run.get("repair") or integration.extended(s, run):
            repairing.add(run["request_id"])
    groups = _integration_groups_by_request(s, review_requests | repairing)
    groups = {
        request: group
        for request, group in groups.items()
        if request in repairing
        or all(t["state"] in ("review", "done") and t["checkout"] for t in group)
    }
    by_task = {}
    for request in {t["request_id"] for t in tasks if t["state"] == "review"}:
        for pair in semantics.pending(s, request):
            for tid in (pair["first_task"], pair["second_task"]):
                by_task.setdefault(tid, []).append(pair)
    for task in tasks:
        if task["id"] in by_task:
            task["semantic_pairs"] = by_task[task["id"]]
            if task["mode"] == "write":
                groups.pop(task["request_id"], None)
        if rules := task.pop("report_policy"):
            task.update(json.loads(rules))
            if task["state"] == "review":
                conflicts, waiting = report_contracts.comparisons(s, task)
                task.update(contract_conflicts=conflicts, contract_waiting=waiting)
                if conflicts or waiting:
                    groups.pop(task["request_id"], None)
    for task in tasks:
        review = {
            "round": task.pop("review_round"),
            "review_task_id": task.pop("review_task_id"),
            "state": task.pop("reviewer_state"),
        }
        paused, report_id = task.pop("review_paused"), task.pop("review_report_id")
        if paused:
            review.update(paused=paused, review_report_id=report_id)
        if task.pop("review_enabled"):
            task["code_review"] = review
        task["auto_dispatch"] = scheduler.auto_dispatch(task)
        verdict = task.pop("dependency_verdict")
        task["dependency_review"] = (
            {"report_id": task["report_id"], "verdict": verdict} if verdict else None
        )
        task["depends"] = json.loads(task["depends"])
        if task.get("report"):
            task["report"] = json.loads(task["report"])
        if task["mode"] != "write":
            for field in ("checkout", "approval", "paths", "base_sha"):
                del task[field]
            continue
        task["paths"] = json.loads(task["paths"]) if task["paths"] else []
        if task["approval"] is None and task["state"] == "queued":
            task["approval"] = "needs_scope"
        if task["state"] == "review" or (
            task["request_id"] in repairing and task["state"] not in ("done", "cancelled")
        ):
            task["integration_group"] = groups.get(task["request_id"], [])
    models.enrich(s, tasks)
    return tasks


def _snapshot(s, probes, *, coordinator, detail=None):
    from .feeds import personal_status
    from .operations import metrics

    lead, workers = _sessions(s, probes, coordinator)
    return {
        "version": 1,
        "metrics": metrics(s),
        "limits": limits.current(s),
        "queue_plan": scheduler.allocation(s),
        "syncs": personal_status(s),
        "deliveries": s.rows(
            """SELECT target,event_id,CASE state WHEN 'inbox_pending' THEN 'pending' ELSE state END AS state
               FROM deliveries WHERE state NOT IN ('acked','cancelled') ORDER BY event_id"""
        ),
        "revision": s.revision(),
        "projects": s.projects(),
        "workers": workers,
        "tasks": _tasks(s, not coordinator, detail),
        "conflicts": [
            msg for _, _, msg in conflicts.overlaps(conflicts.registered(s, queued=True))
        ],
        "decisions": decisions(s),
        "coordinator": lead,
        "ideas": s.rows("SELECT * FROM ideas ORDER BY rowid DESC LIMIT 50"),
    }


def status(s, live=False, *, detail=None):
    with _read(s, live) as probes:
        return _status(s, probes, detail)


def panel(s, *, detail=None, request=None, latest=40):
    from . import notifications, recurring, timeline

    with _read(s) as probes:
        target = notifications.target(s)
        data = _status(s, probes, target["task_id"] if target else detail)
        data["integrations"] = _integrations(s, data["tasks"])
        data["notification_target"] = target
        data["notifications"] = notifications.status(s)
        data["recurring"] = recurring.schedules(s)
        data["notify_dir"] = str(s.notify)
        if request:
            data["timeline"] = timeline.read(s, request, latest=latest)
        return data


def _status(s, probes, detail):
    data = _snapshot(s, probes, coordinator=False, detail=detail)
    data["plans"] = [
        r["id"]
        for r in s.rows(
            "SELECT substr(key,6) id FROM metadata WHERE key GLOB 'plan:*' ORDER BY rowid DESC"
        )
    ]
    data["workflows"] = [
        row["request_id"]
        for row in s.rows(
            "SELECT substr(key,10) request_id FROM metadata WHERE key GLOB 'workflow:*' ORDER BY rowid DESC"
        )
    ]
    data["history"] = s.rows("""SELECT e.*,a.display_name,a.id attempt_id FROM events e
           LEFT JOIN event_context c ON c.event_id=e.id
           LEFT JOIN messages m ON m.event_id=e.id
           LEFT JOIN sessions a ON a.id=coalesce(m.sender,c.attempt_id)
           ORDER BY e.id DESC LIMIT 120""")
    data["items"] = s.rows("""WITH ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY source,url ORDER BY updated_at DESC,scope='@me' DESC) AS n
            FROM items)
            SELECT source,scope,external_id,title,url,updated_at FROM ranked WHERE n=1
            ORDER BY CASE WHEN source='clickup' THEN CAST(updated_at AS REAL)/1000
            ELSE CAST(strftime('%s',updated_at) AS INTEGER) END DESC,source,url""")
    return data


def lead_view(s):
    with _read(s) as probes:
        data = _snapshot(s, probes, coordinator=True)
        data["initial_brief"] = s.lead()["brief"]
        return data
