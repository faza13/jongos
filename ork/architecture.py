"""Compare reviewed, static Python rules. Project modules are never imported."""

import ast
import hashlib
import io
import os
import re
import tokenize
from collections import Counter
from pathlib import Path

from .common import clean, need, slug

_ADVICE = {
    "import": "Pindahkan dependensi ke antarmuka lapisan yang diizinkan.",
    "lint": "Perbaiki temuan lint atau minta pengecualian dengan alasan.",
    "duplicate": "Bandingkan tujuan kedua fungsi sebelum berbagi implementasi.",
}
_SUPPRESS = re.compile(
    r"#\s*(?:(?:ruff|flake8):\s*)?(?:noqa\b|type:\s*ignore\b|pylint:\s*disable\b)", re.IGNORECASE
)


def _path(value):
    need(
        not any(part in ("", ".", "..") for part in clean(value, 500).split("/"))
        and "\\" not in value,
        "Pakai jalur relatif dengan pemisah /.",
    )
    return value


def rules(raw):
    """Only the operator's reviewed plan can supply rules and exceptions."""
    need(isinstance(raw, list) and 1 <= len(raw) <= 50, "Pilih 1–50 aturan.")
    result = []
    ids = set()
    for item in raw:
        need(isinstance(item, dict), "Aturan harus berupa objek.")
        name, kind = slug(item.get("id")), item.get("kind")
        need(name not in ids and kind in tuple(_ADVICE), "ID ganda atau aturan tidak dikenal.")
        ids.add(name)
        allowed = {"id", "kind", "source", "scope", "required", "exceptions"}
        if kind == "import":
            allowed.add("forbidden")
            need(
                clean(item.get("forbidden"), 250) == item["forbidden"]
                and all(part.isidentifier() for part in item["forbidden"].split(".")),
                "Isi forbidden dengan nama modul Python.",
            )
        required = item.get("required", False)
        need(not item.keys() - allowed and type(required) is bool, "Periksa kolom aturan.")
        need(kind != "duplicate" or not required, "Kandidat duplikasi perlu tinjauan manual.")
        scope = item.get("scope", "")
        if scope != "":
            need(scope == clean(scope, 500), "Awalan jalur tidak boleh berjarak di tepi.")
            _path(scope.removesuffix("/"))
        exceptions = item.get("exceptions", [])
        need(isinstance(exceptions, list), "Isi exceptions dengan daftar pengecualian.")
        for ex in exceptions:
            need(
                isinstance(ex, dict) and set(ex) == {"path", "subject", "reason"},
                "Tentukan path, subject dan reason pengecualian.",
            )
            _path(ex["path"])
            clean(ex["subject"], 500)
            clean(ex["reason"], 500)
        source = clean(item.get("source", "Rencana proyek · " + name), 300)
        result.append(
            dict(item, source=source, required=required, scope=scope, exceptions=exceptions)
        )
    return result


def _imports(node, path):
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    package = Path(path).parts[: -node.level] if node.level else ()
    prefix = ".".join(filter(None, (*package, node.module)))
    return [".".join(filter(None, (prefix, alias.name))) for alias in node.names]


def _facts(path, text):
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for subject in _imports(node, path):
                yield "import", node.lineno, subject, None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body[1:] if ast.get_docstring(node) is not None else node.body
            if len(body) < 2:
                continue
            # Ignore the name and docstring only. Different constants, defaults,
            # decorators, annotations and operations should not match.
            clone = type(node)(**{**vars(node), "name": "_", "body": body})
            digest = hashlib.sha256(ast.dump(clone).encode()).hexdigest()
            yield "duplicate", node.lineno, node.name, digest
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT and (match := _SUPPRESS.search(token.string)):
            # Compare the exact directive and its associated statement. Only
            # the directive family, never the source line, is shown publicly.
            digest = hashlib.sha256(token.line.strip().encode()).hexdigest()
            yield "lint", token.start[0], match.group().casefold(), digest


def _scan(root, selected):
    need(root.is_dir() and root.resolve() == root.absolute(), "Periksa lokasi pemindaian.")
    scanned = 0
    covered = set()
    findings, seen = [], {}

    def raise_error(exc):
        raise exc

    for folder, dirs, files in os.walk(root, onerror=raise_error):
        dirs[:] = sorted(set(dirs) - {".git", ".venv", "__pycache__", "node_modules"})
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            file = Path(folder) / name
            path = file.relative_to(root).as_posix()
            active = [r for r in selected if path.startswith(r["scope"])]
            if not active:
                continue
            covered.update(rule["id"] for rule in active)
            need(file.is_file() and not file.is_symlink(), "Berkas Python tidak valid.")
            with file.open("rb") as stream:
                data = stream.read(2_000_001)
            scanned += len(data)
            need(len(data) <= 2_000_000 and scanned <= 50_000_000, "Ukuran melebihi batas.")
            text = data.decode("utf-8-sig")
            for kind, line, subject, digest in _facts(path, text):
                for rule in active:
                    if rule["kind"] != kind:
                        continue
                    if kind == "import":
                        target = rule["forbidden"]
                        if subject != target and not subject.startswith(target + "."):
                            continue
                    row = {
                        "rule": rule["id"],
                        "source": rule["source"],
                        "kind": kind,
                        "path": path,
                        "line": line,
                        "subject": subject,
                        "advice": _ADVICE[kind],
                        "required": rule["required"],
                    }
                    if kind == "lint":
                        row["fingerprint"] = digest
                    if kind == "duplicate":
                        key = (rule["id"], digest)
                        if key not in seen:
                            seen[key] = {"path": path, "line": line, "subject": subject}
                            continue
                        row.update(matches=seen[key], fingerprint=digest)
                    for ex in rule["exceptions"]:
                        if path == ex["path"] and subject == ex["subject"]:
                            row["exception"] = ex["reason"]
                    need(len(findings) < 5000, "Terlalu banyak temuan.")
                    findings.append(row)
    return findings, covered


def _identity(row):
    return row["rule"], row["path"], row["subject"], row.get("fingerprint")


def architecture(base, candidate, selected):
    selected = rules(selected)
    try:
        before, old_coverage = _scan(Path(base), selected)
        existing = Counter(_identity(row) for row in before)
        findings, coverage = _scan(Path(candidate), selected)
        missing = [
            r["id"] for r in selected if r["required"] and r["id"] not in old_coverage | coverage
        ]
        if missing:
            return {
                "status": "ERROR",
                "summary": "Tidak ada file Python untuk aturan wajib " + ", ".join(missing),
                "findings": findings,
            }
    except (ValueError, OSError, SyntaxError, tokenize.TokenError, RecursionError) as exc:
        return {
            "status": "ERROR",
            "summary": f"Pemindaian Python tidak lengkap ({type(exc).__name__}). Periksa sumber.",
            "findings": [],
        }
    blocked = 0
    for row in findings:
        key = _identity(row)
        old = existing[key] > 0
        existing[key] -= 1
        blocking = not old and row["required"] and "exception" not in row
        row.update(
            change="existing" if old else "new",
            severity="error" if blocking else "info" if old or "exception" in row else "warning",
        )
        blocked += int(blocking)
    return {
        "status": "FAIL" if blocked else "PASS",
        "summary": f"{len(findings)} temuan Python, {blocked} pelanggaran wajib baru.",
        "findings": findings,
    }
