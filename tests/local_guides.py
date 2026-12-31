"""Replay the four Ork examples with a temporary operator, registry and worker."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ork import jobs
from ork.store import Store

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "review.content-change": "tests.test_verification.Verification.test_git_ack_isolation_steer_submission_dependency_review_and_apply",
    "integration.repair": "tests.test_runs.Runs.test_one_repair_then_pass_still_needs_confirmation",
    "handoff.same-scope": "tests.test_handoff.Handoff.test_operator_transfers_scoped_checkout_into_an_acknowledged_new_session",
}


def examples(name):
    text = (ROOT / "docs" / f"{name}.md").read_text()
    return [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)]


def exercise(folder):
    home = folder / "data"
    project = folder / "ork-app"
    project.mkdir()
    for name in ("ork", "herdr", "bin", "tests", "prompts", "docs"):
        shutil.copytree(
            ROOT / name, project / name, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store")
        )
    for name in ("ork-verification.md", "ork-features.json", "README.md", "pyproject.toml"):
        shutil.copy(ROOT / name, project)

    def cli(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-B", str(ROOT / "bin/ork.py"), "--home", str(home), *args]
            )
        )

    def write(name, data):
        path = folder / name
        path.write_text(json.dumps(data))
        return path

    cli("project", "add", "ork-app", project, "--no-git")
    samples = examples("verifikasi-tugas")
    (rules,) = (v for v in samples if isinstance(v, list) and v and "kind" in v[0])
    (workflow,) = (v for v in samples if isinstance(v, dict) and "stages" in v)
    for alias, config in (("ui", rules), ("api", examples("mutu")[0])):
        app = folder / alias
        (app / "src").mkdir(parents=True)
        (app / "src/form.js").write_text("function save() {}")
        cli("project", "add", alias, app, "--no-git")
        args = ["verify", "rules", alias, write(alias + ".json", config)]
        cli(*args, "--preview")
        cli(*args)
    draft = cli("workflow", "preview", write("workflow.json", workflow))
    assert [[t["id"] for t in st["verification"]["scenarios"]] for st in draft["stages"]] == [
        ["form.colors", "form.save"],
        ["form.save"],
    ]
    check = cli("verify", "preview", "api", "--job", "BE", "--path", "domain/orders.py")
    assert [c["id"] for c in check["scenarios"]] == ["design"]

    catalog = examples("katalog-proyek")[0]
    index = cli("catalog", "map", "ork-app")["features"]
    for entry in index:
        feature = cli("catalog", "map", "ork-app", "--feature", entry["id"])
        scenario = feature["scenarios"][0]
        if scenario in CASES:
            catalog["tools"].append(
                {
                    "id": scenario,
                    "feature": feature["id"],
                    "expected": feature["expected"],
                    "required": True,
                    "simulation": True,
                    "argv": [sys.executable, "-B", "-m", "unittest", "-v", CASES[scenario]],
                    "case": CASES[scenario],
                }
            )
    approval = ["catalog", "approve", "ork-app", write("tools.json", catalog)]
    cli(*approval, "--preview")
    cli(*approval)
    file = "tests/panel.mjs"
    plan = cli("verify", "preview", "ork-app", "--job", "FE", "--path", file)
    assert {c["id"] for c in plan["scenarios"]} == {"inbox.manual-sync", *CASES}
    task = cli(
        "queue",
        "R1",
        "ork-app",
        "edit",
        "Periksa perilaku Ork",
        "--job",
        "FE",
        "--path",
        file,
        "--plan-hash",
        plan["hash"],
    )
    tid = task["id"]
    store = Store(home)
    try:
        jobs.Agent(store, store.reserve(tid, 1)["id"]).ack(1)
    finally:
        store.close()

    for item in plan["scenarios"]:
        run = cli("verify", "run", tid, item["id"])
        print(item["id"], run["state"], run["counts"])
        assert run["state"] == "PASS" and run["mode"] == "simulation"
    status = cli("verify", "status", tid)
    assert not status["blockers"] and len(status["runs"]) == 4
    audit = cli("catalog", "audit", "ork-app")
    print("Audit", audit["omitted"], audit["skill_findings"])
    assert not audit["skill_findings"]
    for feature in audit["features"]:
        assert (
            not feature["findings"] and not feature["untested"] and not feature["direct_tested"]
        ), feature


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        exercise(Path(folder).resolve())
