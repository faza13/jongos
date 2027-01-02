"""Derive bounded differential tests for approved discovery commands."""

import ast
import hashlib
import itertools
import json
import re
from dataclasses import dataclass

from . import (
    behavior,
    diff_files,
    scenario_runners,
    scenario_sources,
)
from . import scenario_contracts as contracts
from .common import encode, need, unique_keys


def _discovery(argv):
    return bool(scenario_runners.framework(argv))


def _tree(path):
    try:
        if not path.is_symlink() and path.is_file() and path.stat().st_size <= 131072:
            return ast.parse(path.read_bytes())
    except (ValueError, SyntaxError, RecursionError, OSError):
        pass
    return ast.Module(body=[], type_ignores=[])


def _literal(node):
    if isinstance(node, ast.Constant) and type(node.value) in (bool, int, str):
        if isinstance(node.value, str) and not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", node.value):
            return None
        if type(node.value) is int and abs(node.value) > 10**9:
            return None
        return node.value
    return None


def _examples(folder, changed, pytest):
    samples = {}
    paths = set(folder.glob("test_*.py" if pytest else "test*.py"))
    if pytest:
        paths.update(folder.glob("*_test.py"))
    for path in sorted(paths)[:32]:
        if path.name in changed:
            continue
        tree = _tree(path)
        imports = {
            a.asname or a.name: (stmt.module, a.name)
            for stmt in tree.body
            if isinstance(stmt, ast.ImportFrom) and not stmt.level
            for a in stmt.names
        }
        methods = (
            fn
            for cls in tree.body
            if isinstance(cls, ast.ClassDef) and not cls.decorator_list
            for fn in cls.body
            if isinstance(fn, ast.FunctionDef)
            and fn.name.startswith("test")
            and not fn.decorator_list
        )
        if pytest:
            methods = itertools.chain(
                methods,
                (
                    fn
                    for fn in tree.body
                    if isinstance(fn, ast.FunctionDef)
                    and fn.name.startswith("test")
                    and not fn.decorator_list
                ),
            )
        for node in itertools.chain.from_iterable(ast.walk(fn) for fn in methods):
            if (
                pytest
                and isinstance(node, ast.Assert)
                and isinstance(node.test, ast.Compare)
                and len(node.test.ops) == 1
                and isinstance(node.test.ops[0], ast.Eq)
            ):
                call, expected = node.test.left, node.test.comparators[0]
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "self"
                and node.func.attr == "assertEqual"
                and len(node.args) == 2
            ):
                call, expected = node.args
            else:
                continue
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id in imports
                and not call.keywords
            ):
                continue
            args = [_literal(a) for a in call.args]
            value = _literal(expected)
            if None not in args and value is not None and 1 <= len(args) <= 6:
                samples.setdefault(
                    (imports[call.func.id][0] + ".py", imports[call.func.id][1]), {}
                )[encode(args)] = encode(value)
    return samples


def _signature(fn):
    args = fn.args
    if (
        fn.name.startswith("_")
        or fn.decorator_list
        or args.vararg
        or args.kwarg
        or args.kwonlyargs
        or args.defaults
        or args.posonlyargs
    ):
        return None
    # Restrict extra invocations to simple calculations already exercised by tests.
    for node in ast.walk(fn):
        if isinstance(
            node,
            (
                ast.Import,
                ast.ImportFrom,
                ast.Global,
                ast.Nonlocal,
                ast.Yield,
                ast.YieldFrom,
                ast.With,
                ast.While,
                ast.For,
                ast.Delete,
                ast.Lambda,
            ),
        ):
            return None
        if isinstance(node, ast.Attribute) and not (
            isinstance(node.ctx, ast.Load)
            and isinstance(node.value, ast.Name)
            and node.attr.isupper()
            and not node.attr.startswith("_")
        ):
            return None
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name)
            and node.func.id
            in {"abs", "min", "max", "int", "round", "bool", "divmod", "ceil", "floor"}
        ):
            return None
        if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
            return None
    return tuple(arg.arg for arg in args.args)


def _limits(fn, constants):
    def number(node):
        if isinstance(node, ast.Name):
            return constants.get(node.id)
        return _literal(node)

    for node in ast.walk(fn):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            for a, b in itertools.pairwise(operands):
                for var, const in ((a, b), (b, a)):
                    if isinstance(var, ast.Name) and type(number(const)) is int:
                        yield var.id, number(const)
                    elif (
                        isinstance(var, ast.Subscript)
                        and isinstance(_literal(var.slice), str)
                        and type(number(const)) is int
                    ):
                        yield _literal(var.slice), number(const)
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, (ast.FloorDiv, ast.Mod, ast.Div))
            and type(number(node.right)) is int
        ):
            for var in ast.walk(node.left):
                if isinstance(var, ast.Name):
                    yield var.id, number(node.right)


def _inputs(params, seeds, limits):
    domains = []
    for i, param in enumerate(params):
        vals = [row[i] for row in seeds]
        if len({type(v) for v in vals}) != 1:
            return []
        if type(vals[0]) is bool:
            choices = [False, True]
        elif type(vals[0]) is int:
            low, high = min(vals), max(vals)
            points = sorted(v for name, v in limits if name == param and low <= v <= high)
            points += [0, low, high, (low + high) // 2]
            choices = [v + d for v in points for d in (0, -1, 1) if low <= v + d <= high]
        else:
            choices = []
        domains.append(list(dict.fromkeys(choices + vals))[:24])
    # Rotate through each dimension before filling the remaining Cartesian product.
    cases = {}
    for sample in seeds:
        cases[encode(sample)] = sample
    for rotation in range(len(domains)):
        for depth in range(max(map(len, domains))):
            sample = [
                values[(depth + (i == rotation)) % len(values)] for i, values in enumerate(domains)
            ]
            cases[encode(sample)] = sample
            if len(cases) >= 128:
                return list(cases.values())
    for row in itertools.product(*domains):
        cases[encode(row)] = list(row)
        if len(cases) >= 128:
            break
    return list(cases.values())


def _annotation(node):
    if isinstance(node, ast.Subscript):
        node = node.value
    return None if node is None else getattr(node, "id", "?")


def _python(path):
    body = _tree(path).body
    constants = {
        n.targets[0].id: _literal(n.value)
        for n in body
        if isinstance(n, ast.Assign)
        and len(n.targets) == 1
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id.isupper()
    }
    structures = {}
    for cls in body:
        if isinstance(cls, ast.ClassDef) and any(_annotation(b) == "TypedDict" for b in cls.bases):
            fields = {}
            for f in cls.body:
                if isinstance(f, ast.AnnAssign) and isinstance(f.target, ast.Name):
                    kind = _annotation(f.annotation)
                    fields[f.target.id] = contracts.ALIASES.get(kind, kind)
            structures[cls.name] = fields
    for fn in body:
        if isinstance(fn, ast.FunctionDef) and (params := _signature(fn)):
            yield (
                fn.name,
                params,
                [_annotation(a.annotation) for a in fn.args.args],
                structures,
                _annotation(fn.returns),
                list(_limits(fn, constants)),
            )


@dataclass
class Target:
    path: str
    owner: str
    name: str
    framework: str
    edges: list
    samples: dict
    binding: object = None


def _candidates(folder, changed, runner):
    python = runner in ("pytest", "unittest")
    php = runner == "phpunit"
    if php and (not (folder / "tests").is_dir() or (folder / "tests").is_symlink()):
        return
    ext = "py" if python else "php" if php else "(?:js|mjs|ts)"
    examples = (
        _examples(folder, changed, runner == "pytest")
        if python
        else scenario_sources.examples(folder, changed, php)
    )
    specs = contracts.operations(folder, changed)
    for path, owner in sorted(changed.items()):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*\." + ext, path):
            continue
        functions = _python if python else scenario_sources.functions
        for name, params, types, structures, returns, edges in functions(folder / path):
            samples = examples.get((path, name), {})
            item = Target(folder.name + "/" + path, owner, name, runner, edges, samples)
            spec = specs.get(contracts.normalize(name))
            if spec:
                item.binding = contracts.binding(spec, params, types, structures, returns)
                if item.binding:
                    yield tuple(spec["request"]["properties"]), spec, item
            elif (
                contracts.normalize(name) not in specs
                and len(samples) >= 2
                and all(
                    len(row) == len(params)
                    and all(
                        contracts.compatible(
                            t, contracts.ALIASES.get(type(v).__name__, type(v).__name__)
                        )
                        for t, v in zip(types, row, strict=True)
                    )
                    and contracts.compatible(
                        returns, contracts.ALIASES.get(type(value).__name__, type(value).__name__)
                    )
                    for args, out in samples.items()
                    for row, value in [(json.loads(args), json.loads(out))]
                )
            ):
                yield params, None, item


def discover(root, tasks, commands):
    groups = {}
    for alias, rule in sorted(commands.items()):
        runner = scenario_runners.framework(rule["argv"])
        if "behavior" in rule or not runner:
            continue
        changed = {p: t["task_id"] for t in tasks if t["project"] == alias for p in t["files"]}
        for params, spec, item in _candidates(root / alias, changed, runner):
            key = (params, spec["digest"] if spec else None)
            groups.setdefault(key, (spec, []))[1].append(item)
    plans = []
    for (params, _), (spec, items) in groups.items():
        targets = {t.path: t.owner for t in items}
        if len(set(targets.values())) < 2 or len(items) != len(targets) or len(items) > 12:
            continue
        metadata = {}
        if spec:
            seeds = contracts.samples(spec)
            metadata = {"contract": spec, "bindings": {t.path: t.binding for t in items}}
        else:
            shared = set.intersection(*(set(t.samples.items()) for t in items))
            if len({v for _, v in shared}) < 2:
                continue
            seeds = [json.loads(args) for args, _ in sorted(shared)[:24]]
        names = {contracts.normalize(p): p for p in params}
        limits = {
            (names.get(contracts.normalize(k), k) if spec else k, v)
            for t in items
            for k, v in t.edges
        }
        inputs = _inputs(params, seeds, limits)
        if spec:
            inputs = [dict(zip(params, row, strict=True)) for row in inputs]
        elif len(inputs) <= len(seeds):
            continue
        try:
            behavior.validate({"inputs": inputs, "targets": list(targets)})
            if spec:
                behavior._canonical(spec, 16384)
        except ValueError:
            continue
        plans.append(
            {
                "targets": targets,
                "functions": {t.path: t.name for t in items},
                "frameworks": {t.path: t.framework for t in items},
                "parameters": list(params),
                "seeds": 0 if spec else len(seeds),
                "inputs": inputs,
                **metadata,
            }
        )
        if len(plans) == 4:
            break
    return plans


def pin(plans, previous):
    for old in previous.get("generated_scenarios", []):
        current = next(
            (
                p
                for p in plans
                if all(
                    p.get(k) == old.get(k)
                    for k in ("functions", "parameters", "bindings", "contract")
                )
                and ("frameworks" not in old or p["frameworks"] == old["frameworks"])
            ),
            None,
        )
        need(current, "Target skenario otomatis hilang atau berubah. Periksa revisi.")
        current.update(inputs=old["inputs"], seeds=old["seeds"])


def _arguments(scenario, path):
    binding = scenario.get("bindings", {}).get(path)
    rows = scenario["inputs"]
    if binding == "object":
        return [[row] for row in rows]
    if binding:
        return [[row[k] for k in binding] for row in rows]
    return rows


def prepare(root, alias, plans):
    tests = [
        (str(i) + ":" + path, path.split("/", 1)[1], name, _arguments(scenario, path))
        for i, scenario in enumerate(plans)
        for path, name in scenario["functions"].items()
        if path.startswith(alias + "/")
    ]
    if not tests:
        return None
    path, code = scenario_runners.module(root / alias, tests)
    with path.open("xb") as f:
        f.write(code)
    return path, hashlib.sha256(code).hexdigest(), {test[0] for test in tests}


def collect(prepared):
    path, digest, keys = prepared
    need(
        path.parent.resolve() == path.parent
        and not path.is_symlink()
        and path.is_file()
        and path.stat().st_size <= 1048576,
        "Modul tes otomatis hilang atau berubah.",
    )
    src = diff_files._file(path.parent, path.name)
    need(src and src.digest() == digest, "Modul tes otomatis berubah.")
    output = path.with_suffix(".json")
    need(
        not output.is_symlink() and output.is_file() and output.stat().st_size <= 65536,
        "Bukti skenario hilang atau terlalu besar.",
    )
    data = diff_files._file(path.parent, output.name)
    need(data, "Bukti skenario otomatis hilang.")
    try:
        result = json.loads(data.data, object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):
        raise ValueError("Bukti skenario otomatis tidak sah.") from None
    need(isinstance(result, dict) and result.keys() == keys, "Target skenario tidak lengkap.")
    behavior._canonical(result, 65536)
    return result


def compare(plans, measurements, baseline):
    for i, scenario in enumerate(plans):
        actual = {p: measurements[str(i) + ":" + p] for p in scenario["targets"]}
        scenario.update(behavior.observe(scenario, behavior.MARKER + encode(actual)))
        if "contract" in scenario:
            schema = scenario["contract"]["response"]
            invalid = {
                path: sum(not contracts.valid(v, schema) for v in values)
                for path, values in actual.items()
            }
            if any(invalid.values()):
                scenario.update(state="FAIL", invalid_responses=invalid)
        scenario["files_sha256"] = {p: baseline[p] for p in actual}


def passed(run):
    for scenario in run.get("generated_scenarios", []):
        targets = list(scenario["functions"])
        if set(targets) != set(scenario["targets"]) or len(set(scenario["targets"].values())) < 2:
            return False
        spec = {"targets": targets, "inputs": scenario["inputs"]}
        if (
            not behavior.passed({"behavior": spec}, run["tasks"], {"behavior": scenario})
            or scenario.get("state") != "PASS"
        ):
            return False
    return True
