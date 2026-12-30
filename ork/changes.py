"""Review a write grant and publish one explicitly selected snapshot."""

import ctypes
import difflib
import errno
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path

from . import conflicts, folders, jobs, worktrees
from .store import _plain_root, encode, need, slug


def add_commands(commands):
    parser = commands.add_parser("diff", allow_abbrev=False, help="Tinjau perubahan satu tugas")
    parser.add_argument("id", help="ID tugas tulis")
    parser.add_argument("--json", action="store_true", help="Keluaran JSON (bawaan)")
    parser.add_argument(
        "--group",
        action="store_true",
        help="Tinjau dan terapkan bersama tugas satu permintaan pada proyek ini",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--preview", action="store_true", help="Lihat perubahan saja (bawaan)")
    action.add_argument(
        "--apply", "--accept", metavar="FINGERPRINT", help="Terapkan pratinjau ini ke sumber"
    )
    action.add_argument(
        "--rollback",
        action="store_true",
        help="Tinjau operasi terputus atau pemulihan semua file yang diterapkan bersama",
    )
    action.add_argument("--restore", metavar="FINGERPRINT", help="Konfirmasi pemulihan")
    action.add_argument("--reject", metavar="FINGERPRINT", help="Tolak tanpa mengubah sumber")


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


def _git_source(root, checkout, base, violations):
    git = worktrees._git
    need(worktrees._head(root)[0] == base, "HEAD sumber berubah. Buat tugas dari basis terbaru.")
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    need(git(root, *common) == git(checkout, *common), "Periksa kembali asal worktree Git.")
    if worktrees._changes(root):
        violations.append("Repo sumber memiliki perubahan lokal. Simpan pekerjaanmu lebih dulu.")
    for entry in git(checkout, "ls-files", "-v", "-z").split(b"\0"):
        if entry and not entry.startswith(b"H "):
            violations.append(f"Periksa status indeks worktree untuk {os.fsdecode(entry[2:])}.")
    entries = {}
    for row in git(root, "ls-tree", "-r", "-z", base).split(b"\0"):
        if row:
            header, raw_name = row.split(b"\t", 1)
            mode, _, oid = header.split()
            entries[os.fsdecode(raw_name)] = (mode, oid.decode())
    return entries


def _git_edit(root, entries, edit):
    name, before, after = edit.path, edit.before, edit.after
    need(
        not any(str(p) in entries for p in Path(name).parents), "Periksa submodul Git di jalur ini."
    )
    if name not in entries:
        need(before is None, "File lokal sudah ada, termasuk file yang diabaikan Git.")
        return edit
    mode, oid = entries[name]
    need(
        before is not None
        and mode in (b"100644", b"100755")
        and bool(before.mode & 0o100) == (mode == b"100755")
        and before.data == worktrees._git(root, "cat-file", "blob", oid),
        "File sumber berbeda dari isi basis Git. Periksa perubahan lokal dan filter Git.",
    )
    if after:
        # A Git checkout can have a different umask. Preserve local access permissions.
        permissions = before.mode
        if (after.mode ^ before.mode) & 0o100:
            permissions = (before.mode & ~0o111) | (after.mode & (before.mode >> 2) & 0o111)
        edit = _Edit(name, before, _File(permissions, after.data))
    return edit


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


def _integration(s, task, payload, view):
    group = jobs.write_group(s, task["request_id"])
    if len(group) < 2:
        approval = s.one(
            "SELECT value FROM metadata WHERE key=?", "reviewed:" + task["id"], optional=True
        )
        need(
            approval and approval["value"] == view["result_sha256"],
            "Isi salinan tidak dapat dicocokkan dengan review akhir. Periksa versi yang disetujui.",
        )
        return None
    need(all(t["state"] == "done" for t in group), "Tunggu review akhir semua tugas tulis terkait.")
    row = s.one(
        "SELECT digest FROM integrations WHERE request_id=?", task["request_id"], optional=True
    )
    need(row, "Bukti tes gabungan tidak ditemukan. Periksa permintaan ini.")
    view["integration_digest"] = row["digest"]
    key = "diff-group:" + row["digest"]
    saved = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
    stale = "Hasil berbeda dari tes gabungan. Pulihkan salinan yang sudah diuji."
    if saved:
        pins = json.loads(saved["value"])
        need(set(pins) == {t["id"] for t in group}, stale)
        need(pins[task["id"]] == view["result_sha256"], stale)
        return None
    # Once a folder is applied, its source no longer matches the integration base.
    digest = hashlib.sha256()
    pins = {}
    for member in group:
        part = payload if member["id"] == task["id"] else jobs._write_result(s, member)[1]
        digest.update(part)
        pins[member["id"]] = hashlib.sha256(part).hexdigest()
    need(digest.hexdigest() == row["digest"], stale)
    return key, encode(pins)


def _inspect(s, task, grant, project, view):
    root = folders._directory(Path(project["root"]))
    checkout = folders._directory(Path(grant["checkout"]), outside=root)
    need(checkout == s.home / "checkouts" / task["id"], "Periksa lokasi salinan tugas.")
    base, paths = grant["base_sha"], json.loads(grant["paths"])
    problems = view["violations"]
    if project["kind"] == "folder":
        _plain_root(root)
    check = jobs.checkout_changes(s, task, checkout, base, paths)
    entries = None
    if project["kind"] == "git":
        entries = _git_source(root, checkout, base, problems)
    invalid = set(check.get("violations", []))
    if "HEAD changed or attached" in invalid:
        problems.append("Periksa HEAD worktree. Gunakan basis asli dalam keadaan detached.")
    elif not check["ok"]:
        problems.append("Periksa cakupan, jenis file, direktori dan basis salinan.")
    edits = []
    for name in check["changed_files"]:
        try:
            need(name in paths, "File di luar cakupan tugas.")
            need(name not in invalid, "Jalur atau indeks Git tidak aman.")
            edit = _Edit(name, _file(root, name), _file(checkout, name))
            if entries is not None:
                edit = _git_edit(root, entries, edit)
            need(edit.before != edit.after, "Isi akhir sama dengan sumber. Periksa indeks Git.")
            item = _describe(edit)
            edits.append(edit)
        except (OSError, ValueError) as exc:
            item = {"path": name, "status": "blocked", "diff": "", "violations": [str(exc)]}
            problems.append(f"{name} · {exc}")
        view["files"].append(item)
    return edits


def _preview(s, tid):
    task = s.task(tid)
    need(task["mode"] == "write", "Pilih tugas tulis untuk melihat diff.")
    saved = s.one("SELECT value FROM metadata WHERE key=?", "diff:" + tid, optional=True)
    if saved:
        return json.loads(saved["value"]), None, [], None
    grant = s.one("SELECT * FROM grants WHERE task_id=?", tid, optional=True)
    need(grant, "Tugas belum memiliki izin file. Tunggu salinan kerja siap.")
    project = s.project(task["project"])
    need(project["kind"] in ("git", "folder"), "Jenis proyek tidak dikenal.")
    view = {
        "task_id": tid,
        "project": task["project"],
        "kind": project["kind"],
        "base_sha": grant["base_sha"],
        "revision": task["revision"],
        "state": task["state"],
        "report_id": None,
        "decision": None,
        "files": [],
        "violations": [],
    }
    edits = []
    pins = None
    try:
        edits = _inspect(s, task, grant, project, view)
        from . import verify

        if task["state"] in ("review", "done"):
            view["violations"].extend(verify.summary(s, task)["blockers"])
        if task["state"] == "done" and not view["violations"]:
            result, payload = jobs._write_result(s, task)
            view["report_id"] = result["report_id"]
            view["result_sha256"] = hashlib.sha256(payload).hexdigest()
            need(sorted(result["changed_files"]) == [e.path for e in edits], "Daftar file berubah.")
            pins = _integration(s, task, payload, view)
    except (ValueError, OSError) as exc:
        view["violations"].append(f"Periksa sumber dan salinan tugas. {exc}")
    view["can_reject"] = task["state"] == "done" and not view["violations"]
    view["can_apply"] = view["can_reject"] and bool(edits)
    binding = [s.instance, project, grant, task["attempt_id"], view]
    view["fingerprint"] = hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
    return view, Path(project["root"]), edits, pins


def _selection(s, tid, together):
    view, root, edits, pins = _preview(s, tid)
    parts = [view]
    if view["decision"] or view["state"] != "done":
        return view, root, edits, pins, parts
    others = s.rows(
        """SELECT id FROM tasks WHERE request_id=(SELECT request_id FROM tasks WHERE id=?)
           AND project=? AND id!=? AND mode='write' AND state!='cancelled'
           AND NOT EXISTS (SELECT 1 FROM metadata WHERE key='diff:' || tasks.id)
           ORDER BY id""",
        tid,
        view["project"],
        tid,
    )
    if not others:
        return view, root, edits, pins, parts
    if not together:
        view.update(related_ids=[row["id"] for row in others], can_apply=False)
        return view, root, edits, pins, parts
    problems = list(view["violations"])
    for row in others:
        part, source, more, proof = _preview(s, row["id"])
        if (source, part["base_sha"], proof) != (root, view["base_sha"], pins) or not part[
            "can_reject"
        ]:
            problems.append(f"{row['id']} belum siap atau basis dan bukti tesnya berbeda.")
        problems.extend(part["violations"])
        parts.append(part)
        edits.extend(more)
    if any(conflicts.overlaps([("diff", root, [edit.path for edit in edits])])):
        problems.append(
            "Jalur perubahan bertumpang tindih. Pisahkan cakupan atau tolak salah satu hasil."
        )
    fingerprint = hashlib.sha256(
        encode([(p["task_id"], p["fingerprint"]) for p in parts]).encode()
    ).hexdigest()
    combined = dict(
        view,
        task_ids=[p["task_id"] for p in parts],
        files=[dict(f, task_id=p["task_id"]) for p in parts for f in p["files"]],
        violations=problems,
        can_reject=False,
        can_apply=bool(edits) and not problems,
        fingerprint=fingerprint,
    )
    return combined, root, edits, pins, parts


def _directory(stack, path, parent=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _rename_directory(backup_fd, parent, part):
    """Publish one empty directory. Plain rename could replace an existing directory."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename, flags = getattr(libc, "renameatx_np", None), 4  # RENAME_EXCL
    elif sys.platform == "linux":
        rename, flags = getattr(libc, "renameat2", None), 1  # RENAME_NOREPLACE
    else:
        rename = None
    need(rename is not None, "Sistem tidak mendukung pemasangan direktori secara eksklusif.")
    if rename(backup_fd, b"pending.dir", parent, os.fsencode(part), flags):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), part)


def _create_directory(handles, backup_fd, parent, name, created, journal):
    # Record the identity before the directory can become visible in the source.
    os.mkdir("pending.dir", dir_fd=backup_fd)
    child = _directory(handles, "pending.dir", backup_fd)
    info = os.fstat(child)
    created.append((name, info.st_dev, info.st_ino))
    if journal:
        fd = os.open("created.tmp", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=backup_fd)
        with os.fdopen(fd, "wb") as stream:
            stream.write(encode(created).encode())
            stream.flush()
            os.fsync(fd)
        os.replace("created.tmp", "created.json", src_dir_fd=backup_fd, dst_dir_fd=backup_fd)
        os.fsync(backup_fd)
    part = name.rsplit("/", 1)[-1]
    need(not os.listdir(child), "Direktori persiapan berubah.")
    _rename_directory(backup_fd, parent, part)
    need(
        os.path.samestat(info, os.stat(part, dir_fd=parent, follow_symlinks=False)),
        "Direktori berubah saat penerapan.",
    )
    return child


def _remove_installed(parent, leaf, staged, expected):
    need(
        os.path.samestat(staged.stat(), os.stat(leaf, dir_fd=parent, follow_symlinks=False))
        and _read(leaf, parent=parent, links=2) == expected,
        "File berubah saat pemulihan.",
    )
    os.unlink(leaf, dir_fd=parent)


@contextmanager
def _publish(root, edits, view, backup):
    # Group verification can take time. Check the source again just before the first write.
    folders._directory(root)
    if view.get("rollback"):
        if view["kind"] == "git":
            _check_head(root, view["base_sha"])
        else:
            _plain_root(root)
    elif view["kind"] == "git":
        need(
            worktrees._head(root)[0] == view["base_sha"] and not worktrees._changes(root),
            "Repo sumber berubah saat pemeriksaan. Periksa perubahan lokal dan muat ulang diff.",
        )
    else:
        _plain_root(root)
        folders._source(root, view["base_sha"], [edit.path for edit in edits])
    with publish_files(root, edits, backup=backup) as publication:
        yield publication


@contextmanager
def publish_files(root, edits, *, backup=None):
    """Publish validated relative edits, undoing them on failure inside the context."""
    journal = backup is not None
    if not journal:
        backup = Path(tempfile.mkdtemp(prefix=".ork-diff-", dir=root))
    else:
        backup.mkdir(mode=0o700)
    with ExitStack() as handles:
        undo = ExitStack()
        created = []
        try:
            source = _directory(handles, root)
            backup_fd = _directory(handles, backup)
            folders_open = {}
            (backup / "paths.json").write_text(encode([e.path for e in edits]))
            for index, edit in enumerate(edits):
                if edit.after:
                    staged = backup / f"{index}.new"
                    with staged.open("xb") as stream:
                        stream.write(edit.after.data)
                    staged.chmod(edit.after.mode)
            for index, edit in enumerate(edits):
                if edit.after:
                    need(_read(backup / f"{index}.new") == edit.after, "File persiapan berubah.")
            # This exclusive link also marks the end of preparation in version 2 journals.
            os.link(backup / "paths.json", backup / "probe")
            for index, edit in enumerate(edits):
                parent = source
                *parents, leaf = edit.path.split("/")
                for depth, part in enumerate(parents, 1):
                    key = (parent, part)
                    if key in folders_open:
                        parent = folders_open[key]
                        continue
                    try:
                        parent = _directory(handles, part, parent)
                    except FileNotFoundError:
                        parent = _create_directory(
                            handles, backup_fd, parent, "/".join(parents[:depth]), created, journal
                        )
                    folders_open[key] = parent
                need(
                    _read(leaf, parent=parent) == edit.before,
                    f"{edit.path} berubah. Periksa pekerjaan lokal.",
                )
                if edit.before:
                    saved = backup / f"{index}.old"
                    os.replace(leaf, saved, src_dir_fd=parent)
                    undo.callback(os.link, saved, leaf, dst_dir_fd=parent, follow_symlinks=False)
                if edit.after:
                    # Exclusive creation protects a local file that appeared since inspection.
                    staged = backup / f"{index}.new"
                    os.link(staged, leaf, dst_dir_fd=parent, follow_symlinks=False)
                    undo.callback(_remove_installed, parent, leaf, staged, edit.after)

            def validate():
                for index, edit in enumerate(edits):
                    if journal and edit.after:
                        need(
                            _file(root, edit.path, links=2) == edit.after
                            and os.path.samestat(
                                (root / edit.path).lstat(), (backup / f"{index}.new").lstat()
                            ),
                            "File yang dipasang berubah.",
                        )
                    if edit.before:
                        need(
                            _read(backup / f"{index}.old") == edit.before,
                            f"{edit.path} berubah saat penerapan. Periksa perubahan lokal.",
                        )

            validate()
            yield created, validate
        except BaseException:
            try:
                undo.close()
                _remove_empty(root, created, strict=True)
                need(not os.path.lexists(backup / "created.tmp"), "Periksa jurnal sementara.")
                slot = backup / "pending.dir"
                if os.path.lexists(slot):
                    info = slot.lstat()
                    need(
                        created and created[-1][1:] == (info.st_dev, info.st_ino),
                        "Direktori persiapan berubah.",
                    )
                    slot.rmdir()
            except (OSError, ValueError) as exc:
                raise ValueError(
                    f"Pemulihan belum lengkap. Periksa sumber dan cadangan {backup}."
                ) from exc
            shutil.rmtree(backup)
            raise
        try:
            validate()
            shutil.rmtree(backup)
        except (ValueError, OSError) as exc:
            raise ValueError(f"Hasil sudah diterapkan. Periksa sisa cadangan di {backup}.") from exc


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


def _checkpoint(s, token, edits):
    for edit in edits:
        before, after = edit.before, edit.after
        s.sql(
            "INSERT INTO checkpoints VALUES(?,?,?,?,?,?)",
            (
                token,
                edit.path,
                before.data if before else None,
                before.mode if before else None,
                after.digest() if after else None,
                after.mode if after else None,
            ),
        )


def _rollback(s, tid, expected, backup=None):
    with ExitStack() as writes, s.tx() if backup else nullcontext():
        row = s.one("SELECT value FROM metadata WHERE key=?", "diff:" + tid, optional=True)
        receipt = json.loads(row["value"]) if row else {}
        token = receipt.get("checkpoint")
        need(token and receipt["decision"] == "applied", "Tidak ada titik pemulihan aktif.")
        project = s.project(receipt["project"])
        root = folders._directory(Path(project["root"]))
        members = receipt["task_ids"]
        problems = []
        edits = []
        try:
            if project["kind"] == "git":
                _check_head(root, receipt["base_sha"])
            else:
                _plain_root(root)
        except ValueError as exc:
            problems.append(str(exc))
        rows = s.rows("SELECT * FROM checkpoints WHERE token=? ORDER BY path", token)
        need(rows and len(rows) == receipt["checkpoint_files"], "Titik pemulihan tidak lengkap.")
        for saved in rows:
            path = saved["path"]
            try:
                current = _file(root, path)
            except (OSError, ValueError) as exc:
                problems.append(f"{path} · {exc}")
                continue
            if (current.digest() if current else None, current.mode if current else None) != (
                saved["after_hash"],
                saved["after_mode"],
            ):
                problems.append(f"{path} berubah setelah penerapan. Simpan suntingan terbaru.")
            prior = _File(saved["mode"], saved["content"]) if saved["content"] is not None else None
            edits.append(_Edit(path, current, prior))
        files = [_describe(e) for e in edits]
        fingerprint = hashlib.sha256(
            encode([s.instance, token, members, files]).encode()
        ).hexdigest()
        view = {
            "task_id": tid,
            "task_ids": members,
            "project": project["alias"],
            "files": files,
            "rollback": True,
            "violations": problems,
            "can_restore": not problems,
            "fingerprint": fingerprint,
            "kind": project["kind"],
            "base_sha": receipt["base_sha"],
        }
        if expected is None:
            return view
        need(not problems, " ".join(problems))
        need(expected == fingerprint, "Pratinjau pemulihan usang. Periksa kembali.")
        if backup is None:
            return view, root, edits
        _, validate = writes.enter_context(_publish(root, edits, view, backup))
        for member in members:
            key = "diff:" + member
            data = json.loads(s.one("SELECT value FROM metadata WHERE key=?", key)["value"])
            need(
                data["checkpoint"] == token and data["decision"] == "applied",
                "Keputusan berubah.",
            )
            data["decision"] = "restored"
            s.sql("UPDATE metadata SET value=? WHERE key=?", (encode(data), key))
            s.event(member, "diff_restored", f"Dipulihkan · {token}")
        s.sql("DELETE FROM checkpoints WHERE token=?", (token,))
        validate()
    _remove_empty(root, receipt["created_directories"])
    return {"task_id": tid, "task_ids": members, "decision": "restored"}


def _check_head(root, base):
    need(
        worktrees._head(root)[0] == base
        and not worktrees._git(root, "diff", "--cached", "--name-only", "-z", base),
        "HEAD atau indeks Git berubah. Periksa pekerjaan terbaru.",
    )


def handle(s, a):
    from . import diff_recovery

    if a.apply is None and a.reject is None and not a.rollback and a.restore is None:
        tid = slug(a.id)
        return diff_recovery.pending_view(s, tid) or _selection(s, tid, a.group)[0]
    return diff_recovery.run(s, a)


def _decide(s, a, backup=None):
    tid = slug(a.id)
    if a.rollback or a.restore is not None:
        need(not a.group, "Pemulihan sudah mencakup semua tugas yang diterapkan bersama.")
        return _rollback(s, tid, a.restore, backup)
    apply = a.apply is not None
    expected = a.apply if apply else a.reject
    try:
        with ExitStack() as changes, s.tx() if backup or not apply else nullcontext():
            view, root, edits, pins, parts = _selection(s, tid, a.group)
            need(view["decision"] is None, "Keputusan tugas ini sudah tercatat.")
            need(
                view["fingerprint"] == expected,
                "Pratinjau usang. Muat ulang diff dan periksa lagi.",
            )
            need(view["state"] == "done", "Tunggu review akhir hingga tugas selesai.")
            need(not view["violations"], " ".join(view["violations"]))
            if apply:
                need(edits, "Tidak ada perubahan untuk diterapkan.")
                need(
                    view["can_apply"], "Gunakan --group untuk meninjau semua hasil pada proyek ini."
                )
                if backup is None:
                    return view, root, edits
                created, validate = changes.enter_context(_publish(root, edits, view, backup))
                if pins:
                    s.sql("INSERT INTO metadata(key,value) VALUES(?,?)", pins)
            else:
                need(view["can_reject"], "Tolak hasil per tugas tanpa --group.")
            decision = "applied" if apply else "rejected"
            verb = "Diterapkan" if apply else "Ditolak"

            def receipt(data):
                return dict(
                    data,
                    decision=decision,
                    checkpoint=expected if apply else None,
                    created_directories=created if apply else [],
                    checkpoint_files=len(edits) if apply else 0,
                    task_ids=[p["task_id"] for p in parts],
                    can_apply=False,
                    can_reject=False,
                    fingerprint=expected,
                    paths=[file["path"] for file in data["files"]],
                    files=[],
                )

            for part in parts:
                result = receipt(part)
                member = part["task_id"]
                s.sql(
                    "INSERT INTO metadata(key,value) VALUES(?,?)",
                    ("diff:" + member, encode(result)),
                )
                s.event(
                    member, "diff_" + decision, f"{verb} · {len(result['paths'])} file · {expected}"
                )
            if apply:
                validate()
            return receipt(view)
    except OSError as exc:
        raise ValueError(
            f"Gagal menerapkan perubahan. Periksa sumber dan izin file. {exc}"
        ) from exc
