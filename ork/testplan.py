"""Frozen verification criteria. Only reviewed operator rules can supply executable steps."""

import fnmatch
import hashlib
import json

from . import architecture, catalog_data, qa_plan
from .common import clean, encode, need, slug


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def install(s):
    s.sql("""CREATE TABLE IF NOT EXISTS verification_plans(
      task_id TEXT PRIMARY KEY REFERENCES tasks, body TEXT NOT NULL, budget INTEGER DEFAULT 0)""")
    s.sql("""CREATE TABLE IF NOT EXISTS verification_runs(
      id TEXT PRIMARY KEY, task_id TEXT REFERENCES tasks, scenario TEXT, body TEXT NOT NULL)""")
    s.sql("CREATE INDEX IF NOT EXISTS verified_task ON verification_runs(task_id,scenario)")
    s.sql("""CREATE TABLE IF NOT EXISTS verification_repairs(
      run_id TEXT PRIMARY KEY REFERENCES verification_runs, task_id TEXT REFERENCES tasks,
      diagnosis TEXT NOT NULL, revision INTEGER, at TEXT)""")
    s.sql("""CREATE TABLE IF NOT EXISTS verification_qa(
      qa_id TEXT PRIMARY KEY REFERENCES tasks, owner TEXT UNIQUE REFERENCES tasks,
      snapshot TEXT)""")


def _rule(item):
    need(isinstance(item, dict), "Periksa aturan skenario.")
    kind = item.get("kind")
    fields = {"manual": set(), "qa": {"plan"}, "architecture": {"rules"}}
    need(isinstance(kind, str) and kind in fields, "Pilih manual, qa atau architecture.")
    slug(item.get("id"))
    clean(item.get("expected"), 500)
    clean(item.get("reason"), 500)
    need(
        item.keys()
        <= fields[kind]
        | {
            "id",
            "kind",
            "feature",
            "expected",
            "reason",
            "jobs",
            "paths",
            "required",
            "allow_manual",
        }
        and type(item.get("required")) is bool
        and type(item.get("allow_manual", False)) is bool,
        "Periksa kolom aturan dan isi required dengan boolean.",
    )
    if "feature" in item:
        slug(item["feature"])
    for key in ("jobs", "paths"):
        values = item.get(key, [])
        need(
            isinstance(values, list) and all(clean(v, 300) for v in values),
            "Gunakan daftar filter.",
        )
    if kind == "qa":
        plan = item.get("plan")
        qa_plan._validate(plan)
        last = max(
            (
                i
                for i, st in enumerate(plan["steps"])
                if st["action"] in ("click", "fill", "select", "check", "scroll_into_view")
            ),
            default=-1,
        )
        need(
            any(st["action"].startswith("expect_") for st in plan["steps"][last + 1 :]),
            "Periksa dampak setelah aksi terakhir dengan langkah expect_*.",
        )
    if kind == "architecture":
        architecture.rules(item.get("rules"))
    return item


def approve(s, project, rules, *, preview=False):
    s.project(project)
    need(isinstance(rules, list) and len(rules) <= 100, "Gunakan daftar maksimal 100 aturan.")
    ids = [_rule(rule)["id"] for rule in rules]
    need(len(ids) == len(set(ids)), "ID skenario ganda.")
    key = "verification:" + project
    with s.tx():
        need(
            not set(ids).intersection(t["id"] for t in catalog_data.reviewed(s, project)),
            "ID skenario sudah ada di katalog.",
        )
        previous = _rules(s, project)
        if preview:
            return {"project": project, "before": previous["rules"], "after": rules}
        version = previous["version"] + int(previous["rules"] != rules)
        s.sql(
            "INSERT OR REPLACE INTO metadata VALUES(?,?)",
            (key, encode({"version": version, "rules": rules})),
        )
        s.event(None, "verification_rules", f"{project} · Aturan verifikasi v{version}")
    return {"project": project, "version": version, "scenarios": ids}


def _rules(s, project):
    row = s.one("SELECT value FROM metadata WHERE key=?", "verification:" + project, optional=True)
    return json.loads(row["value"]) if row else {"version": 0, "rules": []}


def preview(s, project, job, paths=None, scenarios=None, plan_hash=None):
    s.project(project)
    config = _rules(s, project)
    matches = []
    if paths:
        matches = catalog_data.scenarios(s, project, job, sorted(paths))
        for rule in config["rules"]:
            if rule.get("jobs") and job not in rule["jobs"]:
                continue
            if rule.get("paths") and not any(
                fnmatch.fnmatchcase(p, pat) for p in paths for pat in rule["paths"]
            ):
                continue
            matches.append(rule)
    index = {slug(item["id"]): item for item in matches}
    need(len(matches) == len(index), "ID skenario ganda di katalog dan aturan.")
    if scenarios is not None:
        need(
            isinstance(scenarios, list)
            and all(isinstance(k, str) and k in index for k in scenarios)
            and len(scenarios) == len(set(scenarios)),
            "ID skenario tidak dikenal, ganda atau usang.",
        )
    selected = [
        item
        for key, item in sorted(index.items())
        if item["required"] or scenarios is None or key in scenarios
    ]
    data = {
        "project": project,
        "job": job,
        "paths": sorted(paths or []),
        "version": 1 + config["version"] + catalog_data._load(s, project)["revision"],
        "scenarios": selected,
        "excluded": sorted(index.keys() - {item["id"] for item in selected}),
    }
    data["hash"] = digest(data)
    need(plan_hash is None or plan_hash == data["hash"], "Rencana tes usang. Ulangi pratinjau.")
    if not selected:
        data["limitation"] = (
            "Hanya laporan worker dan review. Belum ada skenario terukur untuk cakupan ini."
        )
    return data


def plan(s, tid):
    row = s.one("SELECT body FROM verification_plans WHERE task_id=?", tid, optional=True)
    return json.loads(row["body"]) if row else None


def pin(s, task, paths, scenarios=None, plan_hash=None, previous=None):
    selected = plan(s, previous) if previous else None
    if not selected:
        selected = preview(s, task["project"], task["job"], paths, scenarios, plan_hash)
    s.sql(
        "INSERT INTO verification_plans(task_id,body) VALUES(?,?)", (task["id"], encode(selected))
    )


def public(selected):
    if not selected:
        return {
            "scenarios": [],
            "limitation": "Tugas lama tanpa rencana terukur. Periksa laporan dan batas buktinya.",
        }
    return {
        **selected,
        "scenarios": [
            {k: v for k, v in item.items() if k not in ("argv", "plan", "rules", "preflight")}
            for item in selected["scenarios"]
        ],
    }


def qa_owner(s, tid):
    return s.one("SELECT * FROM verification_qa WHERE qa_id=?", tid, optional=True)


def qa_worker(s, tid):
    return s.one("SELECT * FROM verification_qa WHERE owner=?", tid, optional=True)


def required_qa_owner(s, tid):
    link = qa_owner(s, tid)
    if not link:
        return None
    owner = s.task(link["owner"])
    scenarios = plan(s, owner["id"])["scenarios"]
    if any(c["kind"] == "qa" and c["required"] for c in scenarios):
        return owner
    return None


def bind(s, task, owner):
    from .worker_limits import current

    need(current(s)["max_workers"] >= 2, "QA terpisah memerlukan dua slot.")
    src = s.task(owner)
    need(
        task["job"] == "QA"
        and task["mode"] == "read"
        and task["project"] == src["project"]
        and src["request_id"] == task["request_id"]
        and json.loads(task["depends"]) == [owner]
        and src["state"] == "queued"
        and not src["attempt_id"]
        and not qa_worker(s, owner)
        and any(c["kind"] == "qa" for c in (plan(s, owner) or {}).get("scenarios", [])),
        "QA terpisah harus membaca satu penulis baru di proyek yang sama dengan skenario QA.",
    )
    s.sql("INSERT INTO verification_qa(qa_id,owner) VALUES(?,?)", (task["id"], owner))
