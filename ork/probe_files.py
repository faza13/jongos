"""Prepare disposable test inputs and collect results from approved scenarios."""

import hashlib
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from . import behavior, folders, scenario_runners
from .common import clean, need
from .sources import git_environment

MAX_LOG = 1024 * 1024


def safe(text):
    if not text:
        return ""
    try:
        clean(text, MAX_LOG)
        if re.search(
            r"(?i)(?:authorization|cookie|password|passwd|token|api[_-]?key|secret)\s*[:= ]|://[^\s/]+@|-----BEGIN .*KEY",
            text,
        ):
            raise ValueError()
    except ValueError:
        return "[disamarkan]"
    return text[-4096:]


def fingerprint(path):
    entries = folders._scan(folders._directory(path), checkout=True)
    need(
        all(stat.S_ISREG(mode) or stat.S_ISDIR(mode) for mode, _ in entries.values()),
        "Salinan uji tidak menerima tautan atau file khusus.",
    )
    return folders._fingerprint(entries).removeprefix("folder:")


def copy(source, destination, expected):
    def ignore(directory, names):
        if Path(directory) == source:
            return {".git"}
        need(not any(name.lower() == ".git" for name in names), "Repo bersarang tidak didukung.")
        return set()

    shutil.copytree(source, destination, symlinks=True, ignore=ignore)
    need(fingerprint(destination) == expected, "Isi berubah saat disalin.")


def _tap(text, case):
    tests = []
    for line in text.splitlines():
        match = re.fullmatch(
            r"(not ok|ok) \d+ - (.+?)(?:\s+# (SKIP|TODO)\b.*)?", line, re.IGNORECASE
        )
        if match:
            result, name, skip = match.groups()
            tests.append(
                {
                    "name": safe(name)[:300],
                    "state": "SKIP" if skip else "PASS" if result == "ok" else "FAIL",
                }
            )
    if case:
        selected = [test for test in tests if test["name"] == case]
        if len(selected) != 1:
            return [{"name": case, "state": "FAIL"}], "missing"
        tests = selected
    return tests, "skipped" if any(t["state"] == "SKIP" for t in tests) else ""


def is_unittest(argv):
    return bool(re.fullmatch(r"python(?:\d+(?:\.\d+)?)?", Path(argv[0]).name)) and any(
        argv[i : i + 2] == ["-m", "unittest"] for i in range(1, len(argv) - 1)
    )


def _unittest(text, case):
    summary = re.findall(r"^Ran (\d+) tests? in [^\n]+$", text, re.MULTILINE)
    if len(summary) != 1 or not int(summary[0]):
        return [{"name": case or "unittest", "state": "FAIL"}], "missing"
    skipped = re.search(r"^OK \(.*\b(?:skipped|expected failures)=[1-9]", text, re.MULTILINE)
    if case:
        name = re.escape(case.rsplit(".", 1)[-1])
        matches = re.findall(rf"^{name} \({re.escape(case)}\) \.\.\. (.+)$", text, re.MULTILINE)
        if len(matches) != 1 or int(summary[0]) != 1:
            return [{"name": case, "state": "FAIL"}], "missing"
        skipped = skipped or matches[0].startswith(("skipped", "expected failure"))
    passed = text.endswith("\nOK") and (not case or matches[0] == "ok")
    state = "SKIP" if skipped else "PASS" if passed else "FAIL"
    return [{"name": case or "unittest", "state": state}], "skipped" if skipped else ""


def node_test_counts(text):
    """Node spec and TAP reporters both include nested cases in the final summary."""
    rows = re.findall(
        r"^[#ℹ] (tests|pass|fail|cancelled|skipped|todo) (\d{1,12})$", text, re.MULTILINE
    )
    totals = {key: int(value) for key, value in rows}
    if len(rows) != 6 or len(totals) != 6 or not totals["tests"]:
        return None
    counts = {
        "PASS": totals["pass"],
        "FAIL": totals["fail"] + totals["cancelled"],
        "SKIP": totals["skipped"] + totals["todo"],
    }
    return counts if sum(counts.values()) == totals["tests"] else None


def command(root, item, *, store=None, run_id=None, environment=None):
    argv = item["argv"]
    case = item.get("case")
    timeout = item.get("timeout", 300)
    result = {"command": safe(" ".join(argv)), "timeout": timeout, "exit_code": None}
    with tempfile.TemporaryFile() as output:
        try:
            child = subprocess.Popen(
                argv,
                cwd=root,
                env={**git_environment(), "ORK_TEST_ROOT": str(root), **(environment or {})},
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except OSError as exc:
            return dict(
                result,
                state="ERROR",
                cause="environment",
                actual=f"Perintah tidak tersedia ({type(exc).__name__}).",
            )
        deadline = time.monotonic() + timeout
        state = None
        try:
            while child.poll() is None:
                if store and store.one(
                    "SELECT 1 FROM metadata WHERE key=?", "cancel:" + run_id, optional=True
                ):
                    state = "CANCELLED"
                    break
                if time.monotonic() >= deadline:
                    state = "TIMEOUT"
                    break
                try:
                    child.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    pass
        except KeyboardInterrupt:
            state = "CANCELLED"
        finally:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            child.wait()
        size = output.seek(0, os.SEEK_END)
        output.seek(max(0, size - MAX_LOG))
        raw = output.read(MAX_LOG)
        text = raw.decode(errors="replace").strip()
    if active := item.get("behavior"):
        # Parse before the ordinary log is truncated. Never store raw adapter data.
        try:
            need(
                child.returncode == 0 and not state,
                "Perintah tes perilaku tidak selesai dengan sukses.",
            )
            need(size <= MAX_LOG, "Keluaran tes perilaku terpotong.")
            result["behavior"] = behavior.observe(active, raw.decode())
        except ValueError as exc:
            result["behavior"] = {
                "state": "ERROR",
                "error": str(exc) if not isinstance(exc, UnicodeError) else "Gunakan UTF-8.",
            }
        text = "\n".join(
            line for line in text.splitlines() if not line.startswith(behavior.MARKER)
        ).strip()
    code = child.returncode
    result.update(exit_code=code, log=safe(text), truncated=size > 4096)
    if state:
        return dict(
            result,
            state=state,
            cause=state.lower(),
            actual="Tes dibatalkan." if state == "CANCELLED" else "Batas waktu terlampaui.",
        )
    if code < 0 or code in (126, 127):
        return dict(
            result,
            state="ERROR",
            cause="environment",
            actual=f"Proses berhenti dengan kode {code}.",
        )
    if (
        store
        and code
        and re.search(
            r"(?:ModuleNotFoundError|ImportError|ERR_MODULE_NOT_FOUND|Cannot find module|command not found|Permission denied|No such file or directory)",
            text,
        )
    ):
        return dict(
            result,
            state="ERROR",
            cause="environment",
            actual="Periksa program, modul, file dan izin lingkungan.",
        )
    cases, problem = [], ""
    combined = item.get("integration")
    python_tests = (store is not None or combined) and is_unittest(argv)
    if combined and (suite := scenario_runners.suite_size(argv, text)) is not None:
        result["suite_size"] = suite if size <= MAX_LOG else 0
    if combined and Path(argv[0]).name == "node" and "--test" in argv:
        totals = node_test_counts(text)
        if not totals or totals["FAIL"]:
            problem = "missing"
        elif totals["SKIP"]:
            problem = "skipped"
        if totals:
            result["counts"] = totals
            result["suite_size"] = sum(totals.values()) if size <= MAX_LOG else 0
    elif case or python_tests or (store and "--test-reporter=tap" in argv):
        cases, problem = (_unittest if python_tests else _tap)(text, case)
        if combined and python_tests and not problem:
            result["suite_size"] = int(re.search(r"^Ran (\d+) tests? in ", text, re.MULTILINE)[1])
        if not cases or size > MAX_LOG:
            problem = "missing"
        result["cases"] = cases[:100]
        result["counts"] = counts(cases)
    state = (
        "FAIL"
        if code or problem == "missing" or any(t["state"] == "FAIL" for t in cases)
        else "SKIP"
        if problem
        else "PASS"
    )
    if problem == "missing":
        actual = "Kasus target tidak ditemukan tepat sekali atau keluaran TAP terpotong."
    elif problem == "skipped":
        actual = "Kasus dilewati."
    else:
        actual = f"Kode keluar {code}" + (f" · {case}" if case else "")
    assertion = any(t["state"] == "FAIL" for t in cases) or "AssertionError" in text
    cause = problem or (("behavior" if assertion else "unknown") if state == "FAIL" else "")
    return dict(result, state=state, cause=cause, actual=actual)


def counts(cases):
    return {name: sum(t["state"] == name for t in cases) for name in ("PASS", "FAIL", "SKIP")}


def artifact(home, path):
    path = Path(path)
    need(
        path.is_relative_to(home)
        and path.resolve() == path
        and path.is_file()
        and not path.stat().st_mode & 0o077,
        "Artefak hilang atau tidak privat.",
    )
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
