"""Bounded, read-only hints. Never import or invoke the inspected project's scripts."""

import hashlib
import json
import re
import tomllib
from collections import defaultdict
from pathlib import Path

from . import graph

FEATURES = "ork-features.json"
SKILL = "ork-verification.md"


class Sources(graph._Scan):
    extensions = graph._EXTENSIONS | {".md", ".sh", ".html"}
    skip = graph._SKIP - {"test", "tests", "__tests__", "fixtures"}
    ignore = re.compile(r"(?i)(?:^|[._-])(?:configs?|settings|env|environment|min)(?:[._-]|$)")
    names = frozenset(
        {
            "Makefile",
            "pyproject.toml",
            "package.json",
            "go.mod",
            "requirements.txt",
            "composer.json",
        }
    )


_COMMAND = re.compile(
    r"(?:^|[\s`$>])((?:(?:npm|yarn|pnpm) (?:run )?(?:test|build|dev|start|serve)(?::[\w-]+)?"
    r"|(?:python3?|python3? -B) -m (?:unittest(?: discover)?|pytest)"
    r"(?: (?:-s [\w./-]+|-v|-q|tests?[./][\w./-]+))*|go test \./\.\.\."
    r"|make (?:test|build|serve)|pytest|node --test(?: --test-reporter=tap)?"
    r"(?: [\w./-]+\.(?:[mc]?js|ts))*|php artisan (?:test|serve)))(?=[\s`]|$)"
)
_TEST = re.compile(r"""(?:\bdef (test_\w+)\s*\(|\b(?:test|it)\(\s*["']([^"'\n]{1,160})["'])""")
_MENU = re.compile(r"\*\*([^*\n]{1,120}→[^*\n]{1,120})\*\*")
_DEP = re.compile(r"[@\w./-]{1,96}")
_LANGUAGES = {
    ".py": "Python",
    ".go": "Go",
    ".php": "PHP",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".jsx": "React",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".vue": "Vue",
    ".sh": "Shell",
}
_MANIFESTS = {
    "package.json": "Node.js",
    "pyproject.toml": "Python",
    "composer.json": "PHP",
    "go.mod": "Go",
    "requirements.txt": "Python",
}


def _line(source, value):
    pos = source.find(value)
    return source.count("\n", 0, max(0, pos)) + 1


def _purpose(command):
    if "test" in command:
        return "test"
    return "build" if "build" in command else "start"


def _dependencies(name, text):
    if name == "go.mod":
        yield from re.findall(r"(?m)^(?:require |\s+)([\w./-]+) v[0-9]", text)
    elif name == "requirements.txt":
        yield from re.findall(r"(?m)^([\w.-]+)(?=\s*(?:[~=<>!]|$))", text)
    elif name == "pyproject.toml":
        data = tomllib.loads(text).get("project", {})
        if isinstance(data, dict) and isinstance(data.get("dependencies"), list):
            for dep in data["dependencies"]:
                if isinstance(dep, str) and (match := re.match(r"[\w.-]+", dep)):
                    yield match[0]
    else:
        data = json.loads(text)
        for key in ("dependencies", "devDependencies", "require", "require-dev"):
            if isinstance(data, dict) and isinstance(data.get(key), dict):
                yield from data[key]


def scan(root):
    scanner = Sources()
    sources = {str(path): text for path, text in scanner.sources(root)}
    manifest_dirs = {Path(p).parent for p in sources if Path(p).name in _MANIFESTS}
    technologies, commands, dependencies, data, entries, apps = [], [], [], [], [], []
    seen = set()
    purpose = defaultdict(set)
    for name, text in sources.items():
        path = Path(name)
        if name == SKILL:
            continue
        app = str(next((p for p in path.parents if p in manifest_dirs), Path(".")))

        def ref(line, name=name, app=app):
            return {"path": name, "line": line, "app": app}

        def command(argv, line, app=app, ref=ref):
            purpose[app, _purpose(" ".join(argv))].add(tuple(argv))
            commands.append(dict(ref(line), argv=argv))

        language = _MANIFESTS.get(path.name) or _LANGUAGES.get(path.suffix)
        if language and (app, language) not in seen:
            technologies.append(dict(ref(1), name=language))
            seen.add((app, language))
        if path.name in _MANIFESTS:
            try:
                for dep in _dependencies(path.name, text):
                    if _DEP.fullmatch(dep) and not graph._SENSITIVE.search(dep):
                        dependencies.append(dict(ref(_line(text, dep)), name=dep))
                if path.name == "package.json":
                    package = json.loads(text)
                    scripts = package.get("scripts") if isinstance(package, dict) else None
                    if isinstance(scripts, dict):
                        for script in scripts:
                            if re.fullmatch(
                                r"(?:test|build|dev|start|serve)(?::[\w-]{1,32})?", script
                            ) and not graph._SENSITIVE.search(script):
                                command(["pnpm", "run", script], _line(text, json.dumps(script)))
            except (ValueError, RecursionError):
                scanner.omitted["manifest"] += 1
        if re.search(r"(?i)(?:fixture|seed|factory|test[_-]?data)", name):
            data.append(dict(ref(1), kind="fixture"))
        if path.suffix in (".md", ".sh") or path.name == "Makefile":
            for line, content in enumerate(text.splitlines(), 1):
                if graph._SENSITIVE.search(content):
                    continue
                if path.name == "Makefile" and (m := re.match(r"^(test|build|serve):", content)):
                    command(["make", m[1]], line)
                for match in _COMMAND.finditer(content):
                    tail = content[match.end() :].strip()
                    if tail and not tail.startswith("`"):
                        continue
                    argv = match[1].split()
                    if argv[0] in {"npm", "pnpm"}:
                        argv = ["pnpm", "run", argv[-1]]
                    command(argv, line)
                if re.search(r"(?i)\b(seed|fixture|data (?:uji|fiktif))\b", content):
                    data.append(dict(ref(line), kind="petunjuk data"))
                for match in _MENU.finditer(content):
                    entries.append(dict(ref(line), kind="menu", name=match[1]))
        if path.suffix in graph._EXTENSIONS:
            for line, relation, kind, label in graph._references(text, path.suffix):
                if relation in ("defines", "calls", "exposes"):
                    entries.append(dict(ref(line), kind=kind, name=label))
                    app_type = {"defines": "API", "calls": "klien", "exposes": "CLI/MCP"}[relation]
                    if (app, app_type) not in seen:
                        apps.append(dict(ref(line), kind=app_type))
                        seen.add((app, app_type))
            for match in _TEST.finditer(text):
                case = match[1] or match[2]
                if not graph._SENSITIVE.search(case):
                    entries.append(dict(ref(_line(text, match[0])), kind="test", name=case))

    conflicts = [
        {"app": app, "purpose": kind, "choices": [list(cmd) for cmd in sorted(choices)]}
        for (app, kind), choices in purpose.items()
        if len(choices) > 1
    ]
    missing = []
    for key, rows in [
        ("jenis aplikasi", apps),
        ("perintah", commands),
        ("dependensi", dependencies),
        ("data uji", data),
    ]:
        if not rows:
            missing.append(f"Lengkapi {key} dalam panduan proyek.")
    report = {
        "technologies": technologies,
        "applications": apps,
        "commands": commands,
        "dependencies": dependencies,
        "test_data": data,
        "entries": entries,
        "conflicts": conflicts,
        "missing": missing,
        "omitted": dict(scanner.omitted),
        "truncated": bool(scanner.omitted),
        "trusted": False,
    }
    return report, sources


def proposals(entries, existing):
    """Append new entry points. A reviewed route may be listed under several aliases."""
    known = {entry for feature in existing for entry in feature["entries"]}
    known.update(source.get("test") for feature in existing for source in feature["sources"])
    drafts = {}
    for row in entries:
        entry = row["name"]
        if entry in known:
            continue
        identity = f"{row['app']}:{row['kind']}:{entry}"
        code = "draft-" + hashlib.sha256(identity.encode()).hexdigest()[:16]
        item = drafts.setdefault(
            code,
            {
                "id": code,
                "goal": f"Periksa {entry}",
                "entries": [entry],
                "role": "Tentukan peran",
                "prerequisites": ["Konfirmasi lingkungan uji lokal"],
                "data": [],
                "steps": [f"Periksa {entry}"],
                "expected": "Tentukan hasil yang dapat diamati",
                "limits": ["Belum diuji"],
                "scenarios": [],
                "sources": [],
                "selectors": [],
                "draft": True,
            },
        )
        item["sources"].append({"path": row["path"], "line": row["line"]})
    return list(drafts.values())
