import json
from pathlib import Path
from unicodedata import normalize


def overlaps(scopes):
    owners = {}
    for label, root, paths in scopes:
        for path in paths:
            key = Path(normalize("NFC", str(Path(root) / path)).casefold())
            owners.setdefault(key, []).append((label, path))
    for key, entries in owners.items():
        for index, (label, path) in enumerate(entries):
            others = entries[:index] + [pair for p in key.parents for pair in owners.get(p, ())]
            for other, name in others:
                yield label, other, f"Konflik file · {other} ({name}) dan {label} ({path})"


def registered(s, *, queued=False, request=None):
    rows = s.rows(
        """SELECT t.id,p.root,g.paths FROM tasks t
        JOIN projects p ON p.alias=t.project JOIN grants g ON g.task_id=t.id
        WHERE t.state IN ('starting','running','needs_decision')
        OR (t.state='review' AND (
            EXISTS(SELECT 1 FROM code_review_rounds cr
                   WHERE cr.task_id=t.id AND cr.review_report_id IS NULL)
            OR (t.request_id=? AND EXISTS(
                SELECT 1 FROM reports r WHERE r.attempt_id=t.attempt_id
                  AND json_extract(r.body,'$.outcome')='PASS'
                  AND NOT EXISTS(SELECT 1 FROM json_each(r.body,'$.checks') c
                                 WHERE json_extract(c.value,'$.result')!='PASS')
            ))))
        OR (? AND t.state IN ('queued','review','blocked')) ORDER BY t.rowid""",
        request,
        queued,
    )
    return [(r["id"], r["root"], json.loads(r["paths"])) for r in rows]


def check(s, scopes, request=None):
    labels = {label for label, _, _ in scopes}
    return [
        msg
        for a, b, msg in overlaps(registered(s, request=request) + scopes)
        if a in labels or b in labels
    ]
