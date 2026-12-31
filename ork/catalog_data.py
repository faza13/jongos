"""Read reviewed tools, regression scenarios and feature maps without running tasks."""

import json
import os
import stat
from fnmatch import fnmatchcase
from pathlib import Path

from . import discovery, graph, lab_data
from .common import clean, encode, need, slug, unique_keys
from .recurring_checks import _identity


def _load(s, alias):
    s.project(alias)
    row = s.one("SELECT * FROM project_tools WHERE project=?", alias, optional=True)
    return row or {"revision": 0, "body": "[]"}


def _strings(values):
    need(
        isinstance(values, list) and len(values) <= 128, "Gunakan larik dengan maksimal 128 entri."
    )
    return [clean(value, 2000) for value in values]


def _regression_tools(s, alias):
    return lab_data.reviewed(s, alias)


def reviewed(s, alias):
    row = _load(s, alias)
    tools = json.loads(row["body"])
    if tools:
        need(row["identity"] == _identity(s, alias), "Lokasi alat berubah. Tinjau ulang proyek.")
    result = [
        dict(t, kind="command", tool_ref=f"{alias}:{t['id']}@{row['revision']}") for t in tools
    ]
    result.extend(_regression_tools(s, alias))
    need(
        len({t["id"] for t in result}) == len(result), "Periksa ID ganda pada katalog dan regresi."
    )
    return result


def listing(s, alias):
    row = _load(s, alias)
    return {"project": alias, "revision": row["revision"], "tools": reviewed(s, alias)}


def check_ref(s, alias, ref):
    if isinstance(ref, str) and ref:
        for item in reviewed(s, alias):
            if item.get("tool_ref") == ref:
                return item
    raise ValueError("Alat berbeda proyek atau revisi. Baca ork catalog list dan perbarui rencana.")


def scenarios(s, alias, job, paths):
    chosen = []
    for tool in reviewed(s, alias):
        if tool.get("integration"):
            continue
        filters = tool.get("jobs", [])
        if filters and job not in filters:
            continue
        patterns = tool.get("paths", [])
        matches = sorted(
            {path for path in paths or [] for pattern in patterns if fnmatchcase(path, pattern)}
        )
        if patterns and not matches:
            continue
        details = [f"Aturan {tool['tool_ref']}"]
        if filters:
            details.append(job)
        if matches:
            details.append(", ".join(matches[:5]))
        scenario = {k: v for k, v in tool.items() if k not in ("jobs", "paths")}
        chosen.append(dict(scenario, reason=" · ".join(details)))
    return chosen


def _read(root, name):
    path = Path(root)
    need(path.is_absolute() and ".." not in path.parts, "Root proyek tidak valid.")
    try:
        with graph._directory(path.parts) as fd:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            need(
                stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                "Peta dan panduan harus berupa file biasa.",
            )
            data = graph._Scan().read(fd, name, info)
            need(data is not None, "Berkas tidak terbaca atau melebihi 256 KiB.")
            if name == discovery.SKILL:
                clean(data, graph.MAX_FILE_BYTES)
            return data
    except FileNotFoundError:
        return None


def features(root):
    data = _read(root, discovery.FEATURES)
    if data is None:
        return []
    try:
        doc = json.loads(data, object_pairs_hook=unique_keys)
    except RecursionError:
        raise ValueError("Peta terlalu dalam.") from None
    need(
        isinstance(doc, dict) and isinstance(doc.get("features"), list), "Gunakan daftar features."
    )
    for row in doc["features"]:
        need(isinstance(row, dict), "Fitur tidak valid.")
        slug(row.get("id"))
        for field in ("goal", "role", "expected"):
            clean(row.get(field), 2000)
        for field in (
            "entries",
            "prerequisites",
            "steps",
            "limits",
            "scenarios",
            "data",
            "selectors",
        ):
            _strings(row.setdefault(field, []))
        for name in row["scenarios"]:
            slug(name)
        need(isinstance(row.get("sources"), list) and row["sources"], "Fitur memerlukan sumber.")
        for ref in row["sources"]:
            need(
                isinstance(ref, dict)
                and isinstance(ref.get("path"), str)
                and not Path(ref["path"]).is_absolute()
                and ".." not in Path(ref["path"]).parts
                and type(ref.get("line")) is int
                and ref["line"] > 0,
                "Sumber perlu file relatif dan baris.",
            )
            if "test" in ref:
                clean(ref["test"], 500)
        clean(encode(row), 24000)
    return doc["features"]


def _one(items, feature_id):
    matches = [f for f in items if f["id"] == slug(feature_id)]
    need(len(matches) == 1, "ID fitur tidak ada atau ganda. Periksa ork catalog audit.")
    return matches[0]


def feature(root, feature_id):
    return _one(features(root), feature_id)


def mapped(s, alias, root):
    items = features(root)
    for test in lab_data.regressions(s, alias):
        for item in items:
            if item["id"] == test["feature_id"]:
                if test["scenario_id"] not in item["scenarios"]:
                    item["scenarios"].append(test["scenario_id"])
                item.setdefault("regressions", []).append(test)
    return items
