"""Editable workflows over ordinary Ork tasks, reviews and Smart Queue."""

import hashlib
import json
import re
import subprocess
import sys
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from . import (
    checkouts,
    conflicts,
    dependencies,
    evidence,
    limits,
    models,
    profiles,
    scheduler,
    testplan,
    worktrees,
)
from .common import clean, encode, need, scoped_paths, slug, uid
from .common import unique_keys as _unique_keys
from .identity import job_for

# Stage ID, job, brief and direct parents. Only the operator supplies file scopes.
TEMPLATES = {
    "bugfix": (
        "Perbaikan bug",
        [
            ("repro", "QA", "Reproduksi masalah dan catat kondisi pemicunya.", []),
            (
                "fix",
                "DEV",
                "Perbaiki akar masalah dalam cakupan atau usulkan perbaikan jika hanya membaca.",
                ["repro"],
            ),
            ("test", "QA", "Uji ulang kasus awal dan periksa regresi.", ["fix"]),
        ],
    ),
    "feature": (
        "Implementasi fitur",
        [
            ("be", "BE", "Siapkan kontrak API beserta tes backend sesuai cakupan tugas.", []),
            ("fe", "FE", "Siapkan antarmuka beserta tes frontend sesuai cakupan tugas.", []),
            ("qa", "QA", "Uji hasil backend dan frontend bersama.", ["be", "fe"]),
            ("review", "REVIEW", "Periksa implementasi dan bukti uji.", ["qa", "be", "fe"]),
            ("docs", "DOCS", "Susun panduan penggunaan sesuai hasil review.", ["review"]),
        ],
    ),
    "mr-review": (
        "Review MR",
        [
            ("diff", "REVIEW", "Periksa perubahan MR dan risiko regresi.", []),
            ("tests", "QA", "Periksa cakupan tes untuk perubahan MR.", []),
            ("review", "REVIEW", "Rangkum temuan dengan bukti file dan baris.", ["diff", "tests"]),
        ],
    ),
    "rca": (
        "Analisis akar masalah",
        [
            ("evidence", "DATA", "Susun kronologi dari bukti lokal yang tersedia.", []),
            ("cause", "DEV", "Uji dugaan penyebab terhadap bukti.", ["evidence"]),
            ("rca", "DOCS", "Catat akar masalah, dampak dan langkah pencegahan.", ["cause"]),
        ],
    ),
    "ui-audit": (
        "Audit UI",
        [
            ("ui", "FE", "Periksa tampilan dan konsistensi komponen.", []),
            ("access", "QA", "Periksa navigasi papan ketik dan aksesibilitas.", []),
            (
                "report",
                "REVIEW",
                "Urutkan temuan dan sertakan langkah reproduksi.",
                ["ui", "access"],
            ),
        ],
    ),
}


def add_commands(commands):
    sub = commands.add_parser("workflow", help="Susun dan jalankan tahapan tugas").add_subparsers(
        dest="action", required=True
    )
    sub.add_parser("templates", help="Lihat templat yang tersedia")
    sub.add_parser("plan", help="Baca draf Claudia untuk diedit").add_argument("request")
    p = sub.add_parser("template", help="Cetak draf JSON untuk diedit")
    p.add_argument("name", choices=TEMPLATES)
    p.add_argument("request")
    p.add_argument("project")
    for action, help_text in (
        ("preview", "Periksa draf dan urutan tanpa membuat tugas"),
        ("create", "Buat tugas manual beserta salinan untuk paths yang diberikan"),
    ):
        p = sub.add_parser(action, help=help_text)
        source = p.add_mutually_exclusive_group()
        source.add_argument("file", nargs="?", default="-", help="File JSON atau - untuk stdin")
        source.add_argument("--draft-json", help="Draf JSON dari panel Ork")
    for action, help_text in (
        ("status", "Lihat keadaan dan kendala tiap tahap"),
        ("start", "Jadwalkan tugas baru lewat Smart Queue"),
    ):
        p = sub.add_parser(action, help=help_text)
        p.add_argument("request")
    p.add_argument("--expected", help="Sidik jari status dari panel")
    p = sub.add_parser("revise", help="Ganti tahap dan turunannya dengan tugas manual baru")
    p.add_argument("request")
    p.add_argument("stage")
    p.add_argument("task_id")
    p.add_argument("revision", type=int)
    p.add_argument("reason")


def _read(file, text=None):
    if text is None:
        text = sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    try:
        data = json.loads(text, object_pairs_hook=_unique_keys)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Perbaiki JSON pada baris {exc.lineno}, kolom {exc.colno}") from None
    need(
        isinstance(data, dict)
        and {"request_id", "stages"}
        <= data.keys()
        <= {"request_id", "stages", "test_plan", "plan_revision"},
        "Isi draf JSON dengan request_id dan stages",
    )
    slug(data["request_id"])
    if "test_plan" in data:
        data["test_plan"] = clean(data["test_plan"], 2000)
    stages = data["stages"]
    need(isinstance(stages, list) and stages, "Isi stages dengan setidaknya satu tahap")
    required = {"id", "project", "job", "brief", "depends_on"}
    ids = set()
    for index, stage in enumerate(stages, 1):
        need(
            isinstance(stage, dict)
            and required
            <= stage.keys()
            <= required | {"priority", "paths", "profile", "scenarios", "plan_hash", "qa_for"},
            f"Tahap {index} wajib berisi id, project, job, brief dan depends_on. "
            "Kolom paths, profile dan priority bersifat opsional.",
        )
        key = slug(stage["id"])
        need(key not in ids, f"Gunakan ID tahap unik. ID {key} berulang.")
        ids.add(key)
        try:
            slug(stage["project"])
            need(stage["job"] is not None, "Isi job dengan kode pekerjaan")
            stage["job"] = job_for(stage["job"], key)
            stage["brief"] = clean(stage["brief"])
            priority = stage.setdefault("priority", 50)
            need(type(priority) is int and 0 <= priority <= 100, "Gunakan priority bulat 0–100")
            if "paths" in stage:
                stage["paths"] = scoped_paths(stage["paths"])
            if "qa_for" in stage:
                slug(stage["qa_for"])
            parents = stage["depends_on"]
            need(
                isinstance(parents, list) and all(isinstance(p, str) for p in parents),
                "Isi depends_on dengan daftar ID tahap",
            )
            need(len(parents) == len(set(parents)), "Hapus dependensi ganda")
        except ValueError as exc:
            raise ValueError(f"Tahap {key}. {exc}") from None
    for stage in stages:
        for parent in stage["depends_on"]:
            need(parent in ids, f"Tahap {stage['id']} merujuk ID yang tidak ada. Periksa {parent}.")
    return data


def _levels(draft):
    stages = draft["stages"]
    order = {stage["id"]: i for i, stage in enumerate(stages)}
    graph = TopologicalSorter({st["id"]: st["depends_on"] for st in stages})
    try:
        graph.prepare()
    except CycleError as exc:
        raise ValueError("Putus siklus dependensi " + " → ".join(exc.args[1])) from None
    levels = []
    while graph.is_active():
        level = sorted(graph.get_ready(), key=order.get)
        levels.append(level)
        graph.done(*level)
    return levels


def _tests(s, stage):
    return testplan.preview(
        s,
        stage["project"],
        stage["job"],
        stage.get("paths"),
        stage.get("scenarios"),
        stage.get("plan_hash"),
    )


def _preflight(s, stages, *, revision=False):
    targets = {item["id"]: item for item in stages}
    owners = set()
    for stage in stages:
        if "profile" in stage and not revision:
            profiles.selected(s, stage["profile"], stage["project"])
        alias = stage["project"]
        try:
            root = Path(s.project(alias)["root"])
        except ValueError:
            raise ValueError(
                f"Tahap {stage['id']}. Periksa alias {alias} di ork project list."
            ) from None
        if not revision:
            _tests(s, stage)
            if "qa_for" in stage:
                key = stage["qa_for"]
                target = targets.get(key)
                need(
                    target
                    and key not in owners
                    and target["project"] == alias
                    and "paths" in target
                    and stage["depends_on"] == [key]
                    and stage["job"] == "QA"
                    and not stage.get("paths")
                    and any(c["kind"] == "qa" for c in _tests(s, target)["scenarios"]),
                    "QA terpisah harus bergantung hanya pada satu penulis di proyek sama dengan skenario QA. Hindari siklus review.",
                )
                need(
                    limits.current(s)["max_workers"] >= 2,
                    "QA terpisah memerlukan dua slot. Gunakan QA pada penulis.",
                )
                owners.add(key)
        for name in stage.get("paths", []):
            message = f"Tahap {stage['id']}. Gunakan nama file relatif tanpa symlink atau glob. Periksa {name!r}."
            need(
                name.strip()
                and not re.search(r"[\x00-\x1f\x7f\\:*?\[\]]", name)
                and all(p.casefold() not in ("", ".", "..", ".git") for p in name.split("/")),
                message,
            )
            try:
                worktrees._check_file(root, name)
            except ValueError:
                raise ValueError(message) from None


def _conflicts(s, stages):
    return conflicts.check(
        s,
        [
            (st["id"], s.project(st["project"])["root"], st["paths"])
            for st in stages
            if "paths" in st
        ],
    )


def _mode(stage):
    return "write" if "paths" in stage else "read"


def _load(s, request, *, optional=False):
    row = s.one(
        "SELECT value FROM metadata WHERE key=?", "workflow:" + slug(request), optional=True
    )
    need(
        row or optional,
        f"Workflow {request} belum ada. Periksa ID atau jalankan ork workflow create.",
    )
    return json.loads(row["value"]) if row else None


def from_tasks(s, request, flow=None):
    """Adopt new tasks inside a repair transaction, preserving prior stage names."""
    rows = s.rows(
        """SELECT t.*, g.paths, g.approval, tp.ref, qa.owner FROM tasks t
            LEFT JOIN grants g ON g.task_id=t.id
            LEFT JOIN task_profiles tp ON tp.task_id=t.id
            LEFT JOIN verification_qa qa ON qa.qa_id=t.id
            WHERE t.request_id=? AND t.state!='cancelled'
            AND NOT EXISTS (SELECT 1 FROM code_review_rounds r WHERE r.review_task_id=t.id)
            AND NOT EXISTS (SELECT 1 FROM metadata m WHERE m.key='integration-runner:' || t.id)
            ORDER BY t.rowid""",
        request,
    )
    names = {tid: key for key, tid in flow["tasks"].items()} if flow else {}
    stages = list(flow["draft"]["stages"]) if flow else []
    for task in rows:
        if task["id"] in names:
            continue
        stage = {
            "id": task["id"],
            "project": task["project"],
            "job": task["job"],
            "brief": task["title"],
            "depends_on": [names.get(tid, tid) for tid in json.loads(task["depends"])],
        }
        if task["mode"] == "write":
            need(
                task["approval"] == "automatic",
                "Perbaikan otomatis memerlukan izin tulis per file dari penugasan awal.",
            )
            stage["paths"] = json.loads(task["paths"])
        if task["ref"]:
            stage["profile"] = task["ref"]
        if task["owner"]:
            stage["qa_for"] = names.get(task["owner"], task["owner"])
        stages.append(stage)
    if not flow:
        flow = {"draft": {"request_id": request}, "tasks": {}, "returns": []}
    flow["draft"] = _read(None, encode({**flow["draft"], "stages": stages}))
    for task in rows:
        flow["tasks"][names.get(task["id"], task["id"])] = task["id"]
    _save(s, flow)
    return flow


def _save(s, flow):
    request = flow["draft"]["request_id"]
    s.sql(
        "INSERT OR REPLACE INTO metadata(key,value) VALUES(?,?)",
        ("workflow:" + request, encode(flow)),
    )


def _ordered(draft):
    stages = {st["id"]: st for st in draft["stages"]}
    for level in _levels(draft):
        for key in level:
            yield stages[key]


def _materialize(s, flow, stages, batch, replacements=None):
    request, tasks = flow["draft"]["request_id"], flow["tasks"]
    planner_id = models.draft_owner(s, request)
    _preflight(s, stages, revision=bool(replacements))
    problems = _conflicts(s, stages)
    need(not problems, " ".join(problems))
    for st in stages:
        key = st["id"]
        task = s.create(
            request,
            st["project"],
            uid("rev-") if replacements else key,
            replacements[key] if replacements else st["brief"],
            _mode(st),
            depends_on=[tasks[p] for p in st["depends_on"]],
            job=st["job"],
            paths=st.get("paths"),
            profile=st.get("profile"),
            scenarios=st.get("scenarios"),
            plan_hash=st.get("plan_hash"),
            qa_for=tasks[st["qa_for"]] if st.get("qa_for") else None,
            previous_task=tasks[key] if replacements else None,
            planner_id=planner_id,
            _batch=batch,
        )
        if replacements:
            # heal_workflow can materialize an ad hoc group without a saved draft.
            # Keep the original planner and timestamp for subsequent report comparisons.
            if not planner_id:
                s.sql(
                    """INSERT INTO model_planners
                       SELECT ?,session_id,at FROM model_planners WHERE task_id=?""",
                    (task["id"], tasks[key]),
                )
            enrolled = s.sql(
                """INSERT INTO code_review_requests(task_id)
                SELECT ? FROM code_review_requests WHERE task_id=?""",
                (task["id"], tasks[key]),
            )
            if enrolled.rowcount:
                s.event(task["id"], "code_review_enabled", "Review kode dipertahankan saat revisi")
        tasks[key] = task["id"]
    _save(s, flow)


def plan(s, request_id, stages, test_plan, *, planner_id=None):
    draft = _read(
        None, encode({"request_id": request_id, "stages": stages, "test_plan": test_plan})
    )
    with s.tx():
        need(
            not s.one("SELECT id FROM tasks WHERE request_id=?", request_id, optional=True),
            "Permintaan sudah memiliki tugas. Gunakan ID baru.",
        )
        view = preview(s, draft)
        key = "plan:" + request_id
        old = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
        if not old or old["value"] != encode(draft):
            s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (key, encode(draft)))
            models.drafted(s, request_id, planner_id)
            s.event(None, "workflow_plan", f"Draf Claudia · {request_id}", request_id=request_id)
    return view


def preview(s, draft):
    _preflight(s, draft["stages"])
    return dict(_view(s, draft, {}, []), conflicts=_conflicts(s, draft["stages"]))


def _create(s, draft):
    request = draft["request_id"]

    def record(batch):
        flow = _load(s, request, optional=True)
        if flow:
            need(
                flow["draft"] == draft,
                "Draf berbeda dari workflow tersimpan. Gunakan request_id baru.",
            )
        else:
            need(
                not s.one("SELECT id FROM tasks WHERE request_id=?", request, optional=True),
                "Tugas lain sudah memakai request_id ini. Gunakan request_id baru.",
            )
            current = s.one(
                "SELECT value FROM metadata WHERE key=?", "plan:" + request, optional=True
            )
            expected = hashlib.sha256(current["value"].encode()).hexdigest() if current else None
            need(
                draft.get("plan_revision") == expected,
                "Draf Claudia berubah. Buka kembali draf terbaru.",
            )
            flow = {"draft": draft, "tasks": {}, "returns": []}
            _materialize(s, flow, list(_ordered(draft)), batch)
            s.sql("DELETE FROM metadata WHERE key=?", ("plan:" + request,))

    checkouts.publish(s, request, record)
    return _status(s, request)


def _tasks(s, flow):
    rows = s.rows(
        """SELECT t.*, q.priority, q.error queue_error, g.checkout, r.id report_id,
                  json_extract(r.body,'$.outcome') outcome, dr.task_id IS NOT NULL reviewed,
                  reviewer.id pending_reviewer,reviewer.state reviewer_state
           FROM tasks t LEFT JOIN schedules q ON q.task_id=t.id AND q.revision=t.revision
           LEFT JOIN grants g ON g.task_id=t.id
           LEFT JOIN reports r ON r.attempt_id=t.attempt_id
           LEFT JOIN code_review_rounds cr ON cr.report_id=r.id AND cr.review_report_id IS NULL
           LEFT JOIN tasks reviewer ON reviewer.id=cr.review_task_id
           LEFT JOIN dependency_reviews dr ON dr.task_id=t.id AND dr.report_id=r.id
           WHERE t.id IN (SELECT value FROM json_each(?))""",
        encode(flow["tasks"]),
    )
    by_id = {row["id"]: row for row in rows}
    return {key: by_id[tid] for key, tid in flow["tasks"].items()}


def _integration_blocker(s, request):
    group = evidence.write_group(s, request)
    if len(group) < 2:
        return None
    entry = s.one("SELECT digest FROM integrations WHERE request_id=?", request, optional=True)
    try:
        if entry and entry["digest"] == evidence.group_digest(s, group):
            return None
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return f"Periksa kembali tes gabungan. {exc}"
    return "Review akhir menunggu konfirmasi tes gabungan."


def _blockers(s, task, parents, available, integration):
    state = task["state"]
    if state == "starting":
        return ["Menunggu konfirmasi worker. Jika terputus, periksa ork recover --preview."]
    if state == "review":
        if task["outcome"] != "PASS":
            return [f"Laporan {task['outcome']}. Periksa temuan sebelum review atau revisi."]
        if task["pending_reviewer"]:
            return [f"Periksa review kode {task['pending_reviewer']} ({task['reviewer_state']})."]
        reasons = []
        if task["mode"] == "write" and not task["reviewed"]:
            reasons.append("Periksa laporan untuk review dependensi atau review akhir.")
        if task["mode"] == "write" and integration:
            reasons.append(integration)
        return reasons or ["Menunggu review akhir."]
    if state == "needs_decision":
        return ["Jawab keputusan di ork inbox. " + task["summary"]]
    if state in ("blocked", "cancelled", "failed"):
        return [task["summary"] or state]
    if state != "queued":
        return []
    reasons = [f"Menunggu tahap {key} ({parent['state']})" for key, parent in parents.items()]
    if task["queue_error"]:
        reasons.append(task["queue_error"])
    elif not scheduler.auto_dispatch(task):
        if task["revision"] == 1:
            reasons.append("Antrean manual. Jalankan ork workflow start " + task["request_id"])
        else:
            reasons.append(f"Antrean manual. Periksa ork schedule {task['id']} {task['revision']}")
    elif not parents:
        try:
            dependencies.dependency_results(s, task)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            reasons.append(str(exc))
        if not available:
            reasons.append("Slot worker penuh. Periksa ork limits.")
    return reasons


def _view(s, draft, tasks, returns):
    levels = _levels(draft)
    stages = {st["id"]: st for st in draft["stages"]}
    available = limits.current(s)["available_workers"]
    integration = None
    if any(t["state"] == "review" and t["mode"] == "write" for t in tasks.values()):
        integration = _integration_blocker(s, draft["request_id"])
    rows = []
    for level, keys in enumerate(levels, 1):
        for key in keys:
            st = stages[key]
            row = dict(st, level=level, mode=_mode(st))
            selection = testplan.plan(s, tasks[key]["id"]) if tasks else _tests(s, st)
            row["verification"] = testplan.public(selection)
            if st.get("qa_for"):
                target = st["qa_for"]
                owner = (
                    testplan.plan(s, tasks[target]["id"]) if tasks else _tests(s, stages[target])
                )
                detail = testplan.public(owner)
                detail["scenarios"] = [c for c in detail["scenarios"] if c["kind"] == "qa"]
                row["verification"] = detail
            rows.append(row)
            if not tasks:
                row.update(
                    state="draft",
                    blocked_by=st["depends_on"],
                    blockers=[f"Menunggu tahap {p}" for p in st["depends_on"]],
                )
                continue
            task = tasks[key]
            parents = {}
            for p in st["depends_on"]:
                parent = tasks[p]
                if st.get("qa_for") == p and (testplan.qa_owner(s, task["id"]) or {}).get(
                    "snapshot"
                ):
                    continue
                if parent["state"] != "done" and not (
                    parent["state"] == "review" and parent["reviewed"]
                ):
                    parents[p] = parent
            row.update(
                task_id=task["id"],
                revision=task["revision"],
                brief=task["title"],
                state=task["state"],
                summary=task["summary"],
                attempt_id=task["attempt_id"],
                report_id=task["report_id"],
                outcome=task["outcome"],
                checkout=task["checkout"],
                dependency_reviewed=bool(task["reviewed"]),
                depends=json.loads(task["depends"]),
                priority=task["priority"] if task["priority"] is not None else st["priority"],
                auto_dispatch=scheduler.auto_dispatch(task),
                queue_error=task["queue_error"],
                blocked_by=list(parents),
                blockers=_blockers(s, task, parents, available, integration),
            )
    widths = [len(keys) + sum(bool(stages[k].get("qa_for")) for k in keys) for keys in levels]
    return {
        "request_id": draft["request_id"],
        "levels": levels,
        "stages": rows,
        "returns": returns,
        "test_plan": draft.get("test_plan"),
        "slot_estimate": {"by_level": widths, "peak": max(widths)},
    }


def _snapshot(tasks):
    keys = {key: [t["id"], t["revision"]] for key, t in tasks.items()}
    return hashlib.sha256(encode(keys).encode()).hexdigest()


def _status(s, request):
    flow = _load(s, request)
    tasks = _tasks(s, flow)
    return {**_view(s, flow["draft"], tasks, flow["returns"]), "snapshot": _snapshot(tasks)}


def _start(s, request, expected=None):
    with s.tx():
        flow = _load(s, request)
        tasks = _tasks(s, flow)
        need(
            expected is None or _snapshot(tasks) == expected,
            "Alur berubah. Segarkan alur sebelum menjadwalkan.",
        )
        pending = any(scheduler.auto_dispatch(t) for t in tasks.values())
        for stage in _ordered(flow["draft"]):
            task = tasks[stage["id"]]
            if task["state"] != "queued" or task["revision"] != 1 or task["attempt_id"]:
                continue
            need(task["mode"] == "read" or task["checkout"], "Cakupan file belum tersedia.")
            scheduler.enqueue(s, task["id"], task["revision"], stage["priority"])
            pending = True
    if pending:
        scheduler.drain(s)
    return _status(s, request)


def _revise(s, a, _batch=None):
    reason = clean(a.reason, 2000)

    def record(batch):
        flow = _load(s, a.request)
        key = slug(a.stage)
        need(key in flow["tasks"], "Periksa ID tahap di ork workflow status")
        if flow["tasks"][key] != a.task_id:
            need(
                any(
                    r["stage"] == key
                    and r["task_id"] == a.task_id
                    and r["revision"] == a.revision
                    and r["reason"] == reason
                    for r in flow["returns"]
                ),
                "Tugas berubah. Periksa ID dan revisi di ork workflow status.",
            )
            return _status(s, a.request)
        tasks = _tasks(s, flow)
        target = tasks[key]
        need(
            target["revision"] == a.revision and target["state"] in ("review", "blocked"),
            "Pilih tahap review atau blocked dengan revisi terkini di ork workflow status.",
        )
        stages = []
        replaced = {}
        briefs = {}
        for stage in _ordered(flow["draft"]):
            name = stage["id"]
            if name != key and replaced.keys().isdisjoint(stage["depends_on"]):
                continue
            task = tasks[name]
            need(
                task["state"] in ("queued", "review", "blocked")
                or (task["state"] == "done" and task["mode"] == "read"),
                f"Tahap {name} berstatus {task['state']}. Tunggu laporan atau gunakan request_id baru.",
            )
            need(
                not s.one(
                    """SELECT r.review_task_id FROM code_review_rounds r
                     JOIN tasks v ON v.id=r.review_task_id WHERE r.task_id=?
                     AND v.state NOT IN ('done','cancelled','failed')""",
                    task["id"],
                    optional=True,
                ),
                f"Tunggu review kode tahap {name} selesai sebelum membuat revisi.",
            )
            stages.append(stage)
            replaced[name] = task["id"]
            briefs[name] = task["title"]
        briefs[key] += f"\n\nRevisi tugas {a.task_id}. {reason}"
        if target["checkout"]:
            briefs[key] += f"\nSalinan lama hanya untuk dibaca di {target['checkout']}."
        clean(briefs[key])
        for name, tid in replaced.items():
            if tasks[name]["state"] != "done":
                s.change(tid, "cancelled", f"Diganti karena revisi tahap {key}. {reason}")
        s.event(a.task_id, "workflow_return", reason)
        flow["returns"].append(
            {
                "stage": key,
                "task_id": a.task_id,
                "revision": a.revision,
                "reason": reason,
                "replaced": replaced,
            }
        )
        _materialize(s, flow, stages, batch, briefs)

    checkouts.publish(s, a.request, record, _batch)
    return _status(s, a.request)


def handle(s, a):
    if a.action == "plan":
        plan = s.one(
            "SELECT value FROM metadata WHERE key=?", "plan:" + slug(a.request), optional=True
        )
        need(plan, "Draf belum tersedia. Periksa daftar alur di Board.")
        return dict(
            json.loads(plan["value"]),
            plan_revision=hashlib.sha256(plan["value"].encode()).hexdigest(),
        )
    if a.action == "templates":
        return {
            "templates": [{"id": k, "name": name} for k, (name, _) in TEMPLATES.items()],
            "profiles": profiles.list_profiles(s),
        }
    if a.action == "template":
        return {
            "request_id": slug(a.request),
            "stages": [
                {
                    "id": key,
                    "project": slug(a.project),
                    "job": job,
                    "brief": brief,
                    "depends_on": list(parents),
                }
                for key, job, brief, parents in TEMPLATES[a.name][1]
            ],
        }
    if a.action == "preview":
        return preview(s, _read(a.file, a.draft_json))
    if a.action == "create":
        return _create(s, _read(a.file, a.draft_json))
    if a.action == "status":
        return _status(s, a.request)
    if a.action == "start":
        return _start(s, a.request, a.expected)
    if a.action == "revise":
        return _revise(s, a)
    raise ValueError("Periksa ork workflow --help")
