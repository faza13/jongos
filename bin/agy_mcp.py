"""AGY registers MCP globally. Offer no tools outside a matching Ork session."""

import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path


def binding():
    sid = os.environ.get("ORK_AGY_SESSION", "")
    terminal = os.environ.get("HC_TERMINAL_ID")
    home = Path(os.environ.get("ORK_AGY_HOME", ""))
    if not (terminal and re.fullmatch("[ac][0-9a-f]{16}", sid) and home.is_absolute()):
        return None
    db = home / "state.sqlite3"
    if not db.is_file() or db.is_symlink() or home.stat().st_mode & 0o077:
        return None
    conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)
    try:
        # AGY can start a server just before Core returns the new terminal address.
        for _ in range(50):
            row = conn.execute(
                """SELECT a.terminal FROM sessions a JOIN agent_launches l ON l.session_id=a.id
                   WHERE a.id=? AND a.active AND l.provider='agy'""",
                (sid,),
            ).fetchone()
            if not row or row[0] is not None:
                return (home, sid) if row and row[0] == terminal else None
            time.sleep(0.1)
    finally:
        conn.close()
    return None


def inactive():
    # Other AGY workspaces may also start this global server. Never open the Ork store there.
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        method = request.get("method")
        if method == "initialize":
            response["result"] = {
                "protocolVersion": (request.get("params") or {}).get(
                    "protocolVersion", "2025-06-18"
                ),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ork", "version": "1.7.0"},
            }
        elif method == "tools/list":
            response["result"] = {"tools": []}
        elif method == "ping":
            response["result"] = {}
        else:
            response["error"] = {"code": -32601, "message": "Sesi Ork tidak aktif"}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    try:
        target = binding()
    except (OSError, sqlite3.Error, ValueError):
        target = None
    if target:
        home, sid = target
        script = Path(__file__).with_name("ork.py")
        os.execv(
            sys.executable, [sys.executable, "-I", str(script), "--home", str(home), "mcp", sid]
        )
    inactive()
