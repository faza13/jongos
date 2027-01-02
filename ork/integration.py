"""Run an operator's commands against one temporary tree per project."""

import json
import shutil
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

from . import (
    auto_scenarios,
    behavior,
    catalog_data,
    checkouts,
    conflicts,
    diff_files,
    diff_publish,
    e2e_browser,
    e2e_plan,
    e2e_regressions,
    evidence,
    folders,
    integration_review,
    integration_runner,
    scheduler,
    workflow,
    worktrees,
)
from .common import clean, encode, need, now, slug, uid, unique_keys


def add_commands(commands):
    parser = commands.add_parser("integration", help="Uji hasil beberapa tugas tulis bersama")
    actions = parser.add_subparsers(dest="action", required=True)
    start = actions.add_parser("run", help="Jalankan satu perintah per proyek di salinan sementara")
    start.add_argument("request")
    start.add_argument("plan", help="File JSON berisi alias dan larik argumen")
    start.add_argument("--timeout", type=int, default=300, help="Detik per perintah, 1 sampai 3600")
    start.add_argument(
        "--max-repairs",
        type=int,
        default=0,
        help="Izinkan 1 sampai 5 putaran perbaikan untuk workflow ini",
    )
    for action, help_text in (
        ("heal", "Jadwalkan revisi untuk tahap yang gagal"),
        ("refresh", "Uji ulang dengan izin katalog terbaru"),
        ("retest", "Uji ulang perbaikan yang sudah siap"),
        ("allow", "Izinkan satu perbaikan lagi untuk hasil FAIL otomatis yang kehabisan jatah"),
    ):
        parser = actions.add_parser(action, help=help_text, description=help_text)
        parser.add_argument("request")
        parser.add_argument("run_id")
        if action == "heal":
            parser.add_argument("stage")
            parser.add_argument("diagnosis")
    policy = actions.add_parser(
        "reviewer", help="Delegasikan konfirmasi kepada Claudia dan reviewer"
    )
    policy.add_argument("project")
    options = policy.add_mutually_exclusive_group()
    options.add_argument("--enable", metavar="TOOL_REF", help="Ikat izin ke tool_ref katalog aktif")
    options.add_argument("--disable", action="store_true", help="Nonaktifkan reviewer proyek")
    actions.add_parser("auto", help="Lanjutkan tes gabungan dari katalog").add_argument("request")
    actions.add_parser("status", help="Lihat riwayat tes").add_argument("request")


def handle(s, a):
    if a.action == "reviewer":
        return integration_review.policy(s, a.project, enable=a.enable, disable=a.disable)
    if a.action == "auto":
        return advance(s, a.request, background=False)
    if a.action == "status":
        return status(s, a.request)
    if a.action == "allow":
        return allow(s, a.request, a.run_id)
    if a.action == "heal":
        return heal(s, a.request, a.run_id, a.stage, a.diagnosis)
    if a.action == "refresh":
        return refresh(s, a.request, a.run_id, background=False)
    if a.action == "retest":
        return retest(s, a.request, a.run_id)
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    return run(s, a.request, plan, timeout=a.timeout, max_repairs=a.max_repairs)


def status(s, request_id):
    rows = s.rows(
        "SELECT body FROM integration_runs WHERE request_id=? ORDER BY rowid", slug(request_id)
    )
    runs = [json.loads(r["body"]) for r in rows]
    result = {"request_id": request_id, "runs": runs, "confirmed": confirmed(s, request_id)}
    if runner := integration_runner.pending(s, request_id, runs[-1] if runs else None):
        result["runner"] = runner
    if runs and runs[-1]["state"] == "PASS":
        result["reviewers"] = integration_review.reviewers(s, runs[-1])
        result["delegated"] = integration_review.delegated(s, runs[-1])
    return result


def latest(s, request_id):
    row = s.one(
        "SELECT body FROM integration_runs WHERE request_id=? ORDER BY rowid DESC LIMIT 1",
        request_id,
        optional=True,
    )
    return json.loads(row["body"]) if row else None


def approved(s, group):
    """One operator-approved command per project, independent of agent instructions."""
    commands = {}
    for alias in sorted({task["project"] for task in group}):
        tool = next((t for t in catalog_data.reviewed(s, alias) if t.get("integration")), None)
        need(tool, f"Belum ada izin tes gabungan untuk {alias}. Periksa katalog proyek.")
        commands[alias] = {
            "ref": tool["tool_ref"],
            **{k: tool[k] for k in ("behavior", "e2e") if k in tool},
            "argv": tool["argv"],
            "timeout": tool.get("timeout", 300),
        }
    return commands


def advance(s, request_id, *, background=True, coordinator=None):
    """A retry (including after MCP restart) must never grant a fresh repair budget."""
    previous = latest(s, slug(request_id))
    if previous:
        if coordinator and needs_review(s, previous):
            with s.tx():
                current = latest(s, request_id)
                if current != previous or not needs_review(s, current):
                    return current
                group = evidence.write_group(s, request_id)
                integration_review.validate(s, current, group, coordinator)
                check_approval(s, current)
                verify_sources(s, current["tasks"])
                need(evidence.group_digest(s, group) == current["digest"], "Bukti berubah.")
                integration_review.enqueue(s, current, coordinator)
            scheduler.drain(s)
            return current
        if previous.get("automatic") and (previous.get("repair") or extended(s, previous)):
            return retest(
                s, request_id, previous["id"], background=background, coordinator=coordinator
            )
        return previous
    group = evidence.write_group(s, request_id)
    need(
        len(group) > 1 and all(t["state"] == "review" for t in group),
        "Tunggu semua laporan tulis sebelum tes gabungan.",
    )
    need(not confirmed(s, request_id), "Tes gabungan sudah dikonfirmasi.")
    commands = approved(s, group)
    return run(
        s,
        request_id,
        {alias: c["argv"] for alias, c in commands.items()},
        max_repairs=2,
        coordinator=coordinator,
        background=background,
        automatic=commands,
    )


def confirmed(s, request_id):
    return bool(s.sql("SELECT 1 FROM integrations WHERE request_id=?", (request_id,)).fetchone())


def save_confirmation(s, request_id, digest, checks, run=None):
    """Called inside the transaction that validated the result and its source."""
    s.sql(
        "INSERT OR REPLACE INTO integrations VALUES (?,?,?,?)",
        (request_id, digest, checks, now()),
    )
    s.event(None, "integration", request_id + " · " + checks, "lead", request_id=request_id)
    if run and run.get("e2e"):
        need(integration_review.full_pass(run), "Bukti e2e tidak lengkap.")
        e2e_regressions.promote(s, run)


def require_delivery(s, run, digest):
    need(
        run and run["digest"] == digest and integration_review.full_pass(run),
        "Pengiriman Claudia memerlukan tes gabungan terbaru dengan seluruh cek PASS.",
    )
    check_approval(s, run)
    required = set(run.get("required_reviewers", run.get("reviewers", {})))
    if required:
        need(
            run.get("confirmed_by")
            and set(run.get("reviewers", {})) == set(run.get("review_reports", {})) == required
            and all(
                row["state"] == "done"
                and row["passed"]
                and run["review_reports"][row["project"]] == row["report_id"]
                for row in integration_review.reviewers(s, run)
            ),
            "Tunggu konfirmasi Claudia dan reviewer tes gabungan.",
        )


def refresh(s, request_id, run_id, *, coordinator=None, background=True):
    """Start a child run using only the operator's current catalog."""
    previous = latest(s, slug(request_id))
    run_id = slug(run_id)
    if previous and previous["parent"] == run_id and previous.get("refreshed_from"):
        return previous
    need(
        previous
        and previous["id"] == run_id
        and previous.get("automatic")
        and previous["state"] in ("FAIL", "PASS", "STALE", "ERROR"),
        "Pilih hasil otomatis terbaru yang sudah selesai.",
    )
    commands = approved(s, previous["tasks"])
    need(commands != previous["automatic"], "Izin katalog belum berubah.")
    return run(
        s,
        request_id,
        {alias: rule["argv"] for alias, rule in commands.items()},
        parent=run_id,
        automatic=commands,
        background=background,
        max_repairs=previous["repairs_left"],
        refresh_from=previous,
        coordinator=coordinator,
    )


def needs_review(s, run):
    return (
        not run.get("reviewers")
        and integration_review.delegated(s, run)
        and not confirmed(s, run["request_id"])
    )


def pending(s):
    rows = s.rows("""SELECT request_id FROM tasks t
        WHERE mode='write' AND state!='cancelled'
        AND NOT EXISTS (SELECT 1 FROM integrations i WHERE i.request_id=t.request_id)
        GROUP BY request_id HAVING count(*)>1 AND min(state='review')
        AND min(EXISTS (SELECT 1 FROM project_tools p, json_each(p.body) tool
            WHERE p.project=t.project AND json_extract(tool.value,'$.integration')=1))
        ORDER BY max(updated_at)""")
    for row in rows:
        request = row["request_id"]
        last = latest(s, request)
        if integration_runner.pending(s, request, last):
            continue
        if (
            not last
            or needs_review(s, last)
            or (last.get("automatic") and (last.get("repair") or extended(s, last)))
        ):
            yield request


def check_approval(s, result):
    if commands := result.get("automatic"):
        need(
            approved(s, result["tasks"]) == commands,
            "Izin tes gabungan berubah. Tinjau katalog lalu gunakan refresh_integration_approval.",
        )


def _assemble(s, group, base, *, pending_qa=None):
    scopes = []
    projects = {}
    tasks = []
    for task in group:
        alias = task["project"]
        project = s.project(alias)
        grant = s.one("SELECT * FROM grants WHERE task_id=?", task["id"])
        view = {"files": [], "violations": []}
        edits = diff_publish.inspect_edits(s, task, grant, project, view)
        need(not view["violations"], " ".join(view["violations"]))
        paths = json.loads(grant["paths"])
        scopes.append((task["id"], project["root"], paths))
        if alias not in projects:
            projects[alias] = (project, grant["base_sha"], paths, [])
        need(projects[alias][1] == grant["base_sha"], "Basis tugas berbeda.")
        projects[alias][3].extend(edits)
        report = s.one(
            "SELECT id FROM reports WHERE attempt_id=?",
            task["attempt_id"],
            optional=task["id"] == pending_qa,
        )
        tasks.append(
            {
                "task_id": task["id"],
                "project": alias,
                "base_sha": grant["base_sha"],
                "revision": task["revision"],
                "report_id": report and report["id"],
                "files": [e.path for e in edits],
            }
        )
    for _, _, message in conflicts.overlaps(scopes):
        raise ValueError(message)
    for alias, (project, sha, paths, edits) in projects.items():
        root = Path(project["root"])
        dest = base / alias
        if project["kind"] == "folder":
            folders.prepare(root, sha, paths, dest)
        else:
            dest.mkdir()
            worktrees._git(root, "checkout-index", "--all", f"--prefix={dest}/")
            folders._scan(dest, set(), checkout=True)
        for edit in edits:
            path = dest / edit.path
            if edit.after is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(edit.after.data)
                path.chmod(edit.after.mode)
    return tasks


def _execute(base, project, argv, timeout, active=None):
    from . import probe_files

    result = probe_files.command(
        base / project,
        {"argv": argv, "timeout": timeout, "integration": True, "behavior": active},
        environment={
            "ORK_INTEGRATION_ROOT": str(base),
            **(behavior.environment(active) if active else {}),
        },
    )
    if active:
        observation = result.setdefault(
            "behavior", {"state": "ERROR", "error": "Tes tidak berjalan."}
        )
        if result["state"] == "PASS":
            result["state"] = observation["state"]
    return {
        **({"behavior": result["behavior"]} if active else {}),
        **({"suite_size": result["suite_size"]} if "suite_size" in result else {}),
        "project": project,
        "argv": argv,
        "state": result["state"],
        "exit_code": result["exit_code"],
        "timeout": timeout,
        "output": result.get("log", result["actual"]),
        "truncated": result.get("truncated", False),
        **({"counts": result["counts"]} if "counts" in result else {}),
    }


def verify_sources(s, tasks):
    bases = {t["project"]: t["base_sha"] for t in tasks}
    for alias, sha in bases.items():
        project = s.project(alias)
        need(
            s.project_base(alias) == sha
            and (project["kind"] != "git" or not worktrees._changes(Path(project["root"]))),
            f"Basis sumber {alias} berubah. Periksa perubahan lokal.",
        )


def run(
    s,
    request_id,
    plan,
    *,
    timeout=300,
    max_repairs=0,
    parent=None,
    background=False,
    automatic=None,
    refresh_from=None,
    coordinator=None,
    runner=None,
):
    need(
        type(max_repairs) is int and 0 <= max_repairs <= 5, "Gunakan 0 sampai 5 putaran perbaikan."
    )
    if max_repairs and not automatic:
        workflow._load(s, request_id)
    group = evidence.write_group(s, slug(request_id))
    need(len(group) > 1, "Tes gabungan perlu beberapa tugas tulis.")
    need(type(timeout) is int and 1 <= timeout <= 3600, "Gunakan batas waktu 1 sampai 3600 detik.")
    need(
        isinstance(plan, dict) and set(plan) == {t["project"] for t in group},
        "Berikan satu perintah untuk setiap alias proyek tulis.",
    )
    for argv in plan.values():
        need(
            isinstance(argv, list)
            and argv
            and all(isinstance(v, str) and v and "\0" not in v for v in argv),
            "Gunakan larik argumen per proyek.",
        )
        clean(" ".join(argv), 8000)
    if automatic and coordinator is not None:
        return _schedule_run(
            s, request_id, coordinator, group, automatic, parent, refresh_from, max_repairs
        )
    digest = evidence.group_digest(s, group)
    folder = tempfile.TemporaryDirectory(prefix="integration-", dir=s.home)
    try:
        base = Path(folder.name)
        tasks = _assemble(s, group, base)
        flow = workflow._load(s, request_id, optional=True)
        stages = {tid: name for name, tid in flow["tasks"].items()} if flow else {}
        for task in tasks:
            task["stage"] = stages.get(task["task_id"], task["task_id"])
        need(
            evidence.group_digest(s, evidence.write_group(s, request_id)) == digest,
            "Hasil berubah saat menyiapkan tes.",
        )
        result = {
            "id": uid("run-"),
            "request_id": request_id,
            "digest": digest,
            "parent": parent,
            "repairs_left": max_repairs,
            "started": now(),
            "tasks": tasks,
            "timeout": timeout,
            "checks": [],
            "state": "RUNNING",
        }
        if automatic:
            result["automatic"] = automatic
            generated = auto_scenarios.discover(base, tasks, automatic)
            if generated:
                result["generated_scenarios"] = generated
            for alias, rule in automatic.items():
                if "e2e" in rule:
                    result.setdefault("e2e", {})[alias] = e2e_plan.prepare(
                        base, tasks, alias, rule["e2e"]
                    )
                    e2e_regressions.attach(s, alias, rule["e2e"], result["e2e"][alias])
            result["timeout"] = max(command["timeout"] for command in automatic.values())
        with s.tx():
            current = evidence.write_group(s, request_id)
            need(
                current == group and all(t["state"] == "review" for t in current),
                "Jalankan tes sebelum review akhir dan setelah semua laporan siap.",
            )
            verify_sources(s, tasks)
            previous = latest(s, request_id)
            if runner:
                sid, tid, spec = runner
                need(
                    not s.one(
                        "SELECT 1 FROM metadata WHERE key=?", "worker_refresh:" + sid, optional=True
                    ),
                    "Pembaruan worker sedang berlangsung.",
                )
                integration_runner.validate(s, sid, s.task(tid), spec, current, previous, digest)
                result.update(runner_task_id=tid, runner_attempt_id=sid)
            else:
                queued = integration_runner.pending(s, request_id, previous)
                need(not queued or queued["state"] == "BLOCKED", "Tunggu agen tes gabungan.")
            if automatic:
                check_approval(s, result)
                need(
                    plan == {alias: rule["argv"] for alias, rule in automatic.items()},
                    "Perintah tes berbeda dari izin katalog.",
                )
                need(not confirmed(s, request_id), "Tes gabungan sudah dikonfirmasi.")
                if not parent:
                    need(not previous, "Tes sudah dimulai. Periksa riwayat tes.")
            if refresh_from:
                need(previous == refresh_from, "Putaran tes sudah berubah.")
                result["refreshed_from"] = {
                    alias: rule["ref"] for alias, rule in previous["automatic"].items()
                }
                result["refreshed_by"] = spec["coordinator"] if runner else "operator"
            if refresh_from and not previous.get("repair") and not extended(s, previous):
                need(previous["digest"] == digest, "Hasil atau kelompok tugas berubah.")
            elif parent:
                if refresh_from:
                    result["repairs_left"] -= 1
                    need(result["repairs_left"] >= 0, "Batas perbaikan tercapai.")
                need(
                    previous
                    and previous["id"] == parent
                    and (
                        (
                            previous.get("repair")
                            and previous["repair"]["group"] == [task["task_id"] for task in tasks]
                        )
                        or extended(s, previous)
                    ),
                    "Hasil atau kelompok tugas berubah. Periksa riwayat tes.",
                )
                if automatic and not refresh_from:
                    auto_scenarios.pin(generated, previous)
                    for alias, old in previous.get("e2e", {}).items():
                        current_plan = result.get("e2e", {}).get(alias)
                        need(
                            current_plan
                            and current_plan["plan_sha256"] == old["plan_sha256"]
                            and old["targets"].keys() <= current_plan["targets"].keys(),
                            "Masukan atau target e2e berubah.",
                        )
                    for rule in automatic.values():
                        if spec := rule.get("behavior"):
                            before = behavior.plan(spec, previous["tasks"])
                            after = behavior.plan(spec, tasks)
                            need(
                                not before
                                or (after and before["targets"].keys() <= after["targets"].keys()),
                                "Target perilaku hilang dari tes ulang. Periksa hasil revisi.",
                            )
                if not previous.get("repair"):
                    original = {t["task_id"] for t in previous["tasks"]}
                    need(
                        evidence.group_digest(s, [t for t in current if t["id"] in original])
                        == previous["digest"],
                        "Hasil awal berubah sebelum tes tambahan.",
                    )
                    result["additional_tasks"] = sorted(
                        t["id"] for t in current if t["id"] not in original
                    )
            s.sql("DELETE FROM integrations WHERE request_id=?", (request_id,))
            s.sql(
                "INSERT INTO integration_runs VALUES(?,?,?)",
                (result["id"], request_id, encode(result)),
            )
            s.event(
                None, "integration_start", f"{request_id} · {result['id']}", request_id=request_id
            )
        if background:
            started = json.loads(encode(result))
            Thread(
                target=_background, args=(type(s), s.home, folder, result, plan), daemon=False
            ).start()
            return started
    except BaseException:
        folder.cleanup()
        raise
    return _finish(s, folder, result, plan)


def _background(open_store, home, folder, result, plan):
    with closing(open_store(home)) as store:
        _finish(store, folder, result, plan)


def _target_digests(root, targets):
    hashes = {}
    for target in targets:
        file = diff_files._file(root, target)
        need(file is not None, "Target perilaku hilang dari salinan gabungan.")
        hashes[target] = file.digest()
    return hashes


def _finish(s, folder, result, plan):
    request_id = result["request_id"]
    try:
        with folder as path:
            root = Path(path)
            for alias, scenario in result.get("e2e", {}).items():
                check_approval(s, result)
                tool = result["automatic"][alias]
                with tempfile.TemporaryDirectory(dir=s.home, prefix="e2e-") as tmp:
                    for project in (alias, tool["e2e"]["frontend"]):
                        shutil.copytree(root / project, Path(tmp) / project, symlinks=True)
                    try:
                        e2e_browser.run(Path(tmp), alias, tool, scenario)
                    except (OSError, ValueError, subprocess.SubprocessError):
                        scenario.update(state="ERROR")
                        raise
            comparisons = {
                alias: behavior.plan(rule["behavior"], result["tasks"])
                for alias, rule in result.get("automatic", {}).items()
                if "behavior" in rule
            }
            generated = result.get("generated_scenarios", [])
            targets = {p for test in comparisons.values() if test for p in test["targets"]}
            targets.update(p for test in generated for p in test["targets"])
            baseline = _target_digests(root, targets)
            prepared = {alias: auto_scenarios.prepare(root, alias, generated) for alias in plan}
            measurements = {}
            for alias, argv in plan.items():
                check_approval(s, result)
                rule = result.get("automatic", {}).get(alias, {})
                active = comparisons.get(alias)
                need(
                    _target_digests(root, baseline) == baseline,
                    "Isi target perilaku berubah sebelum tes.",
                )
                check = _execute(
                    Path(path), alias, argv, rule.get("timeout", result["timeout"]), active
                )
                need(
                    _target_digests(root, baseline) == baseline,
                    "Isi target perilaku berubah saat tes.",
                )
                if active:
                    check["behavior"]["files_sha256"] = {p: baseline[p] for p in active["targets"]}
                elif alias in comparisons:
                    check["behavior"] = {"state": "INACTIVE"}
                result["checks"].append(check)
                if prepared[alias] and check["state"] == "PASS":
                    need(
                        check.get("suite_size", 0) > 1,
                        "Tes otomatis harus berjalan bersama tes proyek.",
                    )
                    measurements.update(auto_scenarios.collect(prepared[alias]))
            if generated and all(c["state"] == "PASS" for c in result["checks"]):
                auto_scenarios.compare(generated, measurements, baseline)
        states = {check["state"] for check in result["checks"]}
        states.update(item["state"] for item in result.get("e2e", {}).values())
        states.update(scenario["state"] for scenario in generated if "state" in scenario)
        result["state"] = (
            "ERROR"
            if states - {"PASS", "FAIL"} or not states
            else "FAIL"
            if "FAIL" in states
            else "PASS"
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        result.update(state="ERROR", error=str(exc))
    with s.tx():
        try:
            check_approval(s, result)
            verify_sources(s, result["tasks"])
            group = evidence.write_group(s, request_id)
            if evidence.group_digest(s, group) != result["digest"] or [
                (t["id"], t["revision"]) for t in group
            ] != [(t["task_id"], t["revision"]) for t in result["tasks"]]:
                result["state"] = "STALE"
        except (ValueError, OSError, subprocess.SubprocessError):
            result["state"] = "STALE"
        result["finished"] = now()
        if result["state"] == "PASS" and not integration_review.full_pass(result):
            result["state"] = "ERROR"
        if result.get("runner_task_id"):
            integration_runner.finish(s, result)
        if result.get("automatic") and result["state"] == "PASS":
            projects = sorted(
                {
                    t["project"]
                    for t in result["tasks"]
                    if t["files"] and s.project(t["project"])["kind"] == "git"
                }
            )
            if projects:
                result["git_projects"] = projects
                result["required_reviewers"] = integration_review.enabled_projects(s, result)
        s.sql("UPDATE integration_runs SET body=? WHERE id=?", (encode(result), result["id"]))
        if result["state"] != "STALE":
            for alias, observation in result.get("e2e", {}).items():
                if observation.get("state") in ("PASS", "FAIL"):
                    s.event(
                        None,
                        "behavior_check",
                        f"E2E {alias} · {observation['state']} · {observation['mismatches']}/{observation['cases']} berbeda · {result['id']}",
                        request_id=request_id,
                        detail={
                            "run_id": result["id"],
                            "project": alias,
                            "generated": True,
                            "e2e": True,
                            **observation,
                        },
                    )
            for scenario in result.get("generated_scenarios", []):
                if "state" in scenario:
                    s.event(
                        None,
                        "behavior_check",
                        f"Skenario otomatis · {scenario['state']} · {scenario['mismatches']}/{scenario['cases']} berbeda · {result['id']}",
                        request_id=request_id,
                        detail={"run_id": result["id"], "generated": True, **scenario},
                    )
            for check in result["checks"]:
                if observed := check.get("behavior"):
                    s.event(
                        None,
                        "behavior_check",
                        f"{check['project']} · {observed['state']} · {result['id']}",
                        request_id=request_id,
                        detail={"run_id": result["id"], "project": check["project"], **observed},
                    )
        summary = f"{request_id} · {result['id']} · {result['state']}"
        if result["state"] == "FAIL":
            max_repairs = result["repairs_left"]
            summary += (
                f" · Sisa perbaikan {max_repairs}"
                if max_repairs
                else " · Berhenti. Batas perbaikan tercapai."
            )
        s.event(
            None,
            "integration_result",
            summary,
            None
            if result.get("git_projects") or integration_review.delegated(s, result)
            else "lead",
            request_id=request_id,
            detail={"checks": [f"{c['project']} · {c['state']}" for c in result["checks"]]},
        )
        if result.get("git_projects") and not result["required_reviewers"]:
            save_confirmation(
                s,
                request_id,
                result["digest"],
                f"Tes gabungan PASS · {result['id']} · otomatis",
                run=result,
            )
    return result


def allow(s, request_id, run_id, *, coordinator=None, diagnosis=None):
    """Grant a single extra round, bound to the exhausted automatic failure."""
    with s.tx():
        if coordinator is not None:
            lead = s.lead()
            need(lead and lead["id"] == coordinator, "Sesi Claudia berubah.")
            diagnosis = clean(diagnosis, 1000)
            need(len(diagnosis.split()) >= 3, "Jelaskan penyebab berdasarkan bukti tes.")
        run = latest(s, slug(request_id))
        need(
            run and run["id"] == slug(run_id) and run.get("automatic") and run["state"] == "FAIL",
            "Pilih hasil FAIL otomatis terbaru.",
        )
        need(not confirmed(s, request_id), "Tes gabungan sudah dikonfirmasi.")
        if run.get("repair_granted_at"):
            return run
        need(
            run["repairs_left"] == 0 and not run.get("repair"),
            "Masih ada jatah atau perbaikan yang sedang berjalan.",
        )
        check_approval(s, run)
        verify_sources(s, run["tasks"])
        group = evidence.write_group(s, request_id)
        original = {t["task_id"] for t in run["tasks"]}
        tested = [t for t in group if t["id"] in original]
        need(
            all(t["state"] == "review" for t in group)
            and matches_tasks(s, run, require_addition=False)
            and evidence.group_digest(s, tested) == run["digest"],
            "Hasil atau kelompok tugas berubah. Periksa laporan dan izin tugas.",
        )
        run.update(repairs_left=1, repair_granted_at=now())
        if coordinator is not None:
            run.update(repair_granted_by=coordinator, repair_diagnosis=diagnosis)
            summary = f"Claudia menambah satu perbaikan. {diagnosis}"
        else:
            summary = (
                "Pengguna mengizinkan satu perbaikan tambahan. "
                "Periksa integration_status dan keputusan Inbox. Izin file tetap sama."
            )
        s.sql("UPDATE integration_runs SET body=? WHERE id=?", (encode(run), run_id))
        s.event(
            None,
            "integration_budget",
            f"{request_id} · {run_id} · {summary}",
            "lead" if coordinator is None else None,
            request_id=request_id,
        )
        return run


def heal(s, request_id, run_id, stage, diagnosis):
    diagnosis = clean(diagnosis, 1000)

    def record(batch):
        run = latest(s, slug(request_id))
        need(
            run and run["id"] == slug(run_id) and run["state"] == "FAIL",
            "Pilih hasil FAIL terbaru.",
        )
        need(run["repairs_left"] > 0, "Batas perbaikan tercapai. Periksa riwayat tes.")
        if repair := run.get("repair"):
            need(
                repair["stage"] == stage and repair["diagnosis"] == diagnosis,
                "Perbaikan sudah dijadwalkan.",
            )
            return repair, False
        group = evidence.write_group(s, request_id)
        need(
            all(t["state"] == "review" for t in group)
            and evidence.group_digest(s, group) == run["digest"],
            "Hasil berubah atau sudah selesai. Uji kembali.",
        )
        need(
            not s.one(
                "SELECT 1 FROM integrations WHERE request_id=? AND digest=?",
                request_id,
                run["digest"],
                optional=True,
            ),
            "Hasil tes sudah dikonfirmasi pengguna.",
        )
        check_approval(s, run)
        verify_sources(s, run["tasks"])
        flow = workflow._load(s, request_id, optional=True)
        need(flow or run.get("automatic"), "Workflow belum tersedia.")
        if run.get("automatic") and (
            not flow or any(t["id"] not in flow["tasks"].values() for t in group)
        ):
            flow = workflow.from_tasks(s, request_id, flow)
        old = workflow._tasks(s, flow)
        target = old.get(slug(stage))
        need(
            target and target["mode"] == "write" and target["id"] in {t["id"] for t in group},
            "Pilih tahap tulis yang diuji.",
        )
        revision = workflow._revise(
            s,
            SimpleNamespace(
                request=request_id,
                stage=stage,
                task_id=target["id"],
                revision=target["revision"],
                reason=f"Tes gabungan {run_id} gagal. {diagnosis}",
            ),
            _batch=batch,
        )
        tasks = {row["id"]: row for row in revision["stages"]}
        verify_sources(s, run["tasks"])
        for name in revision["returns"][-1]["replaced"]:
            if old[name]["attempt_id"] or scheduler.auto_dispatch(old[name]):
                new = tasks[name]
                priority = old[name]["priority"]
                scheduler.enqueue(
                    s,
                    new["task_id"],
                    new["revision"],
                    new["priority"] if priority is None else priority,
                )
        repair = {
            "stage": stage,
            "diagnosis": diagnosis,
            "task_id": tasks[stage]["task_id"],
            "previous": target["id"],
            "group": [t["id"] for t in evidence.write_group(s, request_id)],
        }
        run["repair"] = repair
        s.sql("UPDATE integration_runs SET body=? WHERE id=?", (encode(run), run_id))
        s.event(
            repair["task_id"], "integration_repair", f"{run_id} · {stage} · {diagnosis}", "lead"
        )
        return repair, True

    repair, scheduled = checkouts.publish(s, request_id, record)
    if scheduled:
        scheduler.drain(s)
    return repair


def retest(s, request_id, run_id, *, background=False, coordinator=None):
    previous = latest(s, slug(request_id))
    if previous and previous["parent"] == slug(run_id):
        return previous
    need(
        previous and previous["id"] == run_id and (previous.get("repair") or extended(s, previous)),
        "Tunggu perbaikan hasil terbaru.",
    )
    check_approval(s, previous)
    plan = {check["project"]: check["argv"] for check in previous["checks"]}
    return run(
        s,
        request_id,
        plan,
        timeout=previous["timeout"],
        max_repairs=previous["repairs_left"] - 1,
        parent=run_id,
        automatic=previous.get("automatic"),
        coordinator=coordinator,
        background=background,
    )


def extended(s, run):
    return run["repairs_left"] > 0 and matches_tasks(s, run, require_addition=True)


def matches_tasks(s, run, *, require_addition):
    """Identify scoped additions even when a new operator grant is still needed."""
    if not (run.get("automatic") and run["state"] == "FAIL" and not run.get("repair")):
        return False
    old = {t["task_id"]: t["report_id"] for t in run["tasks"]}
    rows = s.rows(
        """SELECT t.id,t.project,r.id report_id,g.approval FROM tasks t
           LEFT JOIN grants g ON g.task_id=t.id
           LEFT JOIN reports r ON r.attempt_id=t.attempt_id
           WHERE t.request_id=? AND t.mode='write' AND t.state!='cancelled'""",
        run["request_id"],
    )
    current = {t["id"]: t["report_id"] for t in rows}
    return (
        old.keys() <= current.keys()
        and (not require_addition or len(current) > len(old))
        and all(current[tid] == report for tid, report in old.items())
        and all(
            t["project"] in run["automatic"] and t["approval"] == "automatic"
            for t in rows
            if t["id"] not in old
        )
    )


def _schedule_run(s, request, coordinator, group, commands, parent, refresh_from, repairs):
    previous = latest(s, request)
    refs = {alias: c["ref"] for alias, c in commands.items()}
    pending_runner = integration_runner.pending(s, request, previous)
    if pending_runner and pending_runner["refs"] == refs:
        return pending_runner
    digest = evidence.group_digest(s, group)
    with s.tx():
        current = latest(s, request)
        need(
            (current and current["id"]) == parent and not confirmed(s, request),
            "Putaran berubah atau sudah dikonfirmasi.",
        )
        need(
            group == evidence.write_group(s, request)
            and all(t["state"] == "review" for t in group),
            "Tunggu semua laporan tulis sebelum tes gabungan.",
        )
        need(commands == approved(s, group), "Izin katalog berubah.")
        existing = integration_runner.pending(s, request, current)
        if existing and existing["refs"] == refs:
            return existing
        if existing and existing["task_state"] == "queued":
            s.change(existing["task_id"], "cancelled", "Izin tes gabungan diganti.")
        integration_runner.enqueue(
            s, request, coordinator, group, digest, commands, parent, bool(refresh_from), repairs
        )
        queued = integration_runner.pending(s, request, current)
    scheduler.drain(s)
    return integration_runner.pending(s, request, current) or queued


def execute_assigned(s, sid):
    """Resolve the entire plan from a server-issued assignment, never worker arguments."""
    session = s.binding(sid)
    task = s.task(session["task_id"])
    spec = integration_runner.binding(s, task)
    need(spec and task["attempt_id"] == sid, "Bukan pelaksana tes gabungan.")
    request = task["request_id"]
    previous = latest(s, request)
    if previous and previous.get("runner_attempt_id") == sid:
        return {
            k: previous[k]
            for k in ("request_id", "id", "state", "runner_task_id", "runner_attempt_id")
        }
    group = evidence.write_group(s, request)
    integration_runner.validate(s, sid, task, spec, group, previous)
    commands = approved(s, group)
    need({a: c["ref"] for a, c in commands.items()} == spec["refs"], "Izin katalog berubah.")
    return run(
        s,
        request,
        {alias: rule["argv"] for alias, rule in commands.items()},
        background=True,
        automatic=commands,
        parent=spec["parent"],
        max_repairs=spec["repairs"],
        refresh_from=previous if spec["refresh"] else None,
        runner=(sid, task["id"], spec),
    )
