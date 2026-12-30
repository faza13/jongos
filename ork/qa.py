"""Route browser requests to standalone, verified or combined runs."""

import json
from pathlib import Path

from . import browser
from .browser import _browse, _save, history, preflight
from .common import need, slug, unique_keys
from .qa_plan import ACTIONS, MAX_PLAN, _origin, _validate

__all__ = [
    "ACTIONS",
    "_browse",
    "_origin",
    "_save",
    "_validate",
    "add_commands",
    "handle",
    "history",
    "preflight",
    "read_json",
    "run",
]


def add_commands(commands):
    parser = commands.add_parser("qa", help="Uji formulir dan tampilan aplikasi lokal")
    parser.add_argument("task_id", metavar="TASK")
    parser.add_argument("plan", metavar="PLAN.json", help="Rencana uji browser lokal")
    parser.add_argument("--server", help="JSON perintah server uji untuk salinan gabungan")
    parser.add_argument("--refine-from", help="Rencana lama yang berhenti sebelum langkah pertama")


def read_json(filename):
    path = Path(filename)
    need(path.is_file(), "Pilih file JSON rencana QA")
    with path.open("rb") as file:
        data = file.read(MAX_PLAN + 1)
    need(len(data) <= MAX_PLAN, "Rencana QA melebihi 32 KiB")
    try:
        plan = json.loads(data.decode("utf-8"), object_pairs_hook=unique_keys)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Periksa sintaks dan pengodean UTF-8 pada JSON rencana QA") from None
    return plan


def handle(s, a):
    plan = read_json(a.plan)
    if a.server:
        from . import qa_local

        previous = read_json(a.refine_from) if a.refine_from else None
        return qa_local.run(s, a.task_id, plan, read_json(a.server), previous)
    need(not a.refine_from, "Gunakan --refine-from hanya bersama --server.")
    return run(s, a.task_id, plan)


def run(s, task_id: str, plan: dict, *, binding=None) -> dict:
    task = s.task(slug(task_id))
    if binding is None:
        from . import testplan, verify

        if task["mode"] == "write" or testplan.qa_owner(s, task_id):
            _validate(plan)
            return verify.browser(s, task, plan)
    return browser.run(s, task, plan, binding)
