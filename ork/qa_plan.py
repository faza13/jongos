"""Validate browser scenarios before starting a server or browser."""

import json
import re

from .common import clean, need

MAX_PLAN = 32 * 1024
LOCAL = re.compile(
    r"(https?)://(127\.0\.0\.1|localhost|\[::1\])(?::([1-9]\d{0,4}))?(?=[/?#]|$)", re.ASCII
)
SELECTOR = re.compile(
    r"""(?:[a-zA-Z][\w-]*)?(?:[.#][a-zA-Z_][\w-]*|\[[\w-]+=(?:[\w-]+|"[\w-]+"|'[\w-]+')\])?""",
    re.ASCII,
)
DEFAULT_VIEWPORT = {"width": 1280, "height": 800}
ACTIONS = {
    "fill": ({"selector", "value"}, "Isian sesuai rencana"),
    "select": ({"selector", "value"}, "Opsi terpilih"),
    "check": ({"selector"}, "Pilihan dicentang"),
    "click": ({"selector"}, "Klik berhasil"),
    "expect_visible": ({"selector"}, "Elemen terlihat"),
    "expect_text": ({"selector", "text"}, "Teks sesuai rencana"),
    "expect_cell": ({"selector", "row", "column", "text"}, "Teks sel sesuai rencana"),
    "scroll_into_view": ({"selector"}, "Elemen digulir ke area tampilan"),
    "expect_in_viewport": ({"selector"}, "Seluruh elemen berada dalam area tampilan"),
    "layout": (set(), "Halaman tidak melampaui lebar tampilan"),
    "screenshot": (set(), "Tangkapan layar tersimpan"),
}


def _origin(url):
    match = LOCAL.match(url)
    if not match or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return None
    scheme, host, port = match.groups()
    port = int(port or (443 if scheme == "https" else 80))
    if port <= 65535:
        return f"{scheme}://{host}:{port}"


def _validate(plan):
    need(
        isinstance(plan, dict)
        and {"url", "steps"} <= plan.keys() <= {"url", "steps", "timeout_ms", "viewport"},
        "Isi url dan steps. Opsi yang tersedia hanya timeout_ms dan viewport.",
    )
    clean(plan["url"], 2048)
    origin = _origin(plan["url"])
    need(origin, "Gunakan HTTP(S) di 127.0.0.1, localhost atau [::1] tanpa kredensial")
    timeout = plan.get("timeout_ms", 3000)
    need(type(timeout) is int and 100 <= timeout <= 5000, "Isi timeout_ms antara 100 dan 5000")
    viewport = plan.get("viewport", DEFAULT_VIEWPORT)
    need(
        isinstance(viewport, dict)
        and viewport.keys() == DEFAULT_VIEWPORT.keys()
        and all(type(n) is int and 320 <= n <= 1920 for n in viewport.values()),
        "Isi width dan height antara 320 dan 1920 piksel",
    )
    steps = plan["steps"]
    need(isinstance(steps, list) and 1 <= len(steps) <= 24, "Isi 1 sampai 24 langkah QA")
    for i, step in enumerate(steps, 1):
        action = step.get("action") if isinstance(step, dict) else None
        need(isinstance(action, str) and action in ACTIONS, f"Aksi QA langkah {i} tidak dikenal")
        fields, _ = ACTIONS[action]
        need(step.keys() == fields | {"action"}, f"Periksa kolom langkah {i} untuk {action}")
        if "selector" in fields:
            selector = step["selector"]
            need(
                isinstance(selector, str)
                and 0 < len(selector) <= 200
                and SELECTOR.fullmatch(selector),
                f"Gunakan selector CSS sederhana pada langkah {i}",
            )
        if "value" in fields:
            clean(step["value"], 1024)
        if "text" in fields:
            clean(step["text"], 300)
        if action == "expect_cell":
            need(
                all(type(step[k]) is int and 1 <= step[k] <= 10000 for k in ("row", "column")),
                "Isi row dan column dari 1 sampai 10000.",
            )
    need(sum(st["action"] == "screenshot" for st in steps) <= 3, "Maksimal 3 aksi screenshot")
    size = len(json.dumps(plan, ensure_ascii=False, separators=(",", ":")).encode())
    need(size <= MAX_PLAN, "Rencana QA melebihi 32 KiB")
    return origin, timeout, viewport.copy()
