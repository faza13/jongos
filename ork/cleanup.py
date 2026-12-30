"""Preview and remove selected, verified local checkouts. Keep Ork history intact."""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from . import folders, worktrees
from .checkouts import _tree, _verify_git
from .common import encode, need


def add_commands(commands):
    parser = commands.add_parser(
        "cleanup",
        allow_abbrev=False,
        help="Periksa sesi dan bersihkan salinan kerja yang sudah tidak terpakai.",
        description="Lihat pratinjau dahulu. Sesi dan riwayat tugas tetap disimpan.",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--preview", action="store_true", help="Tampilkan pratinjau (bawaan).")
    action.add_argument("--apply", action="store_true", help="Hapus hanya salinan yang dipilih.")
    parser.add_argument("--id", action="append", help="ID tugas dari checkouts. Bisa diulang.")
    parser.add_argument("--confirm", metavar="DIGEST", help="Nilai digest lengkap dari pratinjau.")


def _digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def _protections(s, sessions):
    tasks = {t["id"]: t for t in s.rows("SELECT id,state,request_id,mode,depends FROM tasks")}
    busy = {
        tid for tid, task in tasks.items() if task["state"] not in ("done", "failed", "cancelled")
    }
    busy.update(r["task_id"] for r in sessions if r["active"] and r["task_id"])
    busy.update(
        row["task_id"]
        for row in s.rows(
            "SELECT task_id FROM schedules UNION SELECT task_id FROM decisions WHERE task_id IS NOT NULL AND status='open'"
        )
    )
    invalid = "Riwayat tugas tidak lengkap. Periksa sesi, antrean dan dependensi dahulu."
    need(busy <= tasks.keys(), invalid)
    groups = {tasks[tid]["request_id"] for tid in busy if tasks[tid]["mode"] == "write"}
    reasons = {
        tid: "Tunggu tes gabungan dan penyelesaian tugas tulis dalam permintaan ini."
        for tid, task in tasks.items()
        if task["request_id"] in groups
    }
    pending = list(busy)
    visited = set()
    while pending:
        tid = pending.pop()
        if tid in visited:
            continue
        visited.add(tid)
        try:
            dependencies = json.loads(tasks[tid]["depends"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError(invalid) from exc
        need(isinstance(dependencies, list), invalid)
        for dep in dependencies:
            need(isinstance(dep, str) and dep in tasks, invalid)
            reasons[dep] = "Hasil masih diperlukan tugas lain. Selesaikan tugas terkait dahulu."
            pending.append(dep)
    for tid in busy:
        reasons[tid] = "Tugas belum selesai. Periksa status dan antrean tugas."
    for row in sessions:
        if row["active"] and row["task_id"]:
            reasons[row["task_id"]] = "Sesi masih aktif. Periksa ork status."
    return reasons


def _overlaps(path, other):
    left, right = Path(str(path).casefold()), Path(other.casefold())
    return left.is_relative_to(right) or right.is_relative_to(left)


def _inspect(home, row, reason, active, projects, *, recheck):
    tid = row["id"]
    path = home / "checkouts" / tid
    item = {
        key: row[key]
        for key in ("id", "request_id", "project", "kind", "state", "revision", "checkout")
    }
    item.update(removable=False, reason=None, size_bytes=None, fingerprint=None)
    try:
        need(
            re.fullmatch(r"t[0-9a-f]{16}", tid)
            and row["checkout"] == str(path)
            and row["mode"] == "write"
            and row["kind"] in ("git", "folder"),
            "Lokasi atau izin salinan tidak cocok dengan tugas Ork. Periksa riwayat.",
        )
        need(
            not any(_overlaps(path, root) for root in projects),
            "Lokasi juga terdaftar sebagai proyek. Periksa alias proyek.",
        )
        need(
            not any(_overlaps(path, root) for root in active),
            "Folder dipakai sesi aktif. Periksa ork status.",
        )
        need(
            not row["attempt_id"]
            or (row["session_root"] == str(path) and row["session_base"] == row["base_sha"]),
            "Lokasi atau basis sesi berbeda. Periksa riwayat tugas.",
        )
        folders._directory(path)
        item["size_bytes"], stamp = _tree(path, git=row["kind"] == "git")
        need(not reason, reason)
        source = Path(row["root"])
        need(
            source.is_absolute() and not row["removed"] and not _overlaps(home, str(source)),
            "Periksa pendaftaran dan lokasi proyek sumber.",
        )
        folders._directory(source)
        base = row["base_sha"]
        paths = json.loads(row["paths"])
        if row["kind"] == "folder":
            need(shutil.rmtree.avoids_symlink_attacks, "Sistem tidak mendukung penghapusan aman.")
            changes = folders.verify_changes(source, path, base, paths)
            need(
                changes["ok"] and not changes["changed_files"],
                "Salinan berbeda dari sumber. Amankan perubahan lokal dahulu.",
            )
            current = base
        else:
            current = _verify_git(source, path, base, paths)
        if recheck:
            folders._directory(path)
            need(
                _tree(path, git=row["kind"] == "git")[1] == stamp,
                "Isi salinan berubah selama pemeriksaan. Periksa ulang folder kerja.",
            )
        item["fingerprint"] = _digest([row, stamp, current])
        item["removable"] = True
    except (OSError, TypeError, json.JSONDecodeError):
        item["reason"] = "Salinan tidak dapat diperiksa. Periksa berkas, izin dan riwayat tugas."
    except ValueError as exc:
        item["reason"] = str(exc)
    return item


def _unregistered(s):
    """Report directory entries by name only. Never follow or reclaim them."""
    parent = s.home / "checkouts"
    if parent.is_symlink() or not parent.is_dir():
        return
    known = {row["checkout"] for row in s.rows("SELECT checkout FROM grants")}
    pending = {}
    for row in s.rows("SELECT value FROM metadata WHERE key GLOB 'checkout:*'"):
        spec = json.loads(row["value"])
        pending[spec["checkout"]] = spec
    for path in sorted(parent.iterdir()):
        if str(path) in known:
            continue
        spec = pending.get(str(path), {})
        yield dict(
            id=path.name,
            checkout=str(path),
            request_id=spec.get("request_id"),
            project=spec.get("project"),
            kind=spec.get("kind"),
            state="preparing" if spec else "unregistered",
            reason=(
                "Persiapan belum selesai. Coba ulang permintaan yang sama."
                if spec else "Tanpa izin tercatat. Periksa pemilik secara manual."
            ),
            revision=None,
            removable=False,
            size_bytes=None,
            fingerprint=None,
        )


def _inventory(s, only=None):
    sessions = s.rows("""SELECT a.id,a.task_id,a.root,a.display_name,a.active,t.state
        FROM sessions a LEFT JOIN tasks t ON t.id=a.task_id ORDER BY a.id""")
    active = [r["root"] for r in sessions if r["active"]]
    protected = _protections(s, sessions)
    for r in sessions:
        del r["root"]
        r.update(
            active=bool(r["active"]),
            removable=False,
            size_bytes=0,
            reason="Sesi masih aktif." if r["active"] else "Riwayat sesi tetap disimpan.",
        )
    projects = [r["root"] for r in s.rows("SELECT root FROM projects")]
    grants = s.rows(
        """SELECT t.id,t.request_id,t.project,t.state,t.revision,t.mode,t.attempt_id,
                  g.checkout,g.paths,g.base_sha,p.kind,p.root,m.key AS removed,
                  a.root AS session_root,a.base_sha AS session_base
           FROM grants g JOIN tasks t ON t.id=g.task_id JOIN projects p ON p.alias=t.project
           LEFT JOIN sessions a ON a.id=t.attempt_id AND a.task_id=t.id
           LEFT JOIN metadata m ON m.key='project_removed:' || t.project
           WHERE (? IS NULL OR t.id=?) AND t.id NOT IN
              (SELECT task_id FROM events WHERE kind='cleanup_removed' AND task_id IS NOT NULL)
           ORDER BY t.id""",
        only,
        only,
    )
    items = [
        _inspect(s.home, r, protected.get(r["id"]), active, projects, recheck=only is not None)
        for r in grants
    ]
    if only is None:
        items.extend(_unregistered(s))
    return sessions, items


def preview(s):
    sessions, items = _inventory(s)
    return {
        "mode": "preview",
        "digest": _digest([s.instance, str(s.home), sessions, items]),
        "sessions": sessions,
        "checkouts": items,
        "reclaimable_bytes": sum(i["size_bytes"] for i in items if i["removable"]),
    }


def _remove(s, item):
    path = Path(item["checkout"])
    if item["kind"] == "git":
        root = Path(s.project(item["project"])["root"])
        worktrees._git(root, "worktree", "remove", "--", str(path))
    else:
        fd = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            shutil.rmtree(path.name, dir_fd=fd)
        finally:
            os.close(fd)
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise ValueError("Salinan masih ada.")


def handle(s, a):
    if not a.apply:
        need(not a.id and a.confirm is None, "Gunakan --id dan --confirm hanya bersama --apply.")
        return preview(s)
    need(a.id and a.confirm, "Pilih --id dan salin digest dari ork cleanup --preview ke --confirm.")
    need(len(a.id) == len(set(a.id)), "Cantumkan setiap --id satu kali.")
    stale = "Pratinjau berubah. Jalankan ork cleanup --preview dan periksa ulang pilihan."
    plan = preview(s)
    need(a.confirm == plan["digest"], stale)
    items = {i["id"]: i for i in plan["checkouts"]}
    for tid in a.id:
        need(tid in items, "Pilih ID tugas dari checkouts pada ork cleanup --preview.")
        need(items[tid]["removable"], f"{tid} dilindungi. {items[tid]['reason']}")
    with s.tx():
        for tid in a.id:
            s.event(tid, "cleanup_requested", a.confirm)

    removed = []
    total = 0
    for tid in a.id:
        error = None
        failure = "Periksa folder kerja dan izin akses."
        with s.tx():
            item = items[tid]
            try:
                _, current = _inventory(s, only=tid)
                if current != [item]:
                    failure = "Salinan atau status tugas berubah."
                    raise ValueError(failure)
                _remove(s, item)
            except (OSError, ValueError) as exc:
                error = exc
                s.event(tid, "cleanup_failed", f"{a.confirm} · {failure}")
            else:
                s.event(tid, "cleanup_removed", f"{a.confirm} · {item['size_bytes']} byte")
                removed.append(tid)
                total += item["size_bytes"]
        if error:
            previous = ", ".join(removed) or "tidak ada"
            raise ValueError(
                f"Pembersihan berhenti pada {tid}. ID yang sudah dihapus {previous}. "
                f"{failure} Jalankan ork cleanup --preview lagi."
            ) from error
    return {"mode": "apply", "digest": a.confirm, "removed": removed, "removed_bytes": total}
