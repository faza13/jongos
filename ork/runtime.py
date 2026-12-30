"""Identify the Ork code and role instructions that a running MCP server loaded."""

import hashlib

from .common import encode, need


def builds(root):
    """Read the actual installation, including local edits, once per status snapshot."""
    shared = hashlib.sha256()
    try:
        paths = sorted(
            path for path in (root / "ork").rglob("*.py") if "__pycache__" not in path.parts
        )
        paths.extend(
            root / name
            for name in ("bin/ork.py", "bin/agy_mcp.py", "ork/schema.sql", "prompts/pstack.md")
        )
        for path in paths:
            if not path.is_file():
                return {}
            shared.update(path.relative_to(root).as_posix().encode() + b"\0")
            shared.update(hashlib.sha256(path.read_bytes()).digest())
    except OSError:
        return {}

    result = {}
    for role in ("coordinator", "worker"):
        try:
            prompt = (root / "prompts" / f"{role}.md").read_bytes()
        except OSError:
            continue
        digest = shared.copy()
        digest.update(role.encode() + b"\0")
        digest.update(prompt)
        result[role] = digest.hexdigest()
    return result


def role(session):
    return "worker" if session["task_id"] else "coordinator"


def _registration(session, build):
    return (
        "mcp-build:" + session["id"],
        encode([session["terminal"], session["created_ms"], session["pid"], build]),
    )


def matches(s, session, build):
    return (
        s.sql(
            "SELECT 1 FROM metadata WHERE key=? AND value=?", _registration(session, build)
        ).fetchone()
        is not None
    )


def register(s, session, loaded):
    # A resumed worker can reuse the attempt ID with a different terminal and PID.
    build = loaded.get(role(session))
    if session["registered"] and matches(s, session, build):
        return
    with s.tx():
        current = s.binding(session["id"])
        need(_registration(current, build) == _registration(session, build), "Sesi MCP berubah.")
        if not current["registered"]:
            s.sql("UPDATE sessions SET registered=1 WHERE id=?", (session["id"],))
        s.sql("INSERT OR REPLACE INTO metadata VALUES(?,?)", _registration(session, build))
