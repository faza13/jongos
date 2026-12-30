"""Peta statis dari sumber lokal. Tidak mengeksekusi kode atau membuka koneksi proyek."""

import ast
import os
import re
import stat
from bisect import bisect_left
from collections import Counter
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .common import clean, need

MAX_PROJECTS = 20
MAX_ENTRIES = 30_000
MAX_FILES = 2_000
MAX_FILE_BYTES = 256 * 1024
MAX_BYTES = 16 * 1024 * 1024
MAX_EDGES = 4_000
MAX_DEPTH = 20
MAX_ROUTE = 1024

_EXTENSIONS = {".go", ".php", ".sql", ".js", ".jsx", ".ts", ".tsx", ".vue", ".mjs", ".py"}
_SKIP = {
    "vendor",
    "node_modules",
    "dist",
    "build",
    "coverage",
    "out",
    "target",
    "cache",
    "tests",
    "test",
    "__tests__",
    "fixtures",
    "storage",
    "bootstrap",
    "generated",
}
_SENSITIVE = re.compile(
    r"(?i)(?:^|[./_-])(?:secrets?|credentials?|passwords?|tokens?|private[_-]?key|"
    r"api[_-]?key|access[_-]?token|passwd|bearer)(?:[./_-]|$)|"
    r"gh[pousr]_|github_pat_|glpat-|sk-proj-|AKIA[A-Z0-9]{16}|[a-z0-9]{32}"
)
_IGNORE_NAME = re.compile(
    r"(?i)(?:^|[._-])(?:configs?|settings|env|environment|spec|test|min)(?:[._-]|$)"
)


@contextmanager
def _directory(parts, parent=None):
    # Buka tiap komponen relatif ke deskriptor induk, termasuk leluhur root terdaftar.
    with ExitStack() as stack:
        for part in parts:
            parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, parent)
        yield parent


class _Scan:
    extensions = _EXTENSIONS
    skip = _SKIP
    ignore = _IGNORE_NAME
    names = frozenset()

    def __init__(self):
        self.omitted = Counter()
        self.entries = self.files = self.bytes = 0

    def sources(self, root):
        root = Path(root)
        if not root.is_absolute() or ".." in root.parts:
            self.omitted["unavailable"] += 1
            return
        try:
            with _directory(root.parts) as fd:
                yield from self.walk(fd, Path())
        except OSError:
            self.omitted["unavailable"] += 1

    def read(self, fd, name, info):
        self.files += 1
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=fd), "rb", buffering=0) as file:
            current = os.fstat(file.fileno())
            if not os.path.samestat(info, current) or current.st_nlink != 1:
                self.omitted["unavailable"] += 1
            elif current.st_size > MAX_FILE_BYTES:
                self.omitted["file_bytes"] += 1
            elif self.bytes + current.st_size > MAX_BYTES:
                self.omitted["bytes"] += 1
            else:
                data = file.read(current.st_size)
                self.bytes += len(data)
                if len(data) != current.st_size:
                    self.omitted["unavailable"] += 1
                elif b"\0" not in data:
                    return data.decode("utf-8")

    def walk(self, fd, folder):
        if folder.parts:
            try:
                os.stat(".git", dir_fd=fd, follow_symlinks=False)
                return
            except FileNotFoundError:
                pass
        names = []
        with os.scandir(fd) as entries:
            for entry in entries:
                if self.entries >= MAX_ENTRIES:
                    self.omitted["entries"] += 1
                    break
                self.entries += 1
                name = entry.name
                if (
                    name.startswith(".")
                    or name.lower() in self.skip
                    or self.ignore.search(name)
                    or _SENSITIVE.search(name)
                    or not name.isprintable()
                ):
                    continue
                names.append(name)

        for name in sorted(names):
            path = folder / name
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    if len(path.parts) > MAX_DEPTH:
                        self.omitted["depth"] += 1
                        continue
                    with _directory([name], fd) as child:
                        yield from self.walk(child, path)
                elif (
                    (path.suffix.lower() in self.extensions or name in self.names)
                    and stat.S_ISREG(info.st_mode)
                    and info.st_nlink == 1
                ):
                    if self.files >= MAX_FILES:
                        self.omitted["files"] += 1
                        return
                    if text := self.read(fd, name, info):
                        yield path, text
            except (OSError, UnicodeError):
                self.omitted["unavailable"] += 1


_METHODS = "GET|POST|PUT|DELETE|PATCH|OPTIONS|HEAD"
_PARAM = re.compile(r":\w+|\{\w+\??\}|\$\{[\w$.]+\}")
_SEGMENT = re.compile(r"[\w.-]{1,64}", re.ASCII)


def _route(value):
    """Satukan parameter satu segmen. Buang hos, query, fragmen dan nilai tak dikenal."""
    value = re.sub(r"^(?:https?://[a-zA-Z0-9.-]+(?::\d+)?|\$\{[\w$.]+\})(?=/)", "", value)
    if not value.startswith("/") or value.startswith("//") or len(value) > MAX_ROUTE:
        return None
    value = re.split(r"[?#]", value.replace("?}", "}"), maxsplit=1)[0].rstrip("/")
    if not value:
        return "/"
    parts = value[1:].split("/")
    for i, part in enumerate(parts):
        if _PARAM.fullmatch(part):
            parts[i] = ":param"
        elif part in (".", "..") or not _SEGMENT.fullmatch(part) or _SENSITIVE.search(part):
            return None
    return "/" + "/".join(parts)


def _impact(endpoint):
    if endpoint is None:
        return None
    match = re.fullmatch(rf"(?:({_METHODS})\s+)?(/.*)", clean(endpoint, MAX_ROUTE), re.IGNORECASE)
    path = match and _route(match[2])
    need(path, "Gunakan jalur endpoint, misalnya GET /orders/:id atau /orders")
    return {"method": (match[1] or "").upper(), "endpoint": path, "definitions": [], "callers": []}


def _matches(impact, name):
    method, path = name.split(" ", 1)
    if impact["method"] and method not in ("ANY", impact["method"]):
        return False
    left, right = impact["endpoint"].split("/"), path.split("/")
    return len(left) == len(right) and all(
        a == b or ":param" in (a, b) for a, b in zip(left, right)
    )


# Ganti literal dengan NUL dan spasi sepanjang teks asli. Indeks bukti tetap cocok,
# komentar dan kode contoh dalam string tidak ikut dianggap pemanggilan.
_LEXEME = re.compile(
    r"""//[^\n]*|^[ \t]*#[^\n]*|/\*.*?(?:\*/|\Z)|<!--.*?(?:-->|\Z)|"""
    r""""(?:\\.|[^"\\\n])*+(?:"|$)|'(?:\\.|[^'\\\n])*+(?:'|$)|`(?:\\.|[^`\\])*+(?:`|\Z)""",
    re.DOTALL | re.MULTILINE,
)
_GO = re.compile(
    rf"\b(?:(?P<group>\w+)\s*:=\s*)?(?P<owner>\w+)\.(?P<verb>{_METHODS}|ANY|Group|HandleFunc|Handle)"
    r"\s*\(\s*(?P<url>\0)(?=\s*[,)])",
    re.IGNORECASE,
)
_GO_METHOD = re.compile(r"[^;\n]{0,200}?\.Methods\(\s*(\0)")
_PHP = re.compile(rf"\bRoute::({_METHODS}|any|prefix)\s*\(\s*(\0)(?=\s*[,)])|[{{}}]", re.IGNORECASE)
_CLIENT = re.compile(
    rf"(?<![\w$])(?:\$?(?:use(?:Lazy)?)?fetch|\$?(?:axios|api|http|apiClient)"
    rf"(?:\.\$?({_METHODS}))?)\s*(?:<[^;\n]{{1,128}}>)?\s*\(\s*(\0|\{{)",
    re.IGNORECASE,
)
_AFTER_URL = re.compile(r"\s*(\)|,\s*[{)]?)")
_OPTION = re.compile(r"\b(url|method)\s*:\s*(\0)?|[{}]", re.IGNORECASE)
_DB = re.compile(
    r"(sql\.Open|DB::connection|DB::table|Schema::(?:create|table)|->table|\.Table)"
    r"\s*\(\s*(\0)(?=\s*[,)])",
    re.IGNORECASE,
)
_SQL = re.compile(
    r'(?i)\b(?:from|join|update|insert\s+into|create\s+table(?:\s+if\s+not\s+exists)?)\s+["`]?'
    r"([a-z_]\w{0,62}(?:\.[a-z_]\w{0,62})?)\b"
)
_SQL_SKIP = re.compile(r"--[^\n]*|/\*.*?(?:\*/|\Z)|'(?:''|[^'])*+(?:'|\Z)", re.DOTALL)


def _client_options(code, literals, start):
    options = {}
    depth = 0
    for field in _OPTION.finditer(code, start, start + 1024):
        if field[0] == "{":
            depth += 1
        elif field[0] == "}":
            if depth == 0:
                return options
            depth -= 1
        elif depth == 0:
            options[field[1].lower()] = literals.get(field.start(2), "")
    return None


def _routes(code, literals, ext):
    if ext == ".go":
        groups = {}
        for match in _GO.finditer(code):
            verb = match["verb"].upper()
            value = literals[match.start("url")]
            prefix = groups.get(match["owner"], "")
            if verb == "GROUP":
                if match["group"]:
                    groups[match["group"]] = (prefix + value.rstrip("/"))[: MAX_ROUTE + 1]
                continue
            if match["owner"] == "http" and verb in ("GET", "POST"):
                yield match.start(), "calls", verb, value
                continue
            if verb in ("HANDLEFUNC", "HANDLE"):
                verb = "ANY"
                if " " in value:
                    verb, value = value.split(" ", 1)
                elif method := _GO_METHOD.match(code, match.end()):
                    verb = literals[method.start(1)].upper()
            yield match.start(), "defines", verb, prefix + value
    elif ext == ".php":
        prefixes = [""]
        pending = ""
        for match in _PHP.finditer(code):
            if match[0] == "{":
                prefixes.append((prefixes[-1] + pending)[: MAX_ROUTE + 1])
                pending = ""
            elif match[0] == "}":
                if len(prefixes) > 1:
                    prefixes.pop()
            else:
                value = "/" + literals[match.start(2)].lstrip("/")
                if match[1].lower() == "prefix":
                    pending = value.rstrip("/")
                else:
                    yield match.start(), "defines", match[1].upper(), prefixes[-1] + value
    else:
        for match in _CLIENT.finditer(code):
            url = literals.get(match.start(2))
            options = {}
            body = match.end()
            if url is not None:
                suffix = _AFTER_URL.match(code, body)
                if not suffix or (not match[1] and suffix[1].rstrip() == ","):
                    continue
                body = suffix.end() if suffix[1].endswith("{") else None
            if body and not match[1]:
                options = _client_options(code, literals, body)
                if options is None:
                    continue
                if url is None:
                    url = options.get("url")
            if url:
                method = match[1] or options.get("method", "GET")
                yield match.start(), "calls", method.upper(), url


def _python(text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, RecursionError, ValueError, OverflowError):
        return
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ) and not _SENSITIVE.search(node.name):
            yield node.lineno, "declares", "symbol", node.name
        if not isinstance(node, ast.Call) or not node.args:
            continue
        first = node.args[0]
        if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
            continue
        func = node.func
        if (
            (
                isinstance(func, ast.Name)
                and func.id == "add"
                or (isinstance(func, ast.Attribute) and func.attr == "add_parser")
            )
            and _SEGMENT.fullmatch(first.value)
            and not _SENSITIVE.search(first.value)
        ):
            yield node.lineno, "exposes", "command", first.value
        if not isinstance(func, ast.Attribute) or not isinstance(func.value, ast.Name):
            continue
        owner = func.value.id
        if owner not in ("app", "router", "api", "requests", "httpx", "client"):
            continue
        kind = "calls" if owner in ("requests", "httpx", "client") else "defines"
        method = func.attr.upper()
        if method == "ROUTE":
            method = "ANY"
        value = re.sub(r"<(?:\w+:)?(\w+)>", r":\1", first.value)
        if re.fullmatch(rf"{_METHODS}|ANY", method) and (path := _route(value)):
            yield node.lineno, kind, "endpoint", f"{method} {path}"


def _references(text, ext):
    if ext == ".py":
        yield from _python(text)
        return

    literals = {}
    breaks = [m.start() for m in re.finditer("\n", text)]

    def mask(match):
        if len(match[0]) > 1 and match[0][0] in "'\"`" and match[0][-1] == match[0][0]:
            literals[match.start()] = match[0][1:-1]
            return "\0" + " " * (len(match[0]) - 1)
        return " " * len(match[0])

    code = _LEXEME.sub(mask, text) if ext != ".sql" else ""
    if ext != ".sql":
        for pos, relation, method, value in _routes(code, literals, ext):
            path = _route(value)
            if path and re.fullmatch(rf"{_METHODS}|ANY", method):
                yield bisect_left(breaks, pos) + 1, relation, "endpoint", f"{method} {path}"

    if ext not in (".go", ".php", ".sql"):
        return
    for match in _DB.finditer(code):
        name = literals[match.start(2)]
        kind = {"sql.open": "driver", "db::connection": "connection"}.get(match[1].lower(), "table")
        if kind == "driver" and name not in (
            "mysql",
            "postgres",
            "sqlite",
            "sqlite3",
            "pgx",
            "sqlserver",
        ):
            continue
        if re.fullmatch(r"[a-zA-Z_][\w.]{0,62}", name) and not _SENSITIVE.search(name):
            yield bisect_left(breaks, match.start()) + 1, "uses", kind, name
    queries = [(-1, text)] if ext == ".sql" else literals.items()
    for offset, query in queries:
        if not re.search(r"(?i)\b(select|insert|update|delete|create)\b", query):
            continue
        query = _SQL_SKIP.sub(lambda m: " " * len(m[0]), query)
        for match in _SQL.finditer(query):
            if not _SENSITIVE.search(match[1]):
                line = bisect_left(breaks, offset + 1 + match.start()) + 1
                yield line, "uses", "table", match[1]


def inspect_projects(s, projects=None, endpoint=None, *, roots=None):
    """Baca alias aktif dan kembalikan simpul, relasi berbukti dan kandidat dampak."""
    impact = _impact(endpoint)
    if projects is None:
        selected = s.projects()
    else:
        need(
            isinstance(projects, (list, tuple)) and all(isinstance(p, str) for p in projects),
            "Gunakan daftar alias proyek",
        )
        selected = [s.project(alias) for alias in sorted(set(projects))]
    scan = _Scan()
    if len(selected) > MAX_PROJECTS:
        scan.omitted["projects"] = len(selected) - MAX_PROJECTS
    nodes, edges = {}, []
    for project in selected[:MAX_PROJECTS]:
        alias = project["alias"]
        project_id = f"project:{alias}"
        nodes[project_id] = {"id": project_id, "kind": "project", "name": alias}
        for path, text in scan.sources((roots or {}).get(alias, project["root"])):
            parts = path.parts
            service = parts[1] if len(parts) > 2 and parts[0] in ("services", "apps", "cmd") else ""
            service_id = f"service:{alias}" + (f"/{service}" if service else "")
            for line, relation, kind, name in _references(text, path.suffix.lower()):
                if len(edges) + 1 + (service_id not in nodes) > MAX_EDGES:
                    scan.omitted["edges"] += 1
                    break
                evidence = {"project": alias, "path": path.as_posix(), "line": line}
                if service_id not in nodes:
                    nodes[service_id] = {
                        "id": service_id,
                        "kind": "service",
                        "name": service or alias,
                    }
                    edges.append(
                        {"source": project_id, "target": service_id, "kind": "contains", **evidence}
                    )
                if kind == "endpoint":
                    target = f"endpoint:{name}"
                    nodes[target] = {"id": target, "kind": kind, "name": name}
                elif kind in ("command", "symbol"):
                    target = f"{kind}:{alias}:{path}:{name}"
                    nodes[target] = {"id": target, "kind": kind, "name": name}
                else:
                    target = f"database:{kind}:{name}"
                    nodes[target] = {
                        "id": target,
                        "kind": "database",
                        "reference": kind,
                        "name": name,
                    }
                edge = {"source": service_id, "target": target, "kind": relation, **evidence}
                edges.append(edge)
                if impact and kind == "endpoint" and _matches(impact, name):
                    impact["definitions" if relation == "defines" else "callers"].append(edge)
            if scan.omitted["edges"]:
                break
        if scan.omitted["edges"]:
            break
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "impact": impact,
        "truncated": bool(scan.omitted),
        "omitted": dict(scan.omitted),
        "limitations": [
            "Analisis statis. Rute dinamis, pembungkus dan prefiks implisit bisa terlewat.",
            "Pencocokan memakai metode dan jalur tanpa host. Periksa tujuan pemanggil di sumber.",
            "Layanan mengikuti folder atau alias. Nama tabel dan koneksi tidak memastikan server yang sama.",
            "Hanya sumber yang didukung. Tautan, dependensi, konfigurasi dan berkas tersembunyi dilewati.",
        ],
    }


def add_commands(commands):
    parser = commands.add_parser("graph", help="Petakan layanan, endpoint dan basis data lokal")
    parser.add_argument("--project", action="append", help="Alias aktif, bisa diulang")
    parser.add_argument(
        "--endpoint", help="Cari pemanggil, misalnya 'GET /orders/:id' atau '/orders'"
    )


def handle(s, a):
    return inspect_projects(s, a.project, a.endpoint)
