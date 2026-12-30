"""Cumulative alerts for worker sessions, including completed attempts."""

from .common import need, slug

SCOPES = ("request", "project", "worker")


def add_commands(commands):
    actions = commands.add_parser("budget", help="Atur peringatan token").add_subparsers(
        dest="action", required=True
    )
    actions.add_parser("list")
    for action in ("set", "remove"):
        p = actions.add_parser(action)
        p.add_argument("scope", choices=SCOPES)
        p.add_argument("key", help="ID permintaan, alias proyek atau ID sesi worker")
        if action == "set":
            p.add_argument("tokens", type=int)


def handle(s, a):
    if a.action == "list":
        from .tracker import snapshot

        return snapshot(s)["budgets"]
    if a.action == "remove":
        return remove(s, a.scope, a.key)
    return set_limit(s, a.scope, a.key, a.tokens)


def set_limit(s, scope, key, tokens):
    slug(key)
    need(
        scope in SCOPES and type(tokens) is int and 0 < tokens < 2**53,
        "Isi batas token dengan bilangan bulat positif.",
    )
    with s.tx():
        if scope == "project":
            s.project(key)
        elif scope == "worker":
            need(
                s.one(
                    "SELECT 1 FROM sessions WHERE id=? AND task_id IS NOT NULL", key, optional=True
                ),
                "Periksa ID sesi worker di ork usage.",
            )
        changed = s.sql(
            """INSERT INTO token_budgets VALUES(?,?,?)
            ON CONFLICT(scope,key) DO UPDATE SET tokens=excluded.tokens WHERE tokens!=excluded.tokens""",
            (scope, key, tokens),
        )
        if changed.rowcount:
            s.event(None, "budget", f"Anggaran {scope} · {key} · {tokens} token")
        return {"scope": scope, "key": key, "limit": tokens}


def remove(s, scope, key):
    with s.tx():
        changed = s.sql("DELETE FROM token_budgets WHERE scope=? AND key=?", (scope, key))
        if changed.rowcount:
            s.event(None, "budget", f"Anggaran dihapus · {scope} · {key}")
        return {"removed": bool(changed.rowcount)}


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
