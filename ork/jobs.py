import hashlib
import json
from collections import deque
from pathlib import Path

from . import reviews
from .store import clean, encode, git, need, now, slug, uid


def _validate_evidence(root, evidence, *, review=None):
    for item in evidence:
        rel = Path(item["path"])
        path = root / rel
        if review and not path.exists() and item["path"] in review["changed_files"]:
            reviews.validate_deleted_line(review, item)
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


class Agent:
    def __init__(self, s, sid):
        self.s = s
        self.sid = sid

    def context(self, *states):
        a = self.s.binding(self.sid)
        t = self.s.task(a["task_id"])
        need(
            t["attempt_id"] == self.sid and (not states or t["state"] in states),
            "Percobaan atau status tidak cocok",
        )
        return a, t

    def assignment(self):
        from . import catalog, verify
        from .handoff import assignment as handoff_assignment
        from .memory import approved
        from .messages import peers
        from .profiles import assigned

        a, t = self.context()
        grant = self.s.one("SELECT paths FROM grants WHERE task_id=?", t["id"], optional=True)
        return {
            "task_id": t["id"],
            "request_id": t["request_id"],
            "peers": peers(self.s, t),
            "profile": assigned(self.s, t["id"]),
            "project_tools": catalog.assignment(self.s, t),
            "verification": verify.assignment(self.s, t),
            "project_memory": approved(self.s, t["project"]),
            "attempt_id": a["id"],
            "project": t["project"],
            "display_name": a["display_name"],
            "job": t["job"],
            "kind": self.s.project(t["project"])["kind"],
            "mode": t["mode"],
            "base_sha": a["base_sha"],
            "revision": a["brief_rev"],
            "brief": a["brief"],
            "state": t["state"],
            "paths": json.loads(grant["paths"]) if grant else [],
            "dependency_results": dependency_results(self.s, t),
            **reviews.assignment(self.s, t),
            **handoff_assignment(self.s, self.sid),
        }

    def ack(self, revision):
        with self.s.tx():
            a, t = self.context("starting", "needs_decision", "running")
            need(revision == a["brief_rev"], "Revisi tidak cocok")
            if a["ack"] != revision:
                self.s.sql("UPDATE sessions SET ack=? WHERE id=?", (revision, self.sid))
                self.s.sql(
                    """UPDATE deliveries SET state='acked' WHERE target=?
                    AND NOT EXISTS (SELECT 1 FROM messages m WHERE m.event_id=deliveries.event_id)""",
                    (self.sid,),
                )
                if t["state"] == "running":
                    from .steering import announce_receipts

                    # A steering ACK keeps the worker's current phase and progress intact.
                    announce_receipts(self.s, self.sid)
                else:
                    self.s.change(t["id"], "running", "Worker menerima tugas")
        return {"ack": revision}

    def progress(self, phase, summary, files=None, checks=None):
        files = [] if files is None else files
        checks = [] if checks is None else checks
        for items in (files, checks):
            need(
                isinstance(items, list) and len(items) <= 30,
                "Gunakan daftar berisi maksimal 30 entri.",
            )
            for item in items:
                clean(item, 500)
        for path in files:
            need(
                not Path(path).is_absolute() and ".." not in Path(path).parts,
                "Gunakan path relatif proyek.",
            )
        with self.s.tx():
            _, t = self.context("running")
            self.s.sql("UPDATE tasks SET phase=? WHERE id=?", (clean(phase, 64), t["id"]))
            self.s.change(
                t["id"],
                "running",
                clean(summary, 500),
                detail={"phase": phase, "files": files, "checks": checks},
            )
        return {"ok": True}

    def request_decision(self, question, options, recommendation):
        need(isinstance(options, list) and 2 <= len(options) <= 6, "Gunakan 2 sampai 6 opsi")
        opts = [{"id": str(i), "label": clean(label, 160)} for i, label in enumerate(options, 1)]
        with self.s.tx():
            a, t = self.context("running", "needs_decision")
            need(
                a["ack"] == a["brief_rev"], "Baca assignment dan ack revisi terbaru terlebih dulu."
            )
            d = self.s.one(
                "SELECT * FROM decisions WHERE attempt_id=? AND status='open'",
                self.sid,
                optional=True,
            )
            if d:
                need(
                    d["question"] == question and d["options"] == encode(opts),
                    "Jawab keputusan sebelumnya",
                )
                return d
            did = uid("d")
            self.s.sql(
                "INSERT INTO decisions(id,attempt_id,task_id,question,options,recommendation) VALUES(?,?,?,?,?,?)",
                (
                    did,
                    self.sid,
                    t["id"],
                    clean(question, 500),
                    encode(opts),
                    clean(recommendation, 300),
                ),
            )
            self.s.change(t["id"], "needs_decision", question, "lead")
        return {"id": did, "status": "open"}

    def submit_report(
        self, report_id, outcome, summary, base_sha, evidence, checks, gaps, changed_files
    ):
        slug(report_id)
        report = {
            "report_id": report_id,
            "outcome": outcome,
            "summary": clean(summary, 50000),
            "base_sha": base_sha,
            "evidence": evidence,
            "checks": checks,
            "gaps": gaps,
            "changed_files": changed_files,
        }
        need(outcome in ("PASS", "ISSUES", "BLOCKED"), "Hasil salah")
        need(
            all(isinstance(x, list) for x in (evidence, checks, gaps, changed_files)),
            "Daftar laporan tidak lengkap",
        )
        for item in evidence:
            need(
                isinstance(item, dict) and isinstance(item.get("line"), int) and item["line"] > 0,
                "Bukti perlu nomor baris",
            )
            clean(item.get("path"), 500)
            clean(item.get("finding"), 4000)
        for test in checks:
            need(
                isinstance(test, dict) and test.get("result") in ("PASS", "FAIL", "SKIP"),
                "Hasil cek tidak valid",
            )
            clean(test.get("name"), 500)
        for text in gaps + changed_files:
            clean(text, 2000)
        body = clean(encode(report), 128000)
        with self.s.tx():
            a, t = self.context()
            old = self.s.one(
                "SELECT attempt_id,body FROM reports WHERE attempt_id=? OR id=?",
                self.sid,
                report_id,
                optional=True,
            )
            if old:
                need(old["attempt_id"] == self.sid, "ID laporan sudah dipakai. Gunakan ID baru.")
                need(old["body"] == body, "Laporan sudah diserahkan")
                return {"recorded": report_id}
            need(
                t["state"] == "running"
                and a["ack"] == a["brief_rev"]
                and a["base_sha"] == base_sha,
                "ACK atau SHA tidak cocok",
            )
            if outcome == "PASS":
                from . import verify

                verify.require(self.s, t)
                if t["mode"] == "write":
                    from .folders import snapshot

                    self.s.sql(
                        "INSERT INTO metadata VALUES(?,?)",
                        ("submitted:" + report_id, snapshot(Path(a["root"]))),
                    )
            if outcome != "BLOCKED":
                need(
                    evidence
                    or any(
                        c["result"] == "PASS" or (outcome == "ISSUES" and c["result"] == "FAIL")
                        for c in checks
                    ),
                    "Sertakan bukti file atau hasil pemeriksaan yang lulus.",
                )
                review = reviews.target(self.s, t) if outcome == "ISSUES" and evidence else None
                _validate_evidence(Path(a["root"]), evidence, review=review)
            self.s.sql("INSERT INTO reports VALUES(?,?,?)", (report_id, self.sid, body))
            detail = {
                "files": changed_files,
                "checks": [f"{c['name']} · {c['result']}" for c in checks],
            }
            if reviews.finish(self.s, t, report, detail):
                return {"recorded": report_id}
            self.s.change(
                t["id"],
                "blocked" if outcome == "BLOCKED" else "review",
                summary[:600],
                "lead",
                detail=detail,
            )
            queued = reviews.enqueue(self.s, t, report)
        if queued:
            from .scheduler import drain

            drain(self.s)
        return {"recorded": report_id}


def checkout_changes(s, task, root, base, paths):
    project = s.project(task["project"])
    if project["kind"] == "folder":
        from .folders import verify_changes

        return verify_changes(Path(project["root"]), root, base, paths)
    from .worktrees import verify_changes

    return verify_changes(root, base, paths)


def _write_result(s, task, report_id=None):
    from . import verify

    result, payload = _write_snapshot(s, task, report_id)
    verify.require(s, task)
    reviews.require_pass(s, task, result, payload)
    return result, payload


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
        "Tes worker belum lulus",
    )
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


def _dependency_chain(s, task):
    """Validate upstream states, including a cancellation after an intermediate review."""
    direct = json.loads(task["depends"])
    pending = deque(direct)
    seen = set()
    reviewed = []
    while pending:
        tid = pending.popleft()
        if tid in seen:
            continue
        seen.add(tid)
        dep = s.task(tid)
        if dep["request_id"] != task["request_id"]:
            need(dep["state"] == "done", "Tunggu dependensi")
            continue
        pinned = dep["mode"] == "write" and s.one(
            "SELECT 1 FROM dependency_reviews WHERE task_id=?", tid, optional=True
        )
        need(dep["state"] == "done" or (dep["state"] == "review" and pinned), "Tunggu dependensi")
        if pinned:
            reviewed.append((dep, tid in direct))
        pending.extend(json.loads(dep["depends"]))
    return reviewed


def dependency_results(s, task):
    from . import verify

    early = verify.reference(s, task)
    if early:
        return [early]
    if task["state"] == "queued":
        reviews.target(s, task)
    results = []
    for dep, direct in _dependency_chain(s, task):
        result, _ = _write_result(s, dep)
        if direct:
            results.append(result)
    return results


def review_dependency(s, task_id, report_id, verdict):
    """Pin the verified output for downstream work without completing final review."""
    from .scheduler import drain

    slug(report_id)
    verdict = clean(verdict, 1000)
    with s.tx():
        task = s.task(task_id)
        need(task["mode"] == "write" and task["state"] == "review", "Laporan tulis belum siap")
        dependency_results(s, task)
        _, payload = _write_result(s, task, report_id)
        previous = s.one(
            "SELECT report_id,verdict FROM dependency_reviews WHERE task_id=?",
            task_id,
            optional=True,
        )
        decision = {"report_id": report_id, "verdict": verdict}
        if previous:
            need(previous == decision, "Review dependensi sudah tercatat dengan catatan berbeda")
        else:
            # Independent writes also need a way to free a slot before the combined
            # check. Only direct dependents receive a reference to this checkout.
            waiting = s.rows(
                "SELECT mode,depends FROM tasks WHERE request_id=? AND state='queued'",
                task["request_id"],
            )
            need(
                any(
                    row["mode"] == "write" or task_id in json.loads(row["depends"])
                    for row in waiting
                ),
                "Tidak ada tugas tulis atau tugas terkait yang menunggu dalam permintaan ini",
            )
            s.sql(
                "INSERT INTO dependency_reviews(task_id,report_id,digest,verdict) VALUES(?,?,?,?)",
                (task_id, report_id, hashlib.sha256(payload).hexdigest(), verdict),
            )
            s.event(task_id, "dependency_review", verdict)
    drain(s)
    return {**task, "dependency_review": decision}


def _check_read(s, t, report_id):
    from .store import read_snapshot

    a = s.one("SELECT * FROM sessions WHERE id=?", t["attempt_id"])
    body = json.loads(
        s.one("SELECT body FROM reports WHERE id=? AND attempt_id=?", report_id, a["id"])["body"]
    )
    root = Path(a["root"])
    plain = s.project(t["project"])["kind"] == "folder"
    need(root.resolve() == root, "Folder kerja berubah")
    if not plain:
        need(git(root, "rev-parse", "HEAD") == a["base_sha"], "SHA berubah")
    need(body["evidence"] or any(c["result"] == "PASS" for c in body["checks"]), "Bukti kosong")
    need(
        body["outcome"] != "PASS" or all(c["result"] != "FAIL" for c in body["checks"]),
        "Tes gagal dalam laporan PASS",
    )
    _validate_evidence(root, body["evidence"])
    snapshot = s.one("SELECT digest FROM snapshots WHERE session_id=?", a["id"])
    current = s.project_base(t["project"]) if plain else read_snapshot(root)
    need(
        not body["changed_files"] and current == snapshot["digest"],
        "Checkout baca berubah selama pemeriksaan",
    )


def review(s, task_id, report_id, verdict):
    from .scheduler import drain

    slug(report_id)
    t = s.task(task_id)
    need(t["state"] == "review", "Laporan belum siap")
    if t["mode"] == "read":
        from . import verify

        verify.require(s, t)
        _check_read(s, t, report_id)
    with s.tx():
        need(s.task(task_id)["revision"] == t["revision"], "Revisi berubah")
        if t["mode"] == "write":
            group = write_group(s, t["request_id"])
            if len(group) > 1:
                entry = s.one(
                    "SELECT digest FROM integrations WHERE request_id=?",
                    t["request_id"],
                    optional=True,
                )
                need(
                    entry and entry["digest"] == group_digest(s, group, task_id, report_id),
                    "Tunggu konfirmasi tes gabungan dari pengguna",
                )
            else:
                dependency_results(s, t)
                _, payload = _write_result(s, t, report_id)
                s.sql(
                    "INSERT INTO metadata(key,value) VALUES(?,?)",
                    ("reviewed:" + task_id, hashlib.sha256(payload).hexdigest()),
                )
        else:
            dependency_results(s, t)
        s.change(task_id, "done", clean(verdict, 1000))
    drain(s)
    return s.task(task_id)


def answer(s, did, revision, option):
    with s.tx():
        d = s.one("SELECT * FROM decisions WHERE id=?", did)
        t = s.task(d["task_id"])
        need(
            t["attempt_id"] == d["attempt_id"] and t["state"] == "needs_decision",
            "Keputusan bukan untuk tugas aktif",
        )
        need(
            d["status"] == "open"
            and d["revision"] == revision
            and option in [x["id"] for x in json.loads(d["options"])],
            "Jawaban usang atau tidak valid",
        )
        s.sql(
            "UPDATE decisions SET answer=?,status='answered',revision=revision+1 WHERE id=?",
            (option, did),
        )
        s.event(t["id"], "answer", did, "lead")
    return {"answer": option, "id": did}


def follow_up(s, task_id, attempt_id, decision_id):
    with s.tx():
        a = s.binding(attempt_id)
        d = s.one(
            "SELECT * FROM decisions WHERE id=? AND attempt_id=? AND task_id=?",
            decision_id,
            attempt_id,
            task_id,
        )
        need(
            s.task(task_id)["attempt_id"] == attempt_id
            and d["status"] == "answered"
            and s.task(task_id)["state"] == "needs_decision",
            "Keputusan sudah dikirim atau belum dijawab",
        )
        selected = next(x["label"] for x in json.loads(d["options"]) if x["id"] == d["answer"])
        brief = a["brief"] + "\nKeputusan untuk " + d["question"] + " = " + selected
        s.sql("UPDATE sessions SET brief=?,brief_rev=brief_rev+1 WHERE id=?", (brief, attempt_id))
        s.sql("UPDATE decisions SET status='forwarded' WHERE id=?", (decision_id,))
        eid = s.event(task_id, "follow_up", decision_id, attempt_id)
    return {"event_id": eid, "revision": a["brief_rev"] + 1}


def write_group(s, request_id):
    return s.rows(
        "SELECT * FROM tasks WHERE request_id=? AND mode='write' AND state!='cancelled' ORDER BY id",
        request_id,
    )


def group_digest(s, group, task_id=None, report_id=None):
    hashvalue = hashlib.sha256()
    for task in group:
        need(task["state"] in ("review", "done"), "Tunggu semua laporan lintas repo")
        # All same-request write dependencies are already included in this group.
        _dependency_chain(s, task)
        _, payload = _write_result(s, task, report_id if task["id"] == task_id else None)
        hashvalue.update(payload)
    return hashvalue.hexdigest()


def confirm_integration(s, request_id, checks, revision=None, *, run_id=None):
    from .integration import latest, verify_sources

    need((checks is None) != (run_id is None), "Pilih bukti manual atau ID tes.")
    with s.tx():
        need(revision is None or s.revision() == revision, "Data berubah. Muat ulang panel.")
        group = write_group(s, request_id)
        need(len(group) > 1, "Diperlukan lebih dari satu tugas tulis")
        digest = group_digest(s, group)
        run = latest(s, request_id)
        need(not run or run["state"] != "RUNNING", "Tunggu tes yang sedang berjalan.")
        if run_id is not None:
            need(
                run and run["id"] == run_id and run["digest"] == digest and run["state"] == "PASS",
                "Periksa hasil tes terbaru. Hanya PASS untuk revisi ini yang dapat dikonfirmasi.",
            )
            verify_sources(s, run["tasks"])
            checks = f"Tes gabungan PASS · {run_id}"
        checks = clean(checks, 1500)
        old = s.one("SELECT digest FROM integrations WHERE request_id=?", request_id, optional=True)
        if not old or old["digest"] != digest:
            s.sql(
                "INSERT OR REPLACE INTO integrations VALUES (?,?,?,?)",
                (request_id, digest, checks, now()),
            )
            s.event(None, "integration", request_id + " · " + checks, "lead", request_id=request_id)
    return {"request_id": request_id, "digest": digest}
