"""Audit internal imports, including imports in functions, without loading Ork."""

import ast
import json
import sys
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def imports(node, package=()):
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name.startswith("ork."):
                yield alias.name[4:]
        return
    if not isinstance(node, ast.ImportFrom):
        return
    parts = node.module.split(".") if node.module else []
    if node.level:
        base = [*package[: len(package) - node.level + 1], *parts]
    elif parts and parts[0] == "ork":
        base = parts[1:]
    else:
        return
    if base:
        yield ".".join(base)
    for alias in node.names:
        yield ".".join([*base, alias.name])


def analyze(folder):
    sources = {}
    for path in folder.rglob("*.py"):
        parts = path.relative_to(folder).with_suffix("").parts
        if parts[-1] == "__init__":
            if not path.read_bytes().strip():
                continue
            parts = parts[:-1]
        sources[".".join(parts)] = path
    graph = {name: set() for name in sources}
    transactions = Counter()
    for name, path in sources.items():
        package = path.relative_to(folder).parent.parts
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
            graph[name].update(dep for dep in imports(node, package) if dep in sources)
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "tx"
            ):
                transactions[name] += 1
    return graph, transactions


def cycles(graph):
    reachable = {name: deps.copy() for name, deps in graph.items()}
    for via in graph:
        for deps in reachable.values():
            if via in deps:
                deps.update(reachable[via])
    return sorted(
        {
            tuple(sorted(dep for dep in deps if name in reachable[dep]))
            for name, deps in reachable.items()
            if name in deps
        }
    )


def summary(folder):
    graph, tx = analyze(folder)
    return {
        "modules": len(graph),
        "imports": sum(map(len, graph.values())),
        "imports_store": sum("store" in deps for deps in graph.values()),
        "cycles": cycles(graph),
        "transactions": tx.total(),
        "owners": len(tx),
        "by_module": tx,
    }


class Structure(unittest.TestCase):
    def test_nested_imports_and_separate_cycles(self):
        tree = ast.parse("def run():\n from . import b\n from ork.c import get\n import ork.d")
        self.assertEqual(
            {d for node in ast.walk(tree) for d in imports(node)}, {"b", "c", "c.get", "d"}
        )
        graph = {"a": {"b"}, "b": {"a", "c"}, "c": {"d"}, "d": {"c"}, "e": {"a"}}
        self.assertEqual(cycles(graph), [("a", "b"), ("c", "d")])

    def test_subpackage_imports(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "child").mkdir()
            (root / "x.py").write_text("from ork.child import y as use")
            (root / "child" / "y.py").write_text("def call():\n from ..x import work")
            graph, _ = analyze(root)
            self.assertEqual(cycles(graph), [("child.y", "x")])

    def test_existing_boundaries(self):
        graph, tx = analyze(ROOT / "ork")
        self.assertLessEqual({name for name, deps in graph.items() if "store" in deps}, {"cli"})
        self.assertFalse(graph["common"])
        self.assertLessEqual(graph["sources"], {"common"})
        self.assertEqual(cycles(graph), [])
        self.assertFalse(
            set(tx)
            & {
                "cli",
                "mcp",
                "dashboard",
                "tasks",
                "grants",
                "dependencies",
                "evidence",
                "snapshots",
                "review_records",
            }
        )
        self.assertFalse(graph["evidence"] & {"verify", "jobs", "reviews", "qa_local"})
        self.assertLessEqual(tx["store"], 2)
        self.assertEqual(tx["reservations"], 1)
        self.assertFalse(graph["store"] & {"jobs", "scheduler", "testplan", "checkouts"})
        self.assertEqual(graph["database"], {"common"})


if __name__ == "__main__":
    print(
        json.dumps(summary((Path(sys.argv[1]) if sys.argv[1:] else ROOT) / "ork"), sort_keys=True)
    )
