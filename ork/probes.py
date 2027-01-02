"""Run one verification scenario against its selected checkout."""

from pathlib import Path

from . import dev_environment, folders, worktrees
from .common import need
from .probe_files import (
    MAX_LOG,
    _tap,
    _unittest,
    artifact,
    command,
    copy,
    counts,
    fingerprint,
    is_unittest,
    safe,
)

__all__ = [
    "MAX_LOG",
    "_tap",
    "_unittest",
    "artifact",
    "command",
    "copy",
    "counts",
    "execute",
    "fingerprint",
    "is_unittest",
    "safe",
]


def execute(s, task, root, item, result):
    kind = item["kind"]
    if kind == "command":
        return dev_environment.execute(s, root, item, result)
    if kind == "architecture":
        from . import quality

        project = s.project(task["project"])
        source = Path(project["root"])
        base = root.parent / ".baseline"
        if project["kind"] == "git":
            base.mkdir()
            worktrees._git(source, "checkout-index", "--all", f"--prefix={base}/")
            folders._scan(base, set(), checkout=True)
        else:
            folders.prepare(source, result["base_sha"], result["paths"], base)
        check = quality.architecture(base, root, item["rules"])
        state = check["status"]
        return {
            "state": state,
            "exit_code": int(state != "PASS"),
            "actual": safe(check["summary"]),
            "findings": check["findings"],
            "cause": {"PASS": "", "FAIL": "behavior"}.get(state, "environment"),
        }
    if kind == "lab":
        from . import lab

        check = lab.verify(
            s,
            task["id"],
            item["id"],
            root,
            tool_ref=item["tool_ref"],
            verify_run_id=result["run_id"],
        )
        return {
            "state": check["state"],
            "actual": safe(check["actual"]),
            "exit_code": check.get("exit_code"),
            "lab_run_id": check.get("run_id"),
            "lab_report": check["report_path"],
            "build_id": check["build"],
            "steps": check["steps"],
            "cause": {"PASS": "", "FAIL": "behavior"}.get(check["state"], "environment"),
        }
    need(kind == "qa", "Gunakan konfirmasi pengguna untuk skenario manual.")
    from . import browser

    plan = item["plan"]
    report = browser.run(s, s.task(task["id"]), plan, result)
    steps = report["steps"]
    failure = next((step for step in steps if step["state"] != "PASS"), None)
    state = report["state"]
    actual = failure or next(
        (st for st in reversed(steps) if st["action"].startswith("expect_")), steps[-1]
    )
    cause = (
        ""
        if state == "PASS"
        else "behavior"
        if failure and failure["action"].startswith("expect_")
        else "environment"
    )
    if (
        report.get("build_changed")
        or report.get("build_id") != result["content_hash"]
        or not report["screenshots"]
    ):
        state, cause = "ERROR", "environment"
    return {
        "state": state,
        "exit_code": int(state != "PASS"),
        "cause": cause,
        "actual": actual["actual"],
        "build_id": report.get("build_id"),
        "steps": steps,
        "screenshots": report["screenshots"],
        "qa_report": report["report_path"],
    }
