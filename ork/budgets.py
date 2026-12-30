"""Cumulative alerts for worker sessions, including completed attempts."""

from . import budget_usage
from .common import need, slug

SCOPES = budget_usage.SCOPES
usage = budget_usage.usage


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
