import json
import re
import secrets
from datetime import UTC, datetime


class CapacityFull(ValueError):
    """Transient reservation failure. Leave the scheduled task eligible."""


def uid(prefix):
    return prefix + secrets.token_hex(8)


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def clean(text, length=8000):
    need(
        isinstance(text, str) and text.strip() and len(text) <= length and "\0" not in text,
        "Teks kosong atau terlalu panjang",
    )
    need(
        not re.search(
            r"(?i)bearer\s+\S{8,}|(?:gh[pousr]_|glpat-|sk-proj-|github_pat_|-----BEGIN .*PRIVATE KEY)[\w-]*|(?:password|api[_-]?key|token|secret)\s*[:=]\s*\S{5,}",
            text,
        ),
        "Jangan masukkan kredensial",
    )
    return text.strip()


def slug(value):
    need(
        isinstance(value, str) and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", value),
        "ID tidak valid",
    )
    return value


def scoped_paths(paths):
    need(
        isinstance(paths, list) and paths and all(isinstance(p, str) for p in paths),
        "Isi paths dengan daftar file relatif yang akan diubah",
    )
    return sorted(set(paths))


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def unique_keys(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), "Hapus kunci ganda dalam objek JSON")
    return obj
