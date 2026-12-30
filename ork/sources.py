import os
import subprocess
from pathlib import Path

from .common import need


def git_environment():
    return {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "GIT_NO_LAZY_FETCH": "1",
    }


def read_snapshot(folder):
    """Fingerprint tracked edits and visible untracked metadata without storing file contents."""
    import hashlib

    raw = subprocess.check_output(
        [
            "git",
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=false",
            "-C",
            str(folder),
            "status",
            "--porcelain=v1",
            "--no-renames",
            "--untracked-files=all",
            "-z",
        ],
        env=git_environment(),
        stderr=subprocess.PIPE,
        timeout=30,
    )
    digest = hashlib.sha256(raw)
    for row in raw.split(b"\0"):
        if row:
            path = Path(folder) / os.fsdecode(row[3:])
            try:
                st = path.lstat()
            except FileNotFoundError:
                continue
            digest.update(str((st.st_ino, st.st_size, st.st_mode, st.st_mtime_ns)).encode())
    return digest.hexdigest()


def git(folder, *args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(folder), *args],
        env=git_environment(),
        text=True,
        stderr=subprocess.PIPE,
        timeout=12,
    ).strip()


def _plain_root(root):
    need(root.is_dir() and root.resolve() == root, "Folder proyek berubah.")
    need(
        not any(os.path.lexists(parent / ".git") for parent in (root, *root.parents)),
        "Folder berada di dalam repo Git. Gunakan root Git tanpa --no-git.",
    )
