"""Validate and record a new task, or replay the same request and scope."""

from . import checkouts, models, profiles, report_contracts, testplan, worker_limits
from .common import clean, encode, need, now, scoped_paths, slug, uid
from .grants import prepare_grant
from .identity import job_for


def create(
    s,
    request_id,
    project,
    slice_id,
    brief,
    mode="read",
    depends_on=None,
    job=None,
    paths=None,
    profile=None,
    *,
    scenarios=None,
    plan_hash=None,
    qa_for=None,
    previous_task=None,
    planner_id=None,
    code_review=None,
    auto_review=False,
    contract_keys=None,
    required_checks=None,
    _batch=None,
):
    key = (slug(request_id), slug(project), slug(slice_id))
    details = (clean(brief), mode, encode(depends_on or []), job_for(job, slice_id))
    need(
        code_review is None or (mode == "write" and type(code_review) is bool),
        "code_review hanya untuk tugas tulis dan harus boolean.",
    )
    need(mode in ("read", "write"), "Jenis tugas tidak valid")
    if paths is not None:
        need(mode == "write", "Tugas baca tidak menerima paths")
        paths = scoped_paths(paths)

    def record(batch):
        s.project(project)
        existing = s.one(
            "SELECT * FROM tasks WHERE request_id=? AND project=? AND slice_id=?",
            *key,
            optional=True,
        )
        rules = report_contracts.prepare(s, previous_task, contract_keys, required_checks)
        if existing:
            need(
                report_contracts.policy(s, existing["id"]) == rules,
                "Kunci kontrak atau cek wajib berubah.",
            )
            pinned = testplan.plan(s, existing["id"])
            link = testplan.qa_owner(s, existing["id"])
            need((link and link["owner"]) == qa_for, "Penulis QA berubah.")
            if scenarios is not None or plan_hash is not None:
                need(
                    pinned
                    and pinned
                    == testplan.preview(s, project, details[3], paths, scenarios, plan_hash),
                    "Rencana tugas berbeda. Gunakan ID baru.",
                )
            need(
                (profiles.assigned(s, existing["id"]) or {}).get("ref") == profile,
                "Profil tugas berbeda. Gunakan ID bagian baru.",
            )
            need(
                (existing["title"], existing["mode"], existing["depends"], existing["job"])
                == details,
                "Kunci permintaan bentrok",
            )
            grant = s.one("SELECT * FROM grants WHERE task_id=?", existing["id"], optional=True)
            if paths is not None and not grant and existing["state"] == "queued":
                raise ValueError(
                    f"Tugas {existing['id']} sudah ada. Panggil dispatch dengan "
                    f"revision {existing['revision']} dan paths. Jangan buat ulang tugas."
                )
            automatic = grant and grant["approval"] == "automatic"
            if paths is not None or automatic:
                need(
                    automatic and grant["paths"] == encode(paths),
                    "Cakupan tugas berbeda. Gunakan ID bagian baru untuk perubahan cakupan.",
                )
                if code_review is not None:
                    from .review_records import _enabled

                    need(
                        _enabled(s, existing["id"]) == code_review,
                        "Pilihan review kode berbeda. Periksa tugas yang sudah ada.",
                    )
                return {**existing, **grant, "paths": paths}
            return existing
        need(isinstance(depends_on or [], list), "Dependensi harus daftar ID")
        for dep in depends_on or []:
            s.task(dep)
        identity = ("revision", previous_task) if previous_task else ("slice", slice_id)
        name = checkouts.key(request_id, project, identity)
        tid = checkouts.task_id(s, name) if paths else uid("t")
        s.sql(
            "INSERT INTO tasks(id,request_id,project,slice_id,title,mode,depends,job,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (tid, *key, *details, now()),
        )
        report_contracts.pin(s, tid, rules)
        if profile is not None:
            if previous_task is None:
                profiles.selected(s, profile, project)
            else:
                need(
                    (profiles.assigned(s, previous_task) or {}).get("ref") == profile,
                    "Profil tugas revisi berubah.",
                )
            s.sql("INSERT INTO task_profiles VALUES(?,?)", (tid, profile))
        if planner_id:
            models.planned(s, tid, planner_id)
        s.event(tid, "queued", brief)
        task = s.task(tid)
        if paths or mode == "read":
            testplan.pin(s, task, paths, scenarios, plan_hash, previous_task)
        else:
            need(scenarios is None and plan_hash is None, "Lengkapi cakupan sebelum memilih tes.")
        if qa_for is not None:
            testplan.bind(s, task, qa_for)
        if paths is not None:
            grant = prepare_grant(
                s, task, s.project_base(project), paths, batch, automatic=True, name=name
            )
            selected = code_review
            if selected is None and auto_review and task["job"] in ("DEV", "BE", "FE"):
                capacity = worker_limits.current(s)
                # With retained sessions, leave room for a second review after a fix.
                slots = 2 if capacity["auto_release"] else 3
                selected = capacity["available_workers"] >= slots
            if selected:
                s.sql("INSERT INTO code_review_requests VALUES(?)", (tid,))
                s.event(tid, "code_review_enabled", "Review kode otomatis aktif saat penugasan")
            return {**task, **grant, "paths": paths}
        return task

    return checkouts.publish(s, request_id if paths else None, record, _batch)
