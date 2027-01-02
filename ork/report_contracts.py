"""Compare explicit interface facts from current reports within one request."""

import json

from . import semantics
from .common import clean, encode, need, slug


def _names(items):
    if items is None:
        return []
    need(isinstance(items, list) and len(items) <= 16, "Gunakan maksimal 16 ID.")
    names = sorted(slug(item) for item in items)
    need(len(set(names)) == len(names), "ID harus unik.")
    return names


def policy(s, tid):
    row = s.one("SELECT value FROM metadata WHERE key=?", "report_policy:" + tid, optional=True)
    return json.loads(row["value"]) if row else {}


def prepare(s, previous_task, contract_keys, required_checks):
    if previous_task:
        return policy(s, previous_task)
    return {
        key: _names(items)
        for key, items in (("contract_keys", contract_keys), ("required_checks", required_checks))
        if items is not None and items != []
    }


def pin(s, tid, rules):
    if rules:
        s.sql("INSERT INTO metadata VALUES(?,?)", ("report_policy:" + tid, encode(rules)))


def validate(rules, report):
    facts = report.get("contracts", [])
    need(isinstance(facts, list) and len(facts) <= 16, "Gunakan daftar kontrak.")
    keys = []
    for item in facts:
        need(isinstance(item, dict) and set(item) == {"key", "value"}, "Gunakan key dan value.")
        keys.append(slug(item["key"]))
        clean(item["value"], 160)
    expected = rules.get("contract_keys", [])
    need(
        len(keys) == len(set(keys)) and set(keys) <= set(expected),
        "Gunakan hanya contract_keys unik dari assignment.",
    )
    if report["outcome"] == "PASS":
        need(sorted(keys) == expected, f"Lengkapi contracts sesuai contract_keys {expected}.")
        passed = {item["name"] for item in report["checks"] if item["result"] == "PASS"}
        missing = sorted(set(rules.get("required_checks", [])) - passed)
        need(not missing, f"Cek wajib belum PASS {missing}. Gunakan PARTIAL untuk bukti sementara.")


def check_final(s, task, rules, report):
    # Legacy free-form reports may describe limits outside the assignment in gaps.
    previous = s.one(
        """SELECT json_extract(c.detail,'$.checks') checks FROM events e
            JOIN event_context c ON e.id=c.event_id
            WHERE e.task_id=? AND e.kind='partial_report' AND c.attempt_id=?
            ORDER BY e.id DESC LIMIT 1""",
        task["id"],
        task["attempt_id"],
        optional=True,
    )
    if rules or previous:
        need(
            not report["gaps"],
            "PASS final memerlukan gaps kosong. Gunakan PARTIAL untuk cek sementara.",
        )
    if previous:
        passed = {c["name"] for c in report["checks"] if c["result"] == "PASS"}
        need(
            passed.difference(json.loads(previous["checks"])),
            "Lengkapi cek setelah PARTIAL sebelum PASS.",
        )


def comparisons(s, task, *, consumer=None):
    """Only current attempts count. Downstream consumers may still be queued."""
    rules = task if "contract_keys" in task else policy(s, task["id"])
    if not rules.get("contract_keys"):
        return [], []
    rows = s.rows(
        """SELECT t.id,t.depends,t.state,p.value rules,r.id report_id,
                  json_extract(r.body,'$.contracts') facts
           FROM tasks t LEFT JOIN metadata p ON p.key='report_policy:'||t.id
           LEFT JOIN reports r ON r.attempt_id=t.attempt_id AND t.state IN ('review','done')
           WHERE t.request_id=? AND t.state!='cancelled'""",
        task["request_id"],
    )

    def values(row):
        return {i["key"]: i["value"].strip() for i in json.loads(row["facts"] or "[]")}

    current = next((row for row in rows if row["id"] == task["id"]), None)
    need(current, "Tugas pembanding sudah tidak aktif.")
    facts = values(current)
    conflicts, pending = [], []
    deps = {r["id"]: json.loads(r["depends"]) for r in rows}
    for peer in rows:
        if peer is current or peer["id"] == consumer or not peer["rules"]:
            continue
        shared = facts.keys() & set(json.loads(peer["rules"]).get("contract_keys", []))
        if not shared:
            continue
        other = values(peer)
        for key in sorted(shared & other.keys()):
            if facts[key] != other[key]:
                conflicts.append(
                    {
                        "key": key,
                        "report_id": current["report_id"],
                        "value": facts[key],
                        "peer_task_id": peer["id"],
                        "peer_report_id": peer["report_id"],
                        "peer_value": other[key],
                    }
                )
        if not peer["report_id"] or shared - other.keys():
            ancestors = set()
            stack = [peer["id"]]
            while stack:
                tid = stack.pop()
                if tid not in ancestors:
                    ancestors.add(tid)
                    stack.extend(deps.get(tid, []))
            if task["id"] not in ancestors:
                pending.append(peer["id"])
    return conflicts, pending


def announce(s, task):
    semantics.announce(s, task)
    conflicts, _ = comparisons(s, task)
    if conflicts:
        s.event(
            task["id"],
            "contract_conflict",
            "Kontrak berbeda. Baca kedua laporan sebelum menerima hasil. "
            + ", ".join(sorted({item["key"] for item in conflicts})),
            "lead",
            detail={"conflicts": conflicts},
        )


def require_agreement(s, task, *, consumer=None):
    conflicts, pending = comparisons(s, task, consumer=consumer)
    if conflicts:
        first = conflicts[0]
        raise ValueError(
            f"Konflik kontrak {first['key']} dengan {first['peer_task_id']} / {first['peer_report_id']}. Periksa kedua laporan."
        )
    need(not pending, f"Tunggu laporan pembanding {pending}.")
    semantics.require(s, task, consumer)
