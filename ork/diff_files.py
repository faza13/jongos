"""File snapshots and validation shared by diff publication and recovery."""

import difflib
import errno
import hashlib
import os
import stat
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from . import worktrees
from .common import need


@dataclass(frozen=True)
class _File:
    mode: int
    data: bytes

    def digest(self):
        return hashlib.sha256(self.data).hexdigest()


@dataclass(frozen=True)
class _Edit:
    path: str
    before: _File | None
    after: _File | None


def _read(path, *, parent=None, links=1):
    try:
        info = os.stat(path, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    need(
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == links
        and stat.S_IMODE(info.st_mode) <= 0o777,
        "Gunakan file biasa tanpa tautan atau izin khusus.",
    )
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        need(os.path.samestat(info, os.fstat(fd)), "File berubah saat dibaca. Muat ulang diff.")
        return _File(stat.S_IMODE(info.st_mode), stream.read())


def _file(root, name, *, links=1):
    path = root / name
    try:
        worktrees._mode(path)
    except ValueError as exc:
        raise ValueError(
            "Periksa jalur file. Semua folder induk harus bebas tautan simbolik."
        ) from exc
    for parent in Path(name).parents:
        if parent != Path("."):
            need(not os.path.lexists(root / parent / ".git"), "Jangan ubah repo Git bersarang.")
    return _read(path, links=links)


def _describe(edit):
    name, old, new = edit.path, edit.before, edit.after
    item = {
        "path": name,
        "status": "added" if old is None else "deleted" if new is None else "modified",
        "violations": [],
        "diff": "",
        "binary": False,
        "truncated": False,
    }
    for key, file in (("before", old), ("after", new)):
        item[key] = (
            {"mode": f"{file.mode:04o}", "size": len(file.data), "sha256": file.digest()}
            if file
            else None
        )
    a, b = old.data if old else b"", new.data if new else b""
    if b"\0" in a or b"\0" in b:
        item["binary"] = True
    elif len(a) + len(b) > 256 * 1024:
        item["truncated"] = True
    else:
        try:
            lines = difflib.unified_diff(
                a.decode().splitlines(keepends=True),
                b.decode().splitlines(keepends=True),
                f"a/{name}" if old else "/dev/null",
                f"b/{name}" if new else "/dev/null",
            )
            item["diff"] = "".join(
                line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                for line in lines
            )
        except UnicodeDecodeError:
            item["binary"] = True
    return item


def _directory(stack, path, parent=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _remove_installed(parent, leaf, staged, expected):
    need(
        os.path.samestat(staged.stat(), os.stat(leaf, dir_fd=parent, follow_symlinks=False))
        and _read(leaf, parent=parent, links=2) == expected,
        "File berubah saat pemulihan.",
    )
    os.unlink(leaf, dir_fd=parent)


def _remove_empty(root, created, *, strict=False):
    for name, device, inode in reversed(created):
        try:
            with ExitStack() as stack:
                parent = _directory(stack, root)
                *parts, leaf = name.split("/")
                for part in parts:
                    parent = _directory(stack, part, parent)
                info = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
                if (info.st_dev, info.st_ino) == (device, inode):
                    os.rmdir(leaf, dir_fd=parent)
        except OSError as exc:
            if strict and exc.errno not in (errno.ENOENT, errno.ENOTEMPTY, errno.EEXIST):
                raise


def _check_head(root, base):
    need(
        worktrees._head(root)[0] == base
        and not worktrees._git(root, "diff", "--cached", "--name-only", "-z", base),
        "HEAD atau indeks Git berubah. Periksa pekerjaan terbaru.",
    )
