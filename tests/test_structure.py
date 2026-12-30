"""Audit internal imports, including imports in functions, without loading Ork."""

import ast
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def imports(node):
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name.startswith("ork."):
                yield alias.name[4:]
    elif isinstance(node, ast.ImportFrom):
        if node.level == 1 and node.module:
            yield node.module
        elif (node.level == 1 and not node.module) or node.module == "ork":
            yield from (alias.name for alias in node.names)
        elif node.module and node.module.startswith("ork."):
            yield node.module[4:]


def analyze(folder):
    sources = {p.stem: p for p in folder.glob("*.py") if p.stem != "__init__"}
    graph = {name: set() for name in sources}
    transactions = Counter()
    for name, path in sources.items():
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
            graph[name].update(dep for dep in imports(node) if dep in sources)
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
        self.assertEqual({d for node in ast.walk(tree) for d in imports(node)}, {"b", "c", "d"})
        graph = {"a": {"b"}, "b": {"a", "c"}, "c": {"d"}, "d": {"c"}, "e": {"a"}}
        self.assertEqual(cycles(graph), [("a", "b"), ("c", "d")])

    def test_existing_boundaries(self):
        graph, tx = analyze(ROOT / "ork")
        self.assertLessEqual({name for name, deps in graph.items() if "store" in deps}, {"cli"})
        self.assertFalse(graph["common"])
        self.assertLessEqual(graph["sources"], {"common"})
        self.assertLessEqual(sum(map(len, cycles(graph))), 12)
        self.assertLessEqual(tx["store"], 2)
        self.assertEqual(tx["reservations"], 1)
        self.assertFalse(set(tx) & {"tasks", "grants"})
        self.assertFalse(graph["store"] & {"jobs", "scheduler", "testplan", "checkouts"})
        self.assertEqual(graph["database"], {"common"})


if __name__ == "__main__":
    print(
        json.dumps(summary((Path(sys.argv[1]) if sys.argv[1:] else ROOT) / "ork"), sort_keys=True)
    )
