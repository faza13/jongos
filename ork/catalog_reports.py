"""Read-only audits and impact proposals. Neither may weaken a pinned test plan."""

import json
import re
import tempfile
from collections import Counter
from contextlib import contextmanager
from fnmatch import fnmatchcase
from pathlib import Path

from . import (
    catalog_data,
    discovery,
    evidence,
    graph,
    integration,
    probe_files,
    snapshots,
    testplan,
)
from .common import need, slug


def _known(s, alias):
    return {
        t["id"]: t for t in [*catalog_data.reviewed(s, alias), *testplan._rules(s, alias)["rules"]]
    }


def _passed(s, run):
    # Historical audits can outlive the checkout. Require the stored evidence, not a live worker.
    artifacts = run.get("artifacts") or {}
    if not run.get("finished_at") or run.get("report_path") not in artifacts:
        return False
    try:
        return all(
            probe_files.artifact(s.home, path) == digest for path, digest in artifacts.items()
        )
    except (OSError, ValueError):
        return False


def _latest(s, alias):
    # A cancellation, broken test or environment error cannot resolve an earlier regression.
    rows = s.sql(
        """SELECT r.body FROM verification_runs r JOIN tasks t ON t.id=r.task_id
           WHERE t.project=? ORDER BY r.rowid DESC""",
        (alias,),
    )
    latest, unresolved = {}, {}
    decided = set()
    for row in rows:
        run = json.loads(row["body"])
        key = run["scenario_id"], run["mode"]
        if key in decided:
            continue
        if run["state"] == "PASS":
            if _passed(s, run):
                decided.add(key)
            else:
                run["state"] = "STALE"
        elif run["state"] == "FAIL" and run.get("cause") != "missing":
            decided.add(key)
            if key in latest:
                unresolved[key] = run
        latest.setdefault(key, run)
    return [*latest.values(), *unresolved.values()]


def _selector(selector, sources):
    if selector.startswith(("#", ".")):
        attr = "id" if selector[0] == "#" else "class"
        pattern = re.compile(rf"""\b{attr}\s*[:=]\s*["'][^"'\n]*?\b{re.escape(selector[1:])}\b""")
        return any(pattern.search(content) for content in sources)
    return any(selector in source for source in sources)


def _skill_issues(root, sources, items, current):
    content = catalog_data._read(root, discovery.SKILL)
    if content is None:
        return [{"kind": "missing_skill", "value": discovery.SKILL}]
    issues = []
    known = {*sources}
    if items:
        known.add(discovery.FEATURES)
    for line, text in enumerate(content.splitlines(), 1):
        for target in re.findall(r"\]\(([^)\s]{1,256})\)", text):
            path = target.partition("#")[0].removeprefix("./")
            if path and ":" not in path and path not in known:
                issues.append({"kind": "broken_link", "line": line, "value": path})
        for ref in re.findall(r"\b[\w.-]+:[\w.-]+@\d+", text):
            if not any(tool.get("tool_ref") == ref for tool in current.values()):
                issues.append({"kind": "stale_tool", "line": line, "value": ref})
    return issues


def audit(s, alias, root):
    report, sources = discovery.scan(root)
    items = catalog_data.mapped(s, alias, root)
    current = _known(s, alias)
    evidence = _latest(s, alias)
    issues = _skill_issues(root, sources, items, current)
    counts = Counter(item["id"] for item in items)
    linked = Counter(e for item in items for e in item["entries"])
    cases = Counter(e for item in items for e in item["scenarios"])
    ui = [
        content
        for path, content in sources.items()
        if Path(path).suffix in {".vue", ".html", ".jsx", ".tsx", ".js", ".ts", ".mjs", ".php"}
        and not path.startswith("tests/")
    ]
    result = []
    for item in items:
        findings = []

        def issue(
            kind,
            value,
            action="Tinjau peta lewat tugas tulis terpisah. Uji ulang sebelum ditutup.",
            findings=findings,
        ):
            findings.append({"kind": kind, "value": value, "next": action})

        if counts[item["id"]] > 1:
            issue("duplicate_id", item["id"])
        for e in item["entries"]:
            if linked[e] > 1:
                issue("duplicate_entry", e)
            if "→" in e and not any(
                e in text for path, text in sources.items() if path.endswith(".md")
            ):
                issue("menu_changed", e, "Bandingkan rute menu dan panduan pengguna.")
        for source in item["sources"]:
            content = sources.get(source["path"])
            if content is None or len(content.splitlines()) < source["line"]:
                issue("broken_source", source)
            elif source.get("test") and source["test"] not in content:
                issue("missing_test", source)
        for selector in item["selectors"]:
            if not _selector(selector, ui):
                issue(
                    "selector_missing",
                    selector,
                    "Periksa kendali alat pada tampilan dan ulangi QA.",
                )
        for scenario in item["scenarios"]:
            if cases[scenario] > 1:
                issue("duplicate_scenario", scenario)
            if scenario not in current:
                issue("missing_scenario", scenario, "Periksa ID tes dan persetujuan versi alat.")
        history = []
        for run in evidence:
            if run["scenario_id"] not in item["scenarios"]:
                continue
            history.append(
                {
                    k: run.get(k)
                    for k in (
                        "run_id",
                        "task_id",
                        "mode",
                        "state",
                        "finished_at",
                        "base_sha",
                        "tool_ref",
                        "scenario_id",
                    )
                }
            )
            if run["state"] == "FAIL" and run.get("cause") == "missing":
                issue("missing_test", run["run_id"], "Periksa nama kasus dan laporan tes.")
            elif run["state"] == "FAIL":
                issue(
                    "regression",
                    run["run_id"],
                    "Tinjau kegagalan produk. Ulangi kasus di versi yang diperbaiki.",
                )
            elif run["state"] in {"TIMEOUT", "ERROR", "STALE", "CANCELLED", "SKIP"}:
                issue(
                    "blocked",
                    run["run_id"],
                    "Periksa lingkungan, versi dan prasyarat alat sebelum menguji ulang.",
                )
        result.append(
            {
                "id": item["id"],
                "source_checked": not bool(report["truncated"]),
                "prerequisites": item["prerequisites"],
                "history": history,
                "prerequisites_verified": False,
                "untested": sorted(
                    set(item["scenarios"])
                    - {r["scenario_id"] for r in history if r["state"] in ("PASS", "FAIL")}
                ),
                "direct_tested": any(
                    r["mode"] == "direct" and r["state"] in ("FAIL", "PASS") for r in history
                ),
                "findings": findings,
            }
        )
    return {
        "project": alias,
        "features": result,
        "unmapped_regressions": [
            {k: run[k] for k in ("scenario_id", "mode", "task_id", "run_id", "state")}
            for run in evidence
            if run["scenario_id"] not in cases
            and run["state"] == "FAIL"
            and run.get("cause") != "missing"
        ],
        "unmapped": discovery.proposals(report["entries"], items),
        "missing_skill": any(i["kind"] == "missing_skill" for i in issues),
        "skill_findings": issues,
        "omitted": report["omitted"],
        "truncated": report["truncated"],
        "notice": "Audit sumber saja. Riwayat tes tidak membuktikan kelulusan versi saat ini. Uji ulang alur terkait.",
    }


@contextmanager
def _versions(s, alias, task_id, request_id, paths):
    need(sum(bool(v) for v in (task_id, request_id, paths)) == 1, "Pilih satu sumber perubahan.")
    if paths:
        need(
            all(not Path(p).is_absolute() and ".." not in Path(p).parts for p in paths),
            "Gunakan path relatif.",
        )
        yield "root", {}, {alias: paths}
    elif task_id:
        task = s.task(slug(task_id))
        need(
            task["project"] == alias and task["mode"] == "write",
            "Pilih tugas tulis dari proyek yang sama.",
        )
        grant = s.one("SELECT * FROM grants WHERE task_id=?", task_id)
        checkout = Path(grant["checkout"])
        result = snapshots.checkout_changes(
            s, task, checkout, grant["base_sha"], json.loads(grant["paths"])
        )
        need(result["ok"], "Cakupan atau salinan berubah.")
        yield "checkout", {alias: checkout}, {alias: result["changed_files"]}
    else:
        group = evidence.write_group(s, slug(request_id))
        need(any(t["project"] == alias for t in group), "Proyek tidak ada dalam kelompok.")
        digest = evidence.group_digest(s, group)
        with tempfile.TemporaryDirectory(dir=s.home) as directory:
            base = Path(directory)
            tasks = integration._assemble(s, group, base)
            integration.verify_sources(s, tasks)
            files = {}
            for t in tasks:
                files.setdefault(t["project"], []).extend(t["files"])
            yield "integration", {a: base / a for a in files}, files
            need(
                digest == evidence.group_digest(s, evidence.write_group(s, request_id)),
                "Kelompok berubah.",
            )


def impact(s, alias, *, task_id=None, request_id=None, paths=None, projects=None):
    s.project(alias)
    with _versions(s, alias, task_id, request_id, paths) as (version, roots, changes):
        scope = sorted(set(changes).union(projects or []))
        report = graph.inspect_projects(s, scope, roots=roots)
        related = []
        routes = []
        for row in report["edges"]:
            if row["path"] in changes.get(row["project"], []):
                related.append(row)
                if row["kind"] in ("defines", "calls"):
                    endpoint = row["target"].removeprefix("endpoint:").removeprefix("ANY ")
                    routes.append(graph._impact(endpoint))
        for row in report["edges"]:
            if (
                row["kind"] in ("defines", "calls")
                and any(
                    graph._matches(route, row["target"].removeprefix("endpoint:"))
                    for route in routes
                )
                and row not in related
            ):
                related.append(row)
        suggested = {}
        wider = []
        for project in scope:
            items = catalog_data.mapped(s, project, roots.get(project, s.project(project)["root"]))
            tools = _known(s, project)
            wider.extend({"project": project, "id": name} for name in tools)
            locations = [row for row in related if row["project"] == project]
            for path in changes.get(project, []):
                if not any(row["path"] == path for row in locations):
                    locations.append(
                        {"project": project, "kind": "changed", "path": path, "line": None}
                    )
            for location in locations:
                path = location["path"]
                linked = {
                    f["id"]: f
                    for f in items
                    if any(ref["path"] == path for ref in f["sources"])
                    or (
                        "target" in location
                        and location["target"].removeprefix("endpoint:") in f["entries"]
                    )
                }
                matched = {
                    scenario: f["id"] for f in linked.values() for scenario in f["scenarios"]
                }
                for scenario, tool in tools.items():
                    if tool.get("feature") in linked or any(
                        fnmatchcase(path, p) for p in tool.get("paths", [])
                    ):
                        matched.setdefault(scenario, tool.get("feature"))
                for scenario, feature in matched.items():
                    suggestion = suggested.setdefault(
                        (project, scenario),
                        {
                            "project": project,
                            "id": scenario,
                            "reviewed": scenario in tools,
                            "feature": feature,
                            "locations": [],
                            "reason": "Pemanggil atau penyedia terkait dengan file yang berubah.",
                        },
                    )
                    suggestion["locations"].append(location)
        return {
            "project": alias,
            "version": version,
            "changes": changes,
            "suggestions": list(suggested.values()),
            "wider_suite": wider,
            "truncated": report["truncated"],
            "omitted": report["omitted"],
            "limitations": [
                *report["limitations"],
                "Rute terhapus dan pemanggil dinamis bisa terlewat. Tinjau wider_suite dan pertahankan tes wajib.",
            ],
            "edges": related,
        }
