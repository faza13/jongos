"""Resolve reviewed dependencies for assignment and verify independent reviewers."""

import json

from . import evidence
from .common import need
from .review_records import _match
from .snapshots import _write_snapshot


def target(s, task):
    """Validate the same output at reservation, assignment and reviewer submission."""
    if task["mode"] != "read" or task["job"] != "REVIEW":
        return None
    row = s.one(
        """SELECT r.*,a.brief,w.body,v.body previous FROM code_review_rounds r
           JOIN sessions a ON a.id=r.attempt_id JOIN reports w ON w.id=r.report_id
           LEFT JOIN code_review_rounds p ON p.task_id=r.task_id AND p.round=r.round-1
           LEFT JOIN reports v ON v.id=p.review_report_id
           WHERE r.review_task_id=?""",
        task["id"],
        optional=True,
    )
    if not row:
        return None
    parent = s.task(row["task_id"])
    need(
        parent["state"] == "review" and not row["review_report_id"],
        "Putaran review sudah berakhir atau tugas pelaksana tidak lagi siap.",
    )
    dependency_results(s, parent)
    result, payload = _write_snapshot(s, parent, row["report_id"])
    _match(row, parent, result["report_id"], payload)
    if task["attempt_id"]:
        reviewer = s.one(
            """SELECT a.id,a.root,a.base_sha,x.digest FROM sessions a
               JOIN snapshots x ON x.session_id=a.id WHERE a.id=? AND a.active""",
            task["attempt_id"],
        )
        need(
            reviewer["id"] != row["attempt_id"]
            and reviewer["digest"] == row["digest"]
            and reviewer["root"] == result["checkout"]
            and reviewer["base_sha"] == result["base_sha"],
            "Sesi reviewer tidak sesuai. Periksa salinan dan basis pelaksana.",
        )
    return {
        **result,
        "round": row["round"],
        "source": s.project(parent["project"])["root"],
        "digest": row["digest"],
        "brief": row["brief"],
        "report": json.loads(row["body"]),
        "previous_findings": json.loads(row["previous"])["evidence"] if row["previous"] else [],
    }


def dependency_results(s, task):
    early = evidence.reference(s, task)
    if early:
        return [early]
    if task["state"] == "queued":
        target(s, task)
    results = []
    for dep, direct in evidence._dependency_chain(s, task):
        result, _ = evidence._write_result(s, dep, consumer=task["id"])
        if direct:
            results.append(result)
    return results
