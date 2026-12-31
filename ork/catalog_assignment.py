"""Combine reviewed project tools with the pinned worker profile and test plan."""

from pathlib import Path

from . import discovery, testplan
from .catalog_data import _read, listing, mapped
from .profiles import assigned


def _root(s, task):
    if task["attempt_id"]:
        return Path(s.one("SELECT root FROM sessions WHERE id=?", task["attempt_id"])["root"])
    grant = s.one("SELECT checkout FROM grants WHERE task_id=?", task["id"], optional=True)
    return Path(grant["checkout"] if grant else s.project(task["project"])["root"])


def _index(items):
    return [
        {
            "id": f["id"],
            "goal": f["goal"],
            "scenarios": f["scenarios"],
            "draft": f.get("draft", False),
        }
        for f in items
    ]


def assignment(s, task):
    alias = task["project"]
    profile = assigned(s, task["id"]) or {}
    result = {"project": alias, "tools": [], "features": []}
    try:
        current = listing(s, alias)
        refs = profile.get("tools", [])
        pinned = (testplan.plan(s, task["id"]) or {}).get("scenarios", [])
        required_refs = {t["tool_ref"] for t in pinned if t.get("tool_ref")}
        if not set(refs).union(required_refs).issubset(t["tool_ref"] for t in current["tools"]):
            result["warning"] = "Versi alat berubah. Tinjau rencana dan buat tugas baru."
            return result
        result["revision"] = current["revision"]
        result["tools"] = [
            {
                k: v
                for k, v in t.items()
                if k in ("id", "tool_ref", "feature", "expected", "required")
            }
            for t in current["tools"]
            if not t.get("integration")
            and (not refs or t["tool_ref"] in refs or t["tool_ref"] in required_refs)
        ]
        root = _root(s, task)
        items = mapped(s, alias, root)
        selected = {c["id"] for c in pinned}
        items.sort(key=lambda item: not selected.intersection(item["scenarios"]))
        result["features"] = _index(items)[:50]
        result["skill"] = discovery.SKILL if _read(root, discovery.SKILL) is not None else None
    except (OSError, ValueError) as exc:
        result["warning"] = str(exc)
    return result
