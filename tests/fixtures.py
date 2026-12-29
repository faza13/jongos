import json
import subprocess
import sys
from pathlib import Path


def make_pair(root: Path) -> tuple[Path, Path]:
    for name, states in [("api", ["completed", "failed"]), ("ui", ["completed"])]:
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "states.json").write_text(json.dumps(states, indent=2) + "\n")
        for args in [
            ["init", "-q"],
            ["add", "states.json"],
            [
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "initial fixture",
            ],
        ]:
            subprocess.run(["git", *args], cwd=folder, check=True)
    return root / "api", root / "ui"


if __name__ == "__main__":
    make_pair(Path(sys.argv[1]))
