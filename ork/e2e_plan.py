"""Bounded browser inputs and independent operator-approved business expectations."""

import ast
import hashlib
import operator
import re

from . import auto_scenarios, behavior, qa_plan
from . import scenario_contracts as contracts
from .common import clean, encode, need, slug

PATH = re.compile(r"[A-Za-z]\w*(?:\.[A-Za-z]\w*|\[\d{1,3}\])*", re.ASCII)
OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _parse(text):
    try:
        node = ast.parse(clean(text, 256), mode="eval").body
    except (SyntaxError, RecursionError):
        raise ValueError("Rumus bisnis tidak sah.") from None
    nodes = list(ast.walk(node))
    need(len(nodes) <= 64, "Rumus terlalu panjang.")
    for part in nodes:
        need(
            type(part)
            in (ast.Name, ast.Load, ast.IfExp, ast.Constant, ast.BinOp, ast.Compare, *OPS),
            "Operator rumus tidak didukung.",
        )
        if isinstance(part, ast.Compare):
            need(len(part.ops) == 1, "Gunakan perbandingan tunggal.")
        if isinstance(part, ast.Constant):
            need(type(part.value) in (int, bool, str), "Gunakan integer, boolean atau string.")
    return node


def _value(node, row):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        need(node.id in row, "Kolom rumus bisnis tidak ditemukan.")
        return row[node.id]
    if isinstance(node, ast.IfExp):
        flag = _value(node.test, row)
        need(type(flag) is bool, "Kondisi rumus harus boolean.")
        return _value(node.body if flag else node.orelse, row)
    left = _value(node.left, row)
    if isinstance(node, ast.Compare):
        right = _value(node.comparators[0], row)
        need(type(left) is type(right), "Tipe perbandingan rumus berbeda.")
        return OPS[type(node.ops[0])](left, right)
    right = _value(node.right, row)
    need(type(left) is type(right) is int, "Operasi hitung memerlukan integer.")
    need(right or not isinstance(node.op, (ast.FloorDiv, ast.Mod)), "Pembagian nol dalam rumus.")
    result = OPS[type(node.op)](left, right)
    need(abs(result) <= 10**15, "Hasil rumus terlalu besar.")
    return result


def validate(config):
    need(isinstance(config, dict), "Periksa konfigurasi e2e.")
    slug(config.get("frontend"))
    argv = config.get("server")
    need(
        isinstance(argv, list)
        and 1 <= len(argv) <= 128
        and all(isinstance(a, str) and a for a in argv),
        "Isi argv server e2e.",
    )
    clean(" ".join(argv))
    steps = config.get("steps", [])
    need(isinstance(steps, list) and len(steps) <= 3, "Maksimal tiga halaman lanjutan.")
    _validate_page(
        {k: v for k, v in config.items() if k not in ("frontend", "server", "steps")}, False
    )
    pages = {config["page"]}
    for step in steps:
        _validate_page(step, True)
        need(step["page"] not in pages, "Halaman berulang.")
        pages.add(step["page"])
    behavior._canonical(config, 16384)


def _validate_page(config, following):
    required = {"operation", "page", "submit", "display", "rules"}
    if following:
        required.update(("via", "carry"))
    need(
        isinstance(config, dict) and required <= config.keys() <= required | {"schema_only"},
        "Periksa konfigurasi halaman e2e.",
    )
    slug(config["operation"])
    if following:
        via = config["via"]
        need(
            isinstance(via, str) and 1 <= len(via) <= 200 and qa_plan.SELECTOR.fullmatch(via),
            "Gunakan selector navigasi sederhana.",
        )
        carry = config["carry"]
        need(
            isinstance(carry, dict)
            and len(carry) <= 6
            and all(
                isinstance(v, str) and len(v) <= 120 and PATH.fullmatch(v) for v in carry.values()
            ),
            "Periksa pemetaan respons sebelumnya.",
        )
    if "schema_only" in config:
        need(
            config["schema_only"] is True and config["rules"] == {}, "Mode schema_only tanpa rumus."
        )
    need(
        re.fullmatch(r"/[A-Za-z0-9_./-]*", clean(config["page"], 200))
        and not config["page"].startswith("//")
        and ".." not in config["page"]
        and config["page"] == config["page"].strip(),
        "Gunakan path halaman lokal.",
    )
    for mapping in [config["display"]] + ([] if config.get("schema_only") else [config["rules"]]):
        need(
            isinstance(mapping, dict)
            and 1 <= len(mapping) <= 8
            and all(isinstance(k, str) and len(k) <= 120 and PATH.fullmatch(k) for k in mapping),
            "Periksa jalur respons e2e.",
        )
    for selector in [config["submit"], *config["display"].values()]:
        need(
            isinstance(selector, str)
            and 1 <= len(selector) <= 200
            and qa_plan.SELECTOR.fullmatch(selector),
            "Gunakan selector CSS sederhana.",
        )
    for expr in config["rules"].values():
        _parse(expr)


def parts(path):
    return [int(k) if k.isdigit() else k for k in re.findall(r"\w+", path)]


def _field(spec, path):
    for part in parts(path):
        if isinstance(part, int):
            need(spec["type"] == "array" and part < spec["maxItems"], "Indeks di luar skema.")
            spec = spec["items"]
        else:
            need(part in spec.get("properties", {}), "Kolom tidak ada dalam skema respons.")
            spec = spec["properties"][part]
    need(spec["type"] in contracts.TYPES, "Pilih nilai skalar untuk e2e.")
    return spec


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def targets(tasks, backend, frontend):
    return {
        t["project"] + "/" + name: t["task_id"]
        for t in tasks
        if t["project"] in (backend, frontend)
        for name in t["files"]
    }


def prepare(root, tasks, backend, config):
    frontend = config["frontend"]
    files = targets(tasks, backend, frontend)
    need(
        backend != frontend and {p.split("/", 1)[0] for p in files} == {frontend, backend},
        "E2E memerlukan perubahan backend dan frontend.",
    )
    changed = {p.split("/", 1)[1] for p in files if p.startswith(backend + "/")}
    operations = contracts.operations(root / backend, changed)
    plan = scenarios(operations, config)
    return {**plan, "targets": files, "plan_sha256": digest([config, plan])}


def scenarios(operations, config):
    pages = []
    bounds = set()
    for page in [config, *config.get("steps", [])]:
        op = page["operation"]
        contract = operations.get(contracts.normalize(op))
        need(
            contract and contract["operation"] == op,
            "Operasi e2e tidak tersedia di openapi.json asli.",
        )
        if not pages:
            params = list(contract["request"]["properties"])
        else:
            props = contract["request"]["properties"]
            carry = page["carry"]
            need(carry.keys() <= props.keys(), "Kolom carry tidak ada pada permintaan.")
            for name, spec in props.items():
                if name in carry:
                    source = _field(pages[-1]["contract"]["response"], carry[name])
                    need(source["type"] == spec["type"], "Tipe carry tidak cocok.")
                else:
                    need(
                        pages[0]["contract"]["request"]["properties"].get(name) == spec,
                        "Masukan lanjutan memerlukan carry atau properti awal yang sama.",
                    )
        response = contract["response"]
        for path in page["display"]:
            _field(response, path)
        rules = {key: _parse(expr) for key, expr in page["rules"].items()}
        for expr in rules.values():
            for n in ast.walk(expr):
                if isinstance(n, ast.Name):
                    need(n.id in params, "Kolom rumus bisnis tidak ditemukan.")
                if (
                    isinstance(n, ast.Compare)
                    and isinstance(n.left, ast.Name)
                    and isinstance(n.comparators[0], ast.Constant)
                    and type(n.comparators[0].value) is int
                ):
                    bounds.add((n.left.id, n.comparators[0].value))
        pages.append({"contract": contract, "rules": rules})
    contract = pages[0]["contract"]
    rows = auto_scenarios._inputs(params, contracts.samples(contract), bounds)
    inputs = [dict(zip(params, row, strict=True)) for row in rows[:16]]
    for page in pages:
        rules = page.pop("rules")
        fields = {key: _field(page["contract"]["response"], key) for key in rules}
        expected = [{key: _value(expr, row) for key, expr in rules.items()} for row in inputs]
        need(
            all(
                contracts.valid(value, fields[key])
                for row in expected
                for key, value in row.items()
            ),
            "Hasil rumus bertentangan dengan skema.",
        )
        page["expected"] = expected
    plan = {**pages[0], "inputs": inputs}
    if len(pages) > 1:
        plan["steps"] = pages[1:]
    behavior._canonical(plan, 32768)
    return plan


def passed(run):
    configured = {k: t["e2e"] for k, t in (run.get("automatic") or {}).items() if "e2e" in t}
    observed = run.get("e2e", {})
    if not isinstance(observed, dict) or configured.keys() != observed.keys():
        return False
    for alias, config in configured.items():
        data = observed[alias]
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("inputs"), list)
            or not isinstance(data.get("expected"), list)
        ):
            return False
        plan = {k: data.get(k) for k in ("contract", "inputs", "expected")}
        if "regressions" in data:
            plan["regressions"] = data["regressions"]
            if not isinstance(plan["regressions"], dict) or any(
                type(i) is not int or not 0 <= i < len(data["inputs"])
                for i in plan["regressions"].values()
            ):
                return False
        if config.get("steps"):
            plan["steps"] = data.get("steps")
            if (
                not isinstance(plan["steps"], list)
                or len(plan["steps"]) != len(config["steps"])
                or data.get("completed_steps") != len(plan["inputs"]) * (len(plan["steps"]) + 1)
            ):
                return False
        if not (
            data.get("state") == "PASS"
            and data.get("mismatches") == 0
            and data.get("failed_indexes", []) == []
            and data.get("targets") == targets(run["tasks"], alias, config["frontend"])
            and data.get("plan_sha256") == digest([config, plan])
            and data.get("cases") == len(plan["inputs"]) == len(plan["expected"]) > 0
            and data.get("examples") == []
            and all(
                isinstance(data.get(k), str) and re.fullmatch("[0-9a-f]{64}", data[k])
                for k in ("build_id", "outputs_sha256")
            )
        ):
            return False
    return True
