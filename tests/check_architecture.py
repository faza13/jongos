"""Run Ork's architecture regressions against disposable projects, without a live Herdr."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITES = {
    "structure": ("tests.test_structure", "tests.test_store", "tests.test_read_bytecode"),
    "p0": ("tests.test_diff_recovery", "tests.test_checkout_recovery"),
    "p1": (
        "tests.test_report_queue.ReportAndQueue",
        "tests.test_dashboard.Dashboard.test_board_one_revision_during_reserve",
        "tests.test_dashboard.Dashboard.test_explorer_and_lead_keep_revision",
        "tests.test_dashboard.Dashboard.test_changed_terminal_during_probe",
    ),
    "p2": ("tests.test_diff_directories", "tests.test_report_queue.BlockedReports"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("priority", nargs="?", choices=(*SUITES, "all"), default="all")
    priority = parser.parse_args().priority
    with tempfile.TemporaryDirectory(prefix="ork-check-") as tmp:
        home = Path(tmp).resolve()
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "TMPDIR": str(home),
            "ORK_HOME": str(home / "data"),
            "CODEX_HOME": str(home / ".codex"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        for key, names in SUITES.items():
            if priority in (key, "all"):
                print(f"Ork {key.upper()}", flush=True)
                cmd = [sys.executable, "-B", "-m", "unittest", "-v", *names]
                code = subprocess.run(cmd, cwd=ROOT, env=env, check=False).returncode
                if code:
                    return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
