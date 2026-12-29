"""Read complete open-item snapshots. The caller owns the SQLite transaction."""

import http.client
import json
import os
import re
import sqlite3
import subprocess
from datetime import datetime
from urllib.parse import quote


class ConnectorError(RuntimeError):
    """A remote snapshot could not be read safely."""


_PAGE_SIZE = 100
_TIMEOUT = 30
_MAX_PAGES = 10_000
_SCOPES = {
    "github": re.compile(
        r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100}"
    ),
    "gitlab": re.compile(r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)+[A-Za-z0-9_][A-Za-z0-9_.-]*"),
    "clickup": re.compile(r"[1-9][0-9]*"),
}


def _validate(source, scope):
    if not isinstance(source, str) or source not in _SCOPES:
        raise ValueError("Unsupported source")
    if not isinstance(scope, str) or not _SCOPES[source].fullmatch(scope):
        raise ValueError("Invalid scope")


def _cli_page(source, scope, page):
    host = f"{source}.com"
    # Only pass this provider's authentication and configuration settings.
    env = {"NO_COLOR": "1", "DO_NOT_TRACK": "1"}
    if source == "github":
        cli = "gh"
        endpoint = (
            "search/issues?q=is%3Apr+is%3Aopen+review-requested%3A%40me"
            if scope == "@me"
            else f"repos/{scope}/pulls?state=open"
        )
        settings = ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR")
        env.update(GH_HOST=host, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    else:
        cli = "glab"
        endpoint = f"projects/{quote(scope, safe='')}/merge_requests?state=opened&scope=all"
        settings = ("GITLAB_TOKEN", "GITLAB_ACCESS_TOKEN", "GLAB_CONFIG_DIR")
        env.update(
            GITLAB_HOST=host,
            GITLAB_API_HOST=host,
            GLAB_API_PROTOCOL="https",
            GLAB_NO_PROMPT="1",
            GLAB_CHECK_UPDATE="false",
            GLAB_SEND_TELEMETRY="false",
        )

    allowed = ("PATH", "HOME", "XDG_CONFIG_HOME", *settings)
    env.update({key: os.environ[key] for key in allowed if key in os.environ})
    command = [
        cli,
        "api",
        "--hostname",
        host,
        "--method",
        "GET",
        "--include",
        f"{endpoint}&per_page={_PAGE_SIZE}&page={page}",
    ]
    process = subprocess.run(
        command,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=_TIMEOUT,
        check=False,
        shell=False,
    )
    if process.returncode:
        raise ConnectorError(f"{cli} api failed")

    # --include supplies the HTTP status and pagination headers. Never request
    # a URL from a Link or Location header. Build the next page locally.
    headers, body = re.split(rb"\r?\n\r?\n", process.stdout, maxsplit=1)
    if not re.match(rb"HTTP/\S+ 200\b", headers):
        raise ConnectorError(f"{cli} api returned an unexpected status")
    rows = json.loads(body)
    if source == "github" and scope == "@me":
        if not isinstance(rows, dict) or rows.get("incomplete_results") is not False:
            raise ConnectorError("Pencarian GitHub belum lengkap.")
        total = rows.get("total_count")
        batch = rows.get("items")
        offset = (page - 1) * _PAGE_SIZE
        if (
            type(total) is not int
            or not 0 <= total <= 1000
            or not isinstance(batch, list)
            or len(batch) != min(_PAGE_SIZE, total - offset)
        ):
            raise ConnectorError("Jumlah PR GitHub tidak cocok atau melebihi batas pencarian.")
        return batch, offset + len(batch) < total
    if not isinstance(rows, list):
        raise ConnectorError(f"Invalid {source} page")
    next_page = re.search(rb"(?im)^x-next-page:[ \t]*([^\r\n]*)", headers)
    if next_page:
        value = next_page[1].strip()
        if value and value != str(page + 1).encode():
            raise ConnectorError("Unexpected GitLab page number")
        more = bool(value)
    elif re.search(rb"(?im)^link:", headers):
        more = bool(re.search(rb'(?im)^link:.*\brel="?next\b', headers))
    else:
        more = len(rows) == _PAGE_SIZE
    return rows, more


def _clickup_page(scope, page):
    token = os.environ.get("CLICKUP_TOKEN", "")
    if not token or not token.isascii() or not token.isprintable() or token != token.strip():
        raise ConnectorError("Missing or invalid CLICKUP_TOKEN")
    # HTTPSConnection never follows redirects. Send the token to this host only.
    conn = http.client.HTTPSConnection("api.clickup.com", timeout=_TIMEOUT)
    try:
        path = f"/api/v2/list/{scope}/task?archived=false&include_closed=false&page={page}"
        conn.request("GET", path, headers={"Authorization": token, "Accept": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ConnectorError("ClickUp GET failed")
        payload = json.loads(response.read())
    finally:
        conn.close()
    if not isinstance(payload, dict) or "err" in payload or "ECODE" in payload:
        raise ConnectorError("Invalid ClickUp response")
    rows = payload.get("tasks")
    if not isinstance(rows, list):
        raise ConnectorError("Invalid ClickUp tasks")
    last = payload.get("last_page", len(rows) < _PAGE_SIZE)
    if not isinstance(last, bool):
        raise ConnectorError("Invalid ClickUp pagination")
    return rows, not last


def _pages(source, scope):
    for index in range(_MAX_PAGES):
        if source == "clickup":
            rows, more = _clickup_page(scope, index)
        else:
            rows, more = _cli_page(source, scope, index + 1)
        yield rows
        if not more:
            return
        if not rows:
            raise ConnectorError("Empty intermediate page")
    raise ConnectorError("Pagination limit exceeded")


def _validated_text(value, pattern, field="item ID"):
    if type(value) not in (int, str) or not re.fullmatch(pattern, str(value)):
        raise ValueError(f"Invalid {field}")
    return str(value)


def _normalize(source, scope, row):
    if not isinstance(row, dict):
        raise ValueError("Expected an API object")  # noqa: TRY004 - invalid JSON payload
    if source == "clickup":
        key = _validated_text(row.get("id"), r"[A-Za-z0-9][A-Za-z0-9_-]*")
        if "list" in row:
            home = row["list"]
            if not isinstance(home, dict) or str(home.get("id")) != scope:
                raise ValueError("Task belongs to a different list")
        status = row.get("status")
        kind = status.get("type") if isinstance(status, dict) else None
        if kind not in ("open", "unstarted", "custom", "active", "done", "closed"):
            raise ValueError("Invalid task status")
        if not isinstance(row.get("archived", False), bool):
            raise ValueError("Invalid task archive flag")
        if kind in ("closed", "done") or row.get("archived"):
            return key, None
        if row.get("date_closed") or row.get("date_done"):
            return key, None
        title = row.get("name")
        url = row.get("url")
        expected = f"https://app.clickup.com/t/{key}"
        updated = _validated_text(row.get("date_updated"), r"[0-9]+", "update time")
    else:
        github = source == "github"
        key = _validated_text(row.get("number" if github else "iid"), r"[1-9][0-9]*")
        state = row.get("state")
        if state in ("closed", "merged", "locked") or row.get("merged_at"):
            return key, None
        if state != ("open" if github else "opened"):
            raise ValueError("Invalid review state")
        title = row.get("title")
        url = row.get("html_url" if github else "web_url")
        path = "pull" if github else "-/merge_requests"
        expected = f"https://{source}.com/{scope}/{path}/{key}"
        updated = row.get("updated_at")
        try:
            if not isinstance(updated, str) or datetime.fromisoformat(updated).tzinfo is None:
                raise ValueError
        except ValueError:
            raise ValueError("Invalid update time") from None
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Invalid title")
    if not isinstance(url, str) or not url.isascii() or url.lower() != expected.lower():
        raise ValueError("Unexpected item URL")
    return key, (title, url, updated)


def _snapshot(source, scope, pages):
    items = {}
    for rows in pages:
        if not isinstance(rows, list):
            raise ValueError("Expected a list of API objects")  # noqa: TRY004 - invalid JSON payload
        for row in rows:
            key, item = _normalize(source, scope, row)
            if item is None:
                items.pop(key, None)
            else:
                items[key] = item
    return items


def _refresh(db, source, scope, items):
    # An outer transaction keeps RELEASE from committing on a fresh connection.
    if not db.in_transaction:
        db.execute("BEGIN")
    db.execute("SAVEPOINT ork_refresh")
    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS items (
                source TEXT, scope TEXT, external_id TEXT, title TEXT, url TEXT,
                updated_at TEXT, PRIMARY KEY (source, scope, external_id)
            )
        """)
        cursor = db.cursor()
        cursor.row_factory = None
        previous = {
            key: tuple(values)
            for key, *values in cursor.execute(
                "SELECT external_id, title, url, updated_at FROM items WHERE source=? AND scope=?",
                (source, scope),
            )
        }
        changes = [
            (source, scope, key, *item) for key, item in items.items() if previous.get(key) != item
        ]
        cursor.executemany(
            """
            INSERT INTO items (source, scope, external_id, title, url, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (source, scope, external_id) DO UPDATE SET
                title=excluded.title, url=excluded.url, updated_at=excluded.updated_at
        """,
            changes,
        )
        cursor.executemany(
            "DELETE FROM items WHERE source=? AND scope=? AND external_id=?",
            ((source, scope, key) for key in previous.keys() - items.keys()),
        )
    except BaseException:
        db.execute("ROLLBACK TO ork_refresh")
        raise
    finally:
        db.execute("RELEASE ork_refresh")
    return len(changes)


def import_rows(db: sqlite3.Connection, source: str, scope: str, rows: list[dict]) -> int:
    """Replace one scope from a complete native list, without any remote reads."""
    _validate(source, scope)
    items = _snapshot(source, scope, [rows])
    return _refresh(db, source, scope, items)


def sync(db: sqlite3.Connection, source: str, scope: str, *, public=False) -> int:
    """Fetch all pages before writing. Return the count added or changed."""
    _validate(source, scope)
    try:
        if public and source != "gitlab":
            raise ValueError("Anonymous access only for GitLab")
        items = _snapshot(
            source, scope, public_gitlab_pages(scope) if public else _pages(source, scope)
        )
    except (
        OSError,
        http.client.HTTPException,
        subprocess.SubprocessError,
        ValueError,
        RecursionError,
    ):
        # CLI output, tokens, HTTP headers and exception text may contain secrets.
        raise ConnectorError(f"Could not read {source} snapshot") from None
    return _refresh(db, source, scope, items)


def public_gitlab_pages(scope):
    """Explicit anonymous GET for a public GitLab.com project. No CLI credentials."""
    for page in range(1, _MAX_PAGES + 1):
        conn = http.client.HTTPSConnection("gitlab.com", timeout=_TIMEOUT)
        try:
            path = f"/api/v4/projects/{quote(scope, safe='')}/merge_requests?scope=all&state=opened&per_page={_PAGE_SIZE}&page={page}"
            conn.request("GET", path, headers={"Accept": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise ConnectorError("Public GitLab GET failed")
            rows = json.loads(response.read())
            cursor = response.getheader("X-Next-Page")
            if not isinstance(rows, list) or cursor not in (None, "", str(page + 1)):
                raise ConnectorError("Invalid public GitLab page")
            yield rows
            if cursor == "" or cursor is None and len(rows) < _PAGE_SIZE:
                return
            if not rows:
                raise ConnectorError("Empty intermediate page")
        finally:
            conn.close()
    raise ConnectorError("Pagination limit exceeded")
