"""Check a worker report against its source, paths and submitted files."""

import hashlib
import json
from pathlib import Path

from . import report_contracts
from .common import encode, need


def validate_deleted_line(review, item):
    from . import worktrees

    name = item["path"]
    root = Path(review["source"])
    if review["base_sha"].startswith("folder:"):
        worktrees._check_file(root, name)
        original = (root / name).read_bytes()
    else:
        original = worktrees._git(root, "cat-file", "blob", review["base_sha"] + ":" + name)
    need(
        1 <= item["line"] <= len(original.splitlines()),
        "Baris bukti tidak ditemukan pada basis file yang dihapus",
    )


def _validate_evidence(root, evidence, *, review=None):
    for item in evidence:
        rel = Path(item["path"])
        path = root / rel
        if review and not path.exists() and item["path"] in review["changed_files"]:
            validate_deleted_line(review, item)
            continue
        need(
            not rel.is_absolute()
            and ".." not in rel.parts
            and ".git" not in rel.parts
            and path.resolve() == path
            and path.is_file(),
            "Bukti harus file relatif di dalam proyek. Catat perintah Git di checks, "
            "gunakan evidence=[] untuk pemeriksaan tanpa file.",
        )
        with path.open("rb") as f:
            need(any(n == item["line"] for n, _ in enumerate(f, 1)), "Baris bukti tidak ditemukan")


def checkout_changes(s, task, root, base, paths):
    project = s.project(task["project"])
    if project["kind"] == "folder":
        from .folders import verify_changes

        return verify_changes(Path(project["root"]), root, base, paths)
    from .worktrees import verify_changes

    return verify_changes(root, base, paths)


def _write_snapshot(s, task, report_id=None):
    """Verify and serialize one output in the existing integration digest format."""
    row = s.one(
        """SELECT a.id,a.root,a.base_sha,r.id report_id,r.body,g.paths,d.digest
           FROM sessions a JOIN reports r ON r.attempt_id=a.id
           JOIN grants g ON g.task_id=a.task_id AND g.checkout=a.root AND g.base_sha=a.base_sha
           LEFT JOIN dependency_reviews d ON d.task_id=a.task_id
           WHERE a.id=? AND a.task_id=?""",
        task["attempt_id"],
        task["id"],
    )
    need(report_id is None or row["report_id"] == report_id, "Laporan tidak cocok")
    root = Path(row["root"])
    body = json.loads(row["body"])
    need(root.resolve() == root, "Folder kerja berubah")
    need(
        body["outcome"] == "PASS"
        and body["checks"]
        and all(c["result"] == "PASS" for c in body["checks"]),
        f"Tes worker belum lulus untuk {task['id']} (laporan {row['report_id']}). "
        "Periksa semua cek, termasuk SKIP.",
    )
    rules = report_contracts.policy(s, task["id"])
    if rules:
        # A worker launched before the update could omit the new mandatory fields.
        report_contracts.validate(rules, body)
        need(not body["gaps"], "Cek akhir belum lengkap.")
    diff = checkout_changes(s, task, root, row["base_sha"], json.loads(row["paths"]))
    need(
        diff["ok"] and sorted(diff["changed_files"]) == sorted(body["changed_files"]),
        "Diff tidak sesuai cakupan atau laporan",
    )
    from .folders import snapshot

    submitted = s.one(
        "SELECT value FROM metadata WHERE key=?", "submitted:" + row["report_id"], optional=True
    )
    need(
        not submitted or submitted["value"] == snapshot(root),
        "Isi salinan berubah sejak laporan. Tinjau ulang hasil.",
    )
    _validate_evidence(root, body["evidence"])
    parts = [encode([task["id"], row["id"], row["base_sha"], row["body"]])]
    for name in diff["changed_files"]:
        path = root / name
        contents = None
        if path.exists():
            with path.open("rb") as file:
                contents = [path.stat().st_mode, hashlib.file_digest(file, "sha256").hexdigest()]
        parts.append(encode([name, contents]))
    payload = "".join(parts).encode()
    if row["digest"] is not None:
        need(
            hashlib.sha256(payload).hexdigest() == row["digest"],
            "Hasil dependensi berubah. Pulihkan salinan yang sudah diperiksa.",
        )
    return {
        "task_id": task["id"],
        "project": task["project"],
        "report_id": row["report_id"],
        "checkout": row["root"],
        "base_sha": row["base_sha"],
        "changed_files": body["changed_files"],
        "read_only": True,
    }, payload
