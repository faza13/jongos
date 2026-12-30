"""A durable intent bridges SQLite decisions and exclusive filesystem publication."""

import fcntl
import hashlib
import json
import os
import uuid
from contextlib import ExitStack, nullcontext
from pathlib import Path

from . import changes, folders
from .store import _plain_root, encode, need, slug


def _metadata(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
    return json.loads(row["value"]) if row else {}


def _committed(s, plan):
    receipt = _metadata(s, "diff:" + plan["task_ids"][0])
    target = "applied" if plan["interrupted"] == "apply" else "restored"
    return receipt.get("decision") == target


def _finish(s, key, plan):
    if plan["interrupted"] == "restore" or not _committed(s, plan):
        s.sql("DELETE FROM checkpoints WHERE token=?", (plan["token"],))
    s.sql("DELETE FROM metadata WHERE key=?", (key,))


def pending_view(s, tid):
    """Older panels can display the CLI instruction but cannot replay a stale decision."""
    plan = _metadata(s, "diff-pending:" + s.task(tid)["project"])
    if not plan:
        return None
    first = plan["task_ids"][0]
    return {
        "task_id": tid,
        "task_ids": plan["task_ids"],
        "project": plan["project"],
        "interrupted": plan["interrupted"],
        "decision": None,
        "can_apply": False,
        "can_reject": False,
        "files": [],
        "violations": [f"Jika operasi terputus, periksa ork diff {first} --rollback."],
        "fingerprint": hashlib.sha256(encode(plan).encode()).hexdigest(),
    }


def run(s, args):
    tid = slug(args.id)
    alias = s.task(tid)["project"]
    key = "diff-pending:" + alias
    # SQLite cannot hold one transaction across both the intent and the decision.
    with (s.home / ("diff-" + slug(alias) + ".lock")).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Diff proyek sedang diproses. Tunggu lalu periksa kembali.") from exc
        plan = _metadata(s, key)
        if plan:
            need(
                tid in plan["task_ids"]
                and (args.rollback or args.restore is not None)
                and not args.group,
                f'Periksa operasi terputus dengan ork diff {plan["task_ids"][0]} --rollback.',
            )
            with s.tx() if args.restore is not None else nullcontext():
                return _recover(s, key, plan, tid, args.restore)
        if args.restore is not None:
            last = _metadata(s, "diff-recovered:" + tid)
            if last.get("fingerprint") == args.restore:
                return last
        if args.rollback or args.reject is not None:
            return changes._decide(s, args)

        # Validate again after committing the checkpoint. Nothing has moved yet.
        view, root, edits = changes._decide(s, args)
        info = root.stat()
        backup = root / (".ork-diff-" + uuid.uuid4().hex)
        plan = {
            "task_ids": view.get("task_ids", [tid]),
            "project": alias,
            "kind": view["kind"],
            "base_sha": view["base_sha"],
            "root_id": [info.st_dev, info.st_ino],
            "backup": str(backup),
            "token": view["fingerprint"],
            "paths": [e.path for e in edits],
            "interrupted": "restore" if args.restore is not None else "apply",
        }
        with s.tx():
            changes._checkpoint(s, plan["token"], edits)
            s.sql("INSERT INTO metadata VALUES(?,?)", (key, encode(plan)))
        try:
            return changes._decide(s, args, backup)
        finally:
            # An incomplete undo or cleanup must retain the journal for inspection.
            if not os.path.lexists(backup):
                with s.tx():
                    _finish(s, key, plan)


def _same(a, b):
    try:
        return os.path.samestat(a.lstat(), b.lstat())
    except FileNotFoundError:
        return False


def _signature(data):
    return (data.digest(), data.mode) if data else (None, None)


def _inspect(root, backup, index, row, committed):
    name = row["path"]
    old = backup / f"{index}.old"
    new = backup / f"{index}.new"
    linked_old = _same(root / name, old)
    linked_new = _same(root / name, new)
    current = changes._file(root, name, links=2 if linked_old or linked_new else 1)
    prior = changes._File(row["mode"], row["content"]) if row["content"] is not None else None
    target = row["after_hash"], row["after_mode"]
    saved = changes._read(old, links=2 if linked_old else 1)
    staged = changes._read(new, links=2 if linked_new else 1)
    need(not saved or saved == prior, "Cadangan lama berubah.")
    need(not staged or _signature(staged) == target, "File persiapan berubah.")
    if committed:
        need(_signature(current) == target, "Sumber berubah setelah keputusan.")
        return None
    if current == prior and not linked_new:
        return None
    need(current is None or linked_new, "Ada suntingan lokal.")
    need(saved == prior, "Cadangan lama tidak lengkap.")
    return changes._Edit(name, current, prior)


def _undo(root, backup, index, edit):
    with ExitStack() as stack:
        parent = changes._directory(stack, root)
        *parts, leaf = edit.path.split("/")
        for part in parts:
            parent = changes._directory(stack, part, parent)
        if edit.before:
            changes._remove_installed(parent, leaf, backup / f"{index}.new", edit.before)
        if edit.after:
            old = backup / f"{index}.old"
            need(changes._read(old) == edit.after, "Cadangan berubah.")
            os.link(old, leaf, dst_dir_fd=parent, follow_symlinks=False)


def _inventory(backup, paths):
    if not os.path.lexists(backup):
        return [], []
    folders._directory(backup)
    entries = sorted(backup.iterdir())
    known = {"paths.json", "probe", "created.json"}
    for index in range(len(paths)):
        known.update((f"{index}.new", f"{index}.old"))
    need(
        all(p.name in known and not p.is_symlink() and p.is_file() for p in entries),
        "Ada file asing di cadangan.",
    )
    for name in ("paths.json", "probe"):
        if backup / name in entries:
            need((backup / name).read_text() == encode(paths), "Daftar jalur berubah.")
    created = []
    if backup / "created.json" in entries:
        created = json.loads((backup / "created.json").read_text())
        parents = {str(p) for name in paths for p in Path(name).parents if p != Path(".")}
        need(all(name in parents for name, _, _ in created), "Daftar direktori berubah.")
    return entries, created


def _recover(s, key, plan, tid, expected):
    project = s.project(plan["project"])
    root = folders._directory(Path(project["root"]))
    backup = Path(plan["backup"])
    info = root.stat()
    need(
        backup.parent == root and [info.st_dev, info.st_ino] == plan["root_id"],
        "Akar proyek berubah. Periksa lokasi cadangan.",
    )
    saved = s.rows("SELECT * FROM checkpoints WHERE token=?", plan["token"])
    by_path = {row["path"]: row for row in saved}
    need(set(plan["paths"]) == by_path.keys(), "Titik pemulihan tidak lengkap.")
    rows = [by_path[name] for name in plan["paths"]]
    committed = _committed(s, plan)
    problems, actions, created, entries = [], [], [], []
    try:
        if plan["kind"] == "git":
            changes._check_head(root, plan["base_sha"])
        else:
            _plain_root(root)
        entries, created = _inventory(backup, plan["paths"])
        for index, row in enumerate(rows):
            edit = _inspect(root, backup, index, row, committed)
            if edit:
                actions.append((index, edit))
    except (ValueError, OSError, TypeError) as exc:
        problems.append(str(exc))
    files = [changes._describe(edit) for _, edit in actions]
    fingerprint = hashlib.sha256(encode([s.instance, plan, committed, files]).encode()).hexdigest()
    if expected is None:
        return {
            "task_id": tid,
            "task_ids": plan["task_ids"],
            "kind": plan["kind"],
            "base_sha": plan["base_sha"],
            "project": plan["project"],
            "backup": str(backup),
            "interrupted": plan["interrupted"],
            "committed": committed,
            "files": files,
            "rollback": True,
            "fingerprint": fingerprint,
            "violations": problems,
            "can_restore": not problems,
        }
    need(not problems, " ".join(problems))
    need(expected == fingerprint, "Pratinjau pemulihan usang. Periksa kembali.")
    for index, edit in reversed(actions):
        _undo(root, backup, index, edit)
    for index, row in enumerate(rows):
        need(_inspect(root, backup, index, row, committed) is None, "Pemulihan belum lengkap.")
    if not committed:
        changes._remove_empty(root, created)
    for entry in entries:
        entry.unlink()
    if backup.exists():
        backup.rmdir()
    _finish(s, key, plan)
    result = {
        "task_id": tid,
        "task_ids": plan["task_ids"],
        "decision": "recovered",
        "committed": committed,
        "fingerprint": fingerprint,
    }
    s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", ("diff-recovered:" + tid, encode(result)))
    s.event(tid, "diff_recovered", f'Pemulihan operasi {plan["interrupted"]} · {fingerprint}')
    return result
