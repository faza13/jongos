"""Measure token budgets across sessions, including unmeasured attempts."""

SCOPES = ("request", "project", "worker")


def usage(s):
    limits = {
        (r["scope"], r["key"]): {
            "scope": r["scope"],
            "key": r["key"],
            "limit": r["tokens"],
            "tokens": None,
            "sessions": 0,
            "unmeasured": 0,
        }
        for r in s.rows("SELECT * FROM token_budgets ORDER BY scope,key")
    }
    if not limits:
        return []
    for row in s.rows("""SELECT a.id worker,g.session_id missing,t.request_id request,t.project,
            a.display_name,sum(u.tokens) tokens
            FROM sessions a JOIN tasks t ON t.id=a.task_id
            LEFT JOIN usage_gaps g ON g.session_id=a.id
            LEFT JOIN usage_totals u ON u.session_id=a.id GROUP BY a.id"""):
        for scope in SCOPES:
            item = limits.get((scope, row[scope]))
            if item is None:
                continue
            if scope == "worker":
                item["display_name"] = row["display_name"]
            item["sessions"] += 1
            if row["tokens"] is not None:
                item["tokens"] = (item["tokens"] or 0) + row["tokens"]
            if row["tokens"] is None or row["missing"]:
                item["unmeasured"] += 1
    for item in limits.values():
        total, limit = item["tokens"], item["limit"]
        if total is None:
            item["state"] = "unknown"
        elif total >= limit:
            item["state"] = "reached"
        elif total * 100 >= limit * 80:
            item["state"] = "warning"
        else:
            item["state"] = "ok"
    return list(limits.values())
