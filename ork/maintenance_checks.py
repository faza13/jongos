"""Fixed local verification gates for Ork maintenance."""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def _panel_passed(output):
    # Node's default reporter uses either TAP (#) or spec (ℹ).
    rows = re.findall(
        r"^[#ℹ] (tests|pass|fail|cancelled|skipped|todo) (\d+)$", output, re.MULTILINE
    )
    counts = dict(rows)
    total = counts.get("tests")
    return (
        len(rows) == 6
        and total is not None
        and int(total) > 0
        and counts
        == {
            "tests": total,
            "pass": total,
            "fail": "0",
            "cancelled": "0",
            "skipped": "0",
            "todo": "0",
        }
    )


def run_checks(root: Path) -> list[str]:
    checks = (
        (
            "unittest",
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
            900,
        ),
        ("panel", ["node", "--test", "tests/panel.mjs"], 30),
        ("herdr-app", ["herdr-app", "check", "herdr/mods/ork-codex"], 30),
        ("SHA256SUMS", ["shasum", "-a", "256", "-c", "SHA256SUMS"], 30),
    )
    passed = []
    with TemporaryDirectory() as home:
        # Isolate configuration and state while retaining the installed browser binaries.
        cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": home,
            "LC_ALL": "C",
            "NO_COLOR": "1",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PLAYWRIGHT_BROWSERS_PATH": os.environ.get(
                "PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright")
            ),
        }
        for name, argv, timeout in checks:
            try:
                result = subprocess.run(
                    argv,
                    cwd=root,
                    check=False,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired:
                raise ValueError(f"{name} melewati batas {timeout} detik.") from None
            except OSError:
                raise ValueError(
                    f"{name} tidak dapat dijalankan. Periksa instalasi lokal."
                ) from None
            if result.returncode:
                raise ValueError(f"{name} gagal dengan kode {result.returncode}.")
            output = result.stdout.rstrip()
            if name == "unittest" and not re.search(
                r"^Ran [1-9]\d* tests? in [\d.]+s\n\nOK\Z", output, re.MULTILINE
            ):
                raise ValueError("unittest harus lulus tanpa tes kosong atau terlewat.")
            if name == "panel" and not _panel_passed(output):
                raise ValueError("Tes panel harus lulus tanpa tes kosong atau terlewat.")
            if name == "herdr-app" and not output.startswith("check passed:"):
                raise ValueError("herdr-app tidak mengonfirmasi hasil pemeriksaan.")
            if name == "SHA256SUMS" and (
                not output or not all(line.endswith(": OK") for line in output.splitlines())
            ):
                raise ValueError("Hasil SHA256SUMS tidak lengkap.")
            passed.append(name)
    return passed
