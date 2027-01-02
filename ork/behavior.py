"""Compare observed outputs in an approved integration run, independently of reports."""

import hashlib
import json
import re

from .common import clean, encode, need, slug, unique_keys

MARKER = "ORK_BEHAVIOR "


def _canonical(value, limit):
    try:
        text = json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)
        need(len(text.encode()) <= limit, "Data perilaku terlalu besar.")
        # Check decoded strings as well as keys before persisting any examples.
        for token in re.findall(r'"(?:[^"\\]|\\.)*"', text):
            word = json.loads(token)
            need(
                not re.search(
                    r"(?i)^(authorization|cookie|password|passwd|token|api[_-]?key|secret)$", word
                ),
                "Gunakan data uji tanpa rahasia.",
            )
            if word.strip():
                clean(word, limit)
        return clean(text, limit)
    except (RecursionError, TypeError, ValueError):
        raise ValueError("Periksa ukuran, format JSON dan kerahasiaan data perilaku.") from None


def validate(spec):
    need(
        isinstance(spec, dict) and set(spec) == {"targets", "inputs"},
        "Isi targets dan inputs perilaku.",
    )
    paths, inputs = spec["targets"], spec["inputs"]
    need(isinstance(paths, list) and 2 <= len(paths) <= 12, "Pilih 2–12 target perilaku.")
    for path in paths:
        need(clean(path, 256) == path and "/" in path, "Gunakan alias/file.")
        alias, *parts = path.split("/")
        slug(alias)
        need(
            all(p.lower() not in ("", ".", "..", ".git") for p in parts)
            and not any(c in path for c in "\\*?[]\r\n"),
            "Gunakan file relatif tanpa pola.",
        )
    need(len(set(paths)) == len(paths), "Target perilaku ganda.")
    need(isinstance(inputs, list) and 1 <= len(inputs) <= 128, "Berikan 1–128 masukan.")
    _canonical(inputs, 16384)


def plan(spec, tasks):
    owners = {f"{t['project']}/{path}": t["task_id"] for t in tasks for path in t["files"]}
    targets = {p: owners[p] for p in spec["targets"] if p in owners}
    if len(set(targets.values())) < 2:
        return None
    return {"targets": targets, "inputs": spec["inputs"]}


def environment(plan):
    return {
        "ORK_BEHAVIOR_INPUTS": encode(plan["inputs"]),
        "ORK_BEHAVIOR_TARGETS": encode(list(plan["targets"])),
    }


def observe(plan, text):
    lines = [line for line in text.splitlines() if line.startswith(MARKER)]
    need(len(lines) == 1 and len(lines[0]) <= 65536, "Perlu tepat satu baris ORK_BEHAVIOR.")
    try:
        values = json.loads(lines[0][len(MARKER) :], object_pairs_hook=unique_keys)
    except (RecursionError, ValueError):
        raise ValueError("JSON ORK_BEHAVIOR tidak valid.") from None
    targets, inputs = plan["targets"], plan["inputs"]
    need(
        isinstance(values, dict)
        and values.keys() == targets.keys()
        and all(isinstance(row, list) and len(row) == len(inputs) for row in values.values()),
        "Cakupan target atau jumlah keluaran ORK_BEHAVIOR tidak cocok.",
    )
    payload = _canonical(values, 65536)
    examples = []
    mismatches = 0
    for index, sample in enumerate(inputs):
        actual = {target: values[target][index] for target in targets}
        if len({encode(value) for value in actual.values()}) > 1:
            mismatches += 1
            if len(examples) < 3:
                examples.append({"index": index, "input": sample, "actual": actual})
    return {
        "state": "FAIL" if mismatches else "PASS",
        "targets": targets,
        "cases": len(inputs),
        "mismatches": mismatches,
        "examples": examples,
        "outputs_sha256": hashlib.sha256(payload.encode()).hexdigest(),
    }


def passed(rule, tasks, check):
    if "behavior" not in rule:
        return True
    active = plan(rule["behavior"], tasks)
    evidence = check.get("behavior", {})
    if active is None:
        return evidence.get("state") == "INACTIVE"
    return (
        evidence.get("state") == "PASS"
        and evidence.get("targets") == active["targets"]
        and evidence.get("cases") == len(active["inputs"])
        and evidence.get("mismatches") == 0
        and set(evidence.get("files_sha256", {})) == set(active["targets"])
        and bool(evidence.get("outputs_sha256"))
    )
