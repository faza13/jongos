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

from . import folders, worktrees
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
        text = output.read(MAX_LOG).decode(errors="replace").strip()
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
    python_tests = store is not None and is_unittest(argv)
    if case or python_tests or (store and "--test-reporter=tap" in argv):
        cases, problem = (_unittest if python_tests else _tap)(text, case)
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
    behavior = any(t["state"] == "FAIL" for t in cases) or "AssertionError" in text
    cause = problem or (("behavior" if behavior else "unknown") if state == "FAIL" else "")
    return dict(result, state=state, cause=cause, actual=actual)


def counts(cases):
    return {name: sum(t["state"] == name for t in cases) for name in ("PASS", "FAIL", "SKIP")}


def execute(s, task, root, item, result):
    kind = item["kind"]
    if kind == "command":
        return command(root, item, store=s, run_id=result["run_id"])
    if kind == "architecture":
        from . import quality

        project = s.project(task["project"])
        source = Path(project["root"])
        base = root.parent / ".baseline"
        if project["kind"] == "git":
            base.mkdir()
            worktrees._git(source, "checkout-index", "--all", f"--prefix={base}/")
            folders._scan(base, set(), checkout=True)
        else:
            folders.prepare(source, result["base_sha"], result["paths"], base)
        check = quality.architecture(base, root, item["rules"])
        state = check["status"]
        return {
            "state": state,
            "exit_code": int(state != "PASS"),
            "actual": safe(check["summary"]),
            "findings": check["findings"],
            "cause": {"PASS": "", "FAIL": "behavior"}.get(state, "environment"),
        }
    if kind == "lab":
        from . import lab

        check = lab.verify(
            s,
            task["id"],
            item["id"],
            root,
            tool_ref=item["tool_ref"],
            verify_run_id=result["run_id"],
        )
        return {
            "state": check["state"],
            "actual": safe(check["actual"]),
            "exit_code": check.get("exit_code"),
            "lab_run_id": check.get("run_id"),
            "lab_report": check["report_path"],
            "build_id": check["build"],
            "steps": check["steps"],
            "cause": {"PASS": "", "FAIL": "behavior"}.get(check["state"], "environment"),
        }
    need(kind == "qa", "Gunakan konfirmasi pengguna untuk skenario manual.")
    from . import qa

    report = qa.run(s, task["id"], item["plan"], binding=result)
    steps = report["steps"]
    failure = next((step for step in steps if step["state"] != "PASS"), None)
    state = report["state"]
    actual = failure or next(
        (st for st in reversed(steps) if st["action"].startswith("expect_")), steps[-1]
    )
    cause = (
        ""
        if state == "PASS"
        else "behavior"
        if failure and failure["action"].startswith("expect_")
        else "environment"
    )
    if (
        report.get("build_changed")
        or report.get("build_id") != result["content_hash"]
        or not report["screenshots"]
    ):
        state, cause = "ERROR", "environment"
    return {
        "state": state,
        "exit_code": int(state != "PASS"),
        "cause": cause,
        "actual": actual["actual"],
        "build_id": report.get("build_id"),
        "steps": steps,
        "screenshots": report["screenshots"],
        "qa_report": report["report_path"],
    }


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
