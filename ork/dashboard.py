import json
import re
import subprocess
from pathlib import Path

from . import hc, limits
from .store import clean, uid


def idea(s, text):
    with s.tx():
        ident = uid("i")
        s.sql("INSERT INTO ideas(id,text) VALUES(?,?)", (ident, clean(text, 1000)))
        s.event(None, "idea", ident, "lead")
    return {"id": ident}


def _session(s, a, live):
    d = {}
    if live and a["terminal"]:
        try:
            d = hc.call("get", a["terminal"]) or {}
        except (OSError, ValueError, subprocess.SubprocessError):
            d = {"status": {"state": "unknown"}}
    status = (d.get("status") or {}).get("state", "unknown")
    if any(r.get("state") == "blocked" for r in (d.get("records") or {}).values()):
        status = "blocked"
    return {
        "terminal": a["terminal"],
        "verified": hc.verified(s, a, d),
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
            d.id AS decision_id,p.root AS project_root
        FROM sessions a
        LEFT JOIN tasks t ON t.id=a.task_id AND t.attempt_id=a.id
        LEFT JOIN projects p ON p.alias=t.project
        LEFT JOIN decisions d ON d.task_id=t.id AND d.attempt_id=a.id AND d.status='open'
        WHERE a.active AND (a.task_id IS NULL OR t.id IS NOT NULL)
        ORDER BY a.rowid,d.rowid""")
    seen = set()
    for a in rows:
        if a["decision_id"]:
            data["decisions"].append(
                {"id": a["decision_id"], "task_id": a["task_id"], "status": "open"}
            )
        if a["id"] in seen:
            continue
        seen.add(a["id"])
        row, _ = _session(s, a, True)
        row["created_ms"] = a["created_ms"]
        if not row["verified"]:
            row["status"] = "unknown"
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


def status(s, live=False):
    workers = []
    lead = None
    for a in s.rows("SELECT * FROM sessions WHERE active"):
        row, d = _session(s, a, live)
        valid = row["verified"]
        row["launch_access"] = hc.launch_access(d) if valid else "unknown"
        row["runtime_current"] = hc.current_runtime(d) if valid else None
        if a["task_id"]:
            task = s.task(a["task_id"])
            row.update(
                project=task["project"],
                job=task["job"],
                brief_revision=a["brief_rev"],
                acknowledged_revision=a["ack"],
            )
            row["steering"] = s.one(
                """SELECT st.message_id,st.revision,st.event_id,d.state FROM steering st
                   JOIN deliveries d ON d.event_id=st.event_id AND d.target=st.attempt_id
                   WHERE st.attempt_id=? ORDER BY st.revision DESC LIMIT 1""",
                a["id"],
                optional=True,
            )
            workers.append(row)
        else:
            row["root"] = a["root"]
            if (
                valid
                and not row["runtime_current"]
                and a["registered"]
                and row["status"] in ("idle", "done")
                and d.get("turn")
                and not d.get("records")
            ):
                row["refresh_target"] = f"{a['id']}/{d['turn']}"
            lead = row
    tasks = s.rows("""SELECT t.*,a.terminal,a.display_name,r.id report_id,r.body report,
        q.priority,q.error queue_error,dr.verdict dependency_verdict FROM tasks t
        LEFT JOIN sessions a ON t.attempt_id=a.id LEFT JOIN reports r ON a.id=r.attempt_id
        LEFT JOIN schedules q ON t.id=q.task_id AND t.revision=q.revision
        LEFT JOIN dependency_reviews dr ON dr.task_id=t.id AND dr.report_id=r.id
        ORDER BY t.updated_at DESC,t.rowid DESC LIMIT 250""")
    groups = {}
    for task in tasks:
        task["auto_dispatch"] = task["priority"] is not None and not task["queue_error"]
        verdict = task.pop("dependency_verdict")
        task["dependency_review"] = (
            {"report_id": task["report_id"], "verdict": verdict} if verdict else None
        )
        if task["mode"] == "write":
            grant = s.one("SELECT * FROM grants WHERE task_id=?", task["id"], optional=True)
            task["checkout"] = grant and grant["checkout"]
            task["approval"] = (
                grant["approval"]
                if grant
                else ("needs_scope" if task["state"] == "queued" else None)
            )
            task["paths"] = json.loads(grant["paths"]) if grant else []
            task["base_sha"] = grant and grant["base_sha"]
            if task["state"] == "review":
                request = task["request_id"]
                if request not in groups:
                    rows = s.rows(
                        """SELECT t.project,t.state,g.checkout FROM tasks t
                        LEFT JOIN grants g ON g.task_id=t.id
                        WHERE request_id=? AND mode='write' AND state!='cancelled'
                        ORDER BY project,t.id""",
                        request,
                    )
                    groups[request] = (
                        rows
                        if len(rows) > 1
                        and all(
                            row["state"] in ("review", "done") and row["checkout"] for row in rows
                        )
                        else []
                    )
                task["integration_group"] = groups[request]
        task["depends"] = json.loads(task["depends"])
        if task["report"]:
            task["report"] = json.loads(task["report"])
    decisions = s.rows("SELECT * FROM decisions ORDER BY status='open' DESC,rowid DESC LIMIT 200")
    for d in decisions:
        d["options"] = json.loads(d["options"])
    from .feeds import personal_status
    from .operations import metrics

    return {
        "version": 1,
        "metrics": metrics(s),
        "limits": limits.current(s),
        "syncs": personal_status(s),
        "deliveries": s.rows(
            "SELECT target,event_id,state FROM deliveries WHERE state NOT IN ('acked','cancelled') ORDER BY event_id"
        ),
        "revision": s.revision(),
        "projects": s.projects(),
        "workers": workers,
        "tasks": tasks,
        "decisions": decisions,
        "coordinator": lead,
        "history": s.rows("""SELECT e.*,a.display_name FROM events e
           LEFT JOIN tasks t ON t.id=e.task_id LEFT JOIN sessions a ON a.id=t.attempt_id
           ORDER BY e.id DESC LIMIT 120"""),
        "ideas": s.rows("SELECT * FROM ideas ORDER BY rowid DESC LIMIT 50"),
        "items": s.rows("""WITH ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY source,url ORDER BY updated_at DESC,scope='@me' DESC) AS n
            FROM items)
            SELECT source,scope,external_id,title,url,updated_at FROM ranked WHERE n=1
            ORDER BY CASE WHEN source='clickup' THEN CAST(updated_at AS REAL)/1000
            ELSE unixepoch(updated_at) END DESC,source,url"""),
    }


def lead_view(s):
    data = status(s, True)
    data["initial_brief"] = s.lead()["brief"]
    data.pop("items")
    data.pop("history")
    for t in data["tasks"]:
        t.pop("report")
    return data
