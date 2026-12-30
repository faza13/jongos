"""Project identity and scheduled task checks, independent of dispatch and audits."""

from pathlib import Path

from .common import encode, need


def _identity(s, project):
    ref = s.project(project)
    root = Path(ref["root"])
    need(root.is_dir() and root.resolve() == root, "Lokasi proyek berubah.")
    parts = [root] if ref["kind"] == "folder" else [root, root / ".git"]
    keys = []
    for path in parts:
        need(not path.is_symlink(), "Lokasi proyek berubah.")
        st = path.stat()
        keys.append((st.st_dev, st.st_ino))
    return encode([ref, keys])


def _check(s, row):
    try:
        current = _identity(s, row["project"])
    except (OSError, RuntimeError):
        current = None
    need(current == row["identity"], "Proyek berubah. Periksa folder asal dan jadwal berkala.")


def verify_project(s, task_id):
    row = s.one(
        """SELECT r.project,r.identity FROM recurring_runs u JOIN recurring r USING(name)
           WHERE u.task_id=?""",
        task_id,
        optional=True,
    )
    if row:
        _check(s, row)
