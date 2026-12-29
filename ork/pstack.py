"""Read local PStack guides by name, without running a PStack process."""

import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

ROOT = Path.home() / ".local/share/pstack-herdr/upstream/skills"
_LIMIT = 48 * 1024
_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,95}")
_CONTROL = re.compile(r"[\0-\x08\x0b-\x0c\x0e-\x1f\x7f]")


@contextmanager
def _folder(*parts):
    # Pin each directory while looking up the next entry, even during an upgrade.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(ROOT.anchor, flags)
    try:
        for part in (*ROOT.parts[1:], *parts):
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _document(name):
    if isinstance(name, str):
        if _SLUG.fullmatch(name):
            return name, "SKILL.md"
        kind, _, slug = name.partition("/")
        if kind == "playbooks" and _SLUG.fullmatch(slug):
            return "poteto-mode", "playbooks", slug + ".md"
    raise ValueError("Nama panduan PStack tidak valid")


def _valid(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= _LIMIT


def read(name: str) -> str:
    *folders, filename = _document(name)
    try:
        with _folder(*folders) as folder:
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(filename, flags, dir_fd=folder), "rb") as file:
                if not _valid(os.fstat(file.fileno())):
                    raise ValueError(f"Panduan PStack harus file biasa berukuran 1–{_LIMIT} byte")
                data = file.read(_LIMIT + 1)
        text = data.decode("utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Panduan PStack tidak dapat dibaca: {name}") from exc
    if len(data) > _LIMIT or not text.strip() or _CONTROL.search(text):
        raise ValueError(f"Isi panduan PStack tidak valid: {name}")
    return text


def _listed(name):
    *folders, filename = _document(name)
    try:
        with _folder(*folders) as folder:
            return _valid(os.stat(filename, dir_fd=folder, follow_symlinks=False))
    except OSError:
        return False


def _principles():
    # The standalone router also controls autonomy, delegation and model selection.
    # Import just its principle selector, never those execution instructions.
    for section in read("poteto-mode").split("\n## "):
        heading, _, body = section.partition("\n")
        if heading.strip() == "Principles" and body.strip():
            return body.strip()
    raise ValueError("Bagian Principles tidak ditemukan di poteto-mode")


def catalog() -> dict:
    """Check the router. Read other guides only when an agent requests them."""
    result = {"available": False, "root": str(ROOT), "skills": [], "playbooks": []}
    try:
        principles = _principles()
        with _folder() as root:
            skills = sorted(n for n in os.listdir(root) if _SLUG.fullmatch(n) and _listed(n))
    except (OSError, ValueError) as exc:
        return dict(result, reason=str(exc))
    try:
        with _folder("poteto-mode", "playbooks") as folder:
            names = (f[:-3] for f in os.listdir(folder) if f.endswith(".md"))
            result["playbooks"] = sorted(
                n for n in names if _SLUG.fullmatch(n) and _listed("playbooks/" + n)
            )
    except OSError:
        pass
    return dict(result, available=True, skills=skills, principles=principles)
