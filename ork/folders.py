"""Snapshot and isolate trusted local projects without a Git repository."""

import hashlib
import json
import os
import re
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path

# Relative name -> (file type and permissions, content digest or link target).
_Manifest = dict[str, tuple[int, str]]


@contextmanager
def _file_errors():
    try:
        yield
    except OSError as exc:
        raise ValueError(f"Gagal mengakses berkas atau folder: {exc.filename}") from exc


def _directory(path: Path, *, outside: Path | None = None, new: bool = False) -> Path:
    if not isinstance(path, Path) or ".." in path.parts or "\0" in str(path):
        raise ValueError(f"Jalur folder tidak valid: {path}")
    path = path.absolute()
    if any(part.casefold() == ".git" for part in path.parts):
        raise ValueError("Folder .git tidak boleh diakses")
    original = outside.lstat() if outside is not None else None
    # Check identities too, since different spellings can name the same folder.
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if new:
                return path
            raise ValueError(f"Folder tidak ditemukan: {part}") from None
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Harus berupa folder tanpa tautan simbolik: {part}")
        if original and os.path.samestat(original, info):
            raise ValueError("Salinan harus berada di luar folder asli")
    if new:
        raise ValueError("Tujuan salinan sudah ada")
    if outside is not None and any(os.path.samestat(info, p.lstat()) for p in outside.parents):
        raise ValueError("Salinan tidak boleh mencakup folder asli")
    return path


def _scan(root: Path, approved: set[str] | None = None, *, checkout: bool = False) -> _Manifest:
    entries = {}
    pending = [root]
    while pending:
        path = pending.pop()
        name = path.relative_to(root).as_posix()
        info = path.lstat()
        mode = info.st_mode
        value = ""
        if stat.S_ISDIR(mode):
            for child in path.iterdir():
                if child.name.casefold() == ".git":
                    if approved is not None:
                        raise ValueError(f"Proyek berisi repositori Git: {child}")
                    continue
                pending.append(child)
        elif stat.S_ISREG(mode):
            if checkout and info.st_nlink != 1:
                raise ValueError(f"Tautan keras dalam salinan: {name}")
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
                value = hashlib.file_digest(file, "sha256").hexdigest()
        elif approved is not None:
            raise ValueError(f"Tautan simbolik atau berkas khusus tidak diizinkan: {name}")
        elif stat.S_ISLNK(mode):
            value = os.readlink(path)
        entries[name] = (mode, value)

    # At this point a writable tree contains only real directories and files.
    for name in approved or ():
        try:
            mode = (root / name).lstat().st_mode
        except FileNotFoundError:
            continue  # A new file or a deletion.
        if not stat.S_ISREG(mode):
            raise ValueError(f"Jalur persetujuan harus menunjuk ke berkas: {name}")
    return entries


def _fingerprint(entries: _Manifest) -> str:
    data = json.dumps(entries, sort_keys=True).encode()
    return "folder:" + hashlib.sha256(data).hexdigest()


def snapshot(root: Path) -> str:
    """Read link targets as names only and omit Git metadata."""
    with _file_errors():
        return _fingerprint(_scan(_directory(root)))


def _source(root: Path, base: str, paths: list[str]) -> tuple[_Manifest, set[str]]:
    if not isinstance(base, str) or not re.fullmatch(r"folder:[0-9a-f]{64}", base):
        raise ValueError("Sidik jari dasar folder tidak valid")
    if not isinstance(paths, list) or not paths:
        raise ValueError("Daftar berkas yang disetujui wajib diisi")
    for name in paths:
        if (
            not isinstance(name, str)
            or not name.strip()
            or re.search(r"[\x00-\x1f\x7f\\:*?\[\]]", name)
            or any(part.casefold() in {"", ".", "..", ".git"} for part in name.split("/"))
        ):
            raise ValueError(f"Jalur berkas relatif tidak valid: {name!r}")
    approved = set(paths)
    entries = _scan(root, approved)
    if _fingerprint(entries) != base:
        raise ValueError("Folder asli berubah sejak persetujuan")
    return entries, approved


def prepare(root: Path, base: str, paths: list[str], dest: Path) -> None:
    """Copy only the inspected tree into a fresh, independent directory."""
    with _file_errors():
        root = _directory(root)
        dest = _directory(dest, outside=root, new=True)
        entries, approved = _source(root, base, paths)
        dest.mkdir(parents=True)
        try:
            # Parents precede children. Restore directory permissions last.
            for name, (mode, _) in entries.items():
                if stat.S_ISDIR(mode):
                    if name != ".":
                        (dest / name).mkdir()
                else:
                    shutil.copy2(root / name, dest / name, follow_symlinks=False)
            for name, (mode, _) in reversed(entries.items()):
                if stat.S_ISDIR(mode):
                    shutil.copystat(root / name, dest / name, follow_symlinks=False)
            if _scan(dest, approved, checkout=True) != entries or _scan(root, approved) != entries:
                raise ValueError("Folder asli atau salinan berubah saat penyalinan")
        except BaseException:
            shutil.rmtree(dest)
            raise


def verify_changes(root: Path, checkout: Path, base: str, paths: list[str]) -> dict:
    """Compare all files against the original, provided it still matches the base."""
    with _file_errors():
        root = _directory(root)
        checkout = _directory(checkout, outside=root)
        before, approved = _source(root, base, paths)
        after = _scan(checkout, approved, checkout=True)
        files = {
            name
            for tree in (before, after)
            for name, (mode, _) in tree.items()
            if stat.S_ISREG(mode)
        }
        changed = {name for name in files if before.get(name) != after.get(name)}
        # Only parent directories required by approved file additions or removals
        # may appear or disappear. Preserve permissions on existing directories.
        directories = (before.keys() | after.keys()) - files
        parents = {p.as_posix() for path in changed for p in Path(path).parents}
        valid_dirs = all(
            before.get(name) == after.get(name)
            or (name in parents and (name not in before or name not in after))
            for name in directories
        )
        return {"ok": changed <= approved and valid_dirs, "changed_files": sorted(changed)}
