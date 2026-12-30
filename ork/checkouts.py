"""Reserve checkout identities before I/O, then publish one validated task graph."""

import fcntl
import hashlib
import json
import os
import stat
from pathlib import Path

from . import folders, worktrees
from .common import encode, need, uid


def key(*identity):
    return "checkout:" + hashlib.sha256(encode(identity).encode()).hexdigest()


def _pending(s, name):
    row = s.one("SELECT value FROM metadata WHERE key=?", name, optional=True)
    return json.loads(row["value"]) if row else None


def task_id(s, name):
    old = _pending(s, name)
    if not old:
        return uid("t")
    return old["id"]


def _reserve(s, plans):
    recovered = set()
    for name, spec in plans.items():
        old = _pending(s, name)
        dest = Path(spec["checkout"])
        if os.path.lexists(dest):
            need(old == spec, f"Salinan persiapan berbeda. Periksa {dest} sebelum mencoba lagi.")
            recovered.add(name)
        s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", (name, encode(spec)))
    return recovered


def prepare(spec):
    """Create a fresh destination. The caller decides whether recovery is allowed."""
    root, dest = Path(spec["root"]), Path(spec["checkout"])
    dest.parent.mkdir(mode=0o700, exist_ok=True)
    folders._directory(dest.parent)
    backend = folders if spec["kind"] == "folder" else worktrees
    backend.prepare(root, spec["base"], spec["paths"], dest)


def _tree(path, *, git=False):
    """Measure regular files without following links. Bind replacements to a new preview."""
    root = path.lstat()
    need(stat.S_ISDIR(root.st_mode), "Periksa folder kerja. Symlink tidak diizinkan.")
    need(root.st_dev == path.parent.stat().st_dev, "Periksa titik kait di folder kerja.")
    size = 0
    digest = hashlib.sha256()
    pending = [path]
    while pending:
        current = pending.pop()
        info = current.lstat()
        need(info.st_dev == root.st_dev, "Periksa titik kait di dalam salinan.")
        directory = stat.S_ISDIR(info.st_mode)
        need(
            directory or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
            "Periksa symlink, tautan keras atau berkas khusus dalam salinan.",
        )
        if current.name.casefold() == ".git":
            need(git and current == path / ".git" and not directory, "Periksa repo Git bersarang.")
        digest.update(
            os.fsencode(current.relative_to(path))
            + b"\0"
            + str((info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_ctime_ns)).encode()
        )
        if directory:
            pending.extend(sorted(current.iterdir()))
        else:
            size += info.st_size
    return size, digest.hexdigest()


def _verify_git(source, path, base, paths):
    # Validate both directions before letting Git interpret the checkout's .git file.
    admin = source / ".git" / "worktrees" / path.name
    try:
        registered = worktrees._mode(admin) is not None and admin.is_dir()
    except ValueError:
        registered = False
    need(registered, "Periksa lokasi .git dan pendaftaran worktree di repo utama.")
    _tree(admin)
    need(
        (path / ".git").read_bytes() == b"gitdir: " + os.fsencode(admin) + b"\n"
        and (admin / "gitdir").read_bytes() == os.fsencode(path / ".git") + b"\n"
        and (admin / "commondir").read_bytes() == b"../..\n",
        "Pendaftaran worktree berbeda. Periksa git worktree list di repo sumber.",
    )
    need(
        not any(
            p.name in {"locked", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "sequencer"}
            or p.name.startswith("rebase-")
            or p.name.endswith(".lock")
            for p in admin.iterdir()
        ),
        "Worktree terkunci atau operasi Git belum selesai. Periksa git status.",
    )
    git = worktrees._git
    try:
        diff = worktrees.verify_changes(path, base, paths)
        flags = git(path, "ls-files", "-v", "-z").split(b"\0")
        source_head, _ = worktrees._head(source)
    except ValueError as exc:
        raise ValueError("Git gagal memeriksa worktree. Periksa basis dan git status.") from exc
    need(
        diff["ok"] and not diff["changed_files"] and all(f.startswith(b"H ") for f in flags if f),
        "Periksa HEAD, indeks dan perubahan lokal dengan git status --ignored. Amankan hasil dahulu.",
    )
    try:
        commits = set(
            git(path, "reflog", "show", "--format=%H", "HEAD").decode("ascii").splitlines()
        )
        commits.add(base)
        if (admin / "ORIG_HEAD").exists():
            commits.add(
                git(path, "rev-parse", "--verify", "ORIG_HEAD^{commit}").decode("ascii").strip()
            )
        for commit in commits:
            if commit != source_head:
                git(source, "merge-base", "--is-ancestor", commit, source_head)
    except ValueError as exc:
        raise ValueError(
            "Periksa git reflog. Ada commit yang belum terbukti masuk ke sumber."
        ) from exc
    return source_head


def _verify(spec, recovered):
    root, dest = Path(spec["root"]), Path(spec["checkout"])
    base, paths = spec["base"], spec["paths"]
    folders._directory(dest, outside=root)
    if spec["kind"] == "folder":
        result = folders.verify_changes(root, dest, base, paths)
    else:
        need(not worktrees._changes(root), "Proyek asal berubah.")
        if recovered:
            # Reuse the same bidirectional registration and file checks as cleanup.
            _tree(dest, git=True)
            need(_verify_git(root, dest, base, paths) == base, "Basis Git berubah.")
            return
        result = worktrees.verify_changes(dest, base, paths)
    need(
        result["ok"] and not result["changed_files"],
        f"Salinan persiapan berubah. Periksa {dest} sebelum mencoba lagi.",
    )


def publish(s, request, record, outer=None):
    """record must only read inputs and write SQL. Nested calls join the owner's plan."""
    if s.db.in_transaction:
        return record(outer)
    if request is None:
        with s.tx():
            return record(None)
    # Serialize retries across processes without holding a SQLite lock during I/O.
    # Bound the lock file count even when every request has a different name.
    with (s.home / (".prepare-" + key(request)[-2:])).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        plans = {}
        with s.tx():
            s.sql("SAVEPOINT graph")
            result = record(plans)
            if not plans:
                s.sql("RELEASE graph")
                return result
            s.sql("ROLLBACK TO graph")
            s.sql("RELEASE graph")
            recovered = _reserve(s, plans)

        for name, spec in plans.items():
            if name not in recovered:
                prepare(spec)
        for name, spec in plans.items():
            _verify(spec, name in recovered)

        with s.tx():
            current = {}
            result = record(current)
            need(current == plans, "Cakupan atau proyek berubah. Periksa ulang permintaan.")
            for name, spec in plans.items():
                removed = s.sql(
                    "DELETE FROM metadata WHERE key=? AND value=?", (name, encode(spec))
                )
                need(removed.rowcount == 1, "Catatan persiapan berubah.")
            return result
