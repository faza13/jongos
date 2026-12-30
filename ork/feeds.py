"""Build complete, read-only Ork Inbox snapshots before touching SQLite."""

import fcntl
import json
import re
import subprocess
import time
from contextlib import ExitStack
from datetime import UTC, datetime

from . import connectors
from .codex_apps import PROVIDERS, Apps, DailyLimit
from .common import encode, need, now
from .connectors import ConnectorError

SOURCES = tuple(PROVIDERS)
MINE = "@me"


def _merge_requests(apps, scope):
    opts = {"scope": "all", "state": "opened", "per_page": 25}
    if scope == MINE:
        me = apps.read("gitlab.get_current_user")["data"]["id"]
        if type(me) is not int or me <= 0:
            raise ValueError("user id")
        opts["reviewer_id"] = me
        name = "gitlab.list_merge_requests"
    else:
        opts["project_id"] = scope
        name = "gitlab.list_project_merge_requests"
    seen = set()
    for page in range(1, connectors._MAX_PAGES + 1):
        data = apps.read(name, **opts, page=page)
        rows, meta = data["data"], data["pagination"]
        if not isinstance(rows, list) or str(meta["page"]) != str(page):
            raise ValueError("invalid page")
        for row in rows:
            if scope == MINE and not any(user["id"] == me for user in row["reviewers"]):
                raise ValueError("not a reviewer")
            seen.add(row["web_url"])
            yield row
        cursor = meta["next_page"]
        if cursor in (None, ""):
            if meta.get("total") not in (None, "") and int(meta["total"]) != len(seen):
                raise ValueError("incomplete result")
            if meta.get("total_pages") not in (None, "") and int(meta["total_pages"]) > page:
                raise ValueError("missing page")
            return
        if not rows or str(cursor) != str(page + 1):
            raise ValueError("bad cursor")
    raise ValueError("pagination limit")


def _clickup(apps, scope):
    filters = {"assignees": ["me"]} if scope == MINE else {"list_ids": [scope]}
    for page in range(connectors._MAX_PAGES):
        data = apps.read(
            "clickup.clickup_filter_tasks",
            **filters,
            include_closed=False,
            fields=["list", "date_updated", "date_closed", "status"],
            page=page,
        )
        tasks = data["tasks"]
        if not isinstance(tasks, list) or data["page"] != page or data["count"] != len(tasks):
            raise ValueError("invalid ClickUp page")
        for task in tasks:
            # Native ClickUp app returns a configurable status label, not REST's status.type.
            # Respect include_closed=false and date_closed instead of guessing from labels.
            if isinstance(task.get("status"), str):
                if not task["status"].strip():
                    raise ValueError("missing status")
                task = {**task, "status": {"type": "custom"}}
            yield task
        if data["has_more"] is False and data.get("next_page") is None:
            return
        if data["has_more"] is not True or not tasks or data.get("next_page") != page + 1:
            raise ValueError("bad cursor")
    raise ValueError("pagination limit")


def _pull_requests(apps, scope):
    # The connector caps search results at 100 without page numbers. Include the
    # oldest timestamp again so ties at the boundary cannot silently drop PRs.
    where = "review-requested:@me" if scope == MINE else "repo:" + scope
    cursor = None
    boundary = set()
    for _ in range(connectors._MAX_PAGES):
        query = "is:open " + where
        if cursor:
            query += " created:<=" + cursor
        data = apps.read(
            "github.search_prs", query=query, state="open", topn=100, sort="created", order="desc"
        )
        rows = data["issues"]
        if not isinstance(rows, list) or len(rows) > 100 or data.get("incomplete_results"):
            raise ValueError("invalid search")
        times = {}
        previous = cursor
        for row in rows:
            stamp = row["created_at"]
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp):
                raise ValueError("invalid creation date")
            datetime.fromisoformat(stamp)
            if previous and stamp > previous:
                raise ValueError("unordered result")
            previous = stamp
            url = row["url"]
            if url in times or row["state"] != "open":
                raise ValueError("invalid PR")
            times[url] = stamp
            yield {
                "title": row["title"],
                "number": row["issue_number"],
                "html_url": url,
                "state": row["state"],
                "updated_at": row["updated_at"],
            }
        if not boundary.issubset(times):
            raise ValueError("missing page boundary")
        if len(rows) < 100:
            return
        if previous == cursor:
            raise ValueError("pagination stalled")
        cursor = previous
        boundary = {url for url, stamp in times.items() if stamp == cursor}
    raise ValueError("pagination limit")


def _items(rows, source, scope):
    items = {}
    for row in rows:
        if source == "clickup":
            home = str(row["list"]["id"])
            if scope != MINE and home != scope:
                raise ValueError("different list")
        elif scope == MINE:
            url = row["web_url" if source == "gitlab" else "html_url"]
            pattern = (
                r"https://gitlab\.com/(.+)/-/merge_requests/[0-9]+"
                if source == "gitlab"
                else r"https://github\.com/(.+)/pull/[0-9]+"
            )
            match = re.fullmatch(pattern, url)
            if not match:
                raise ValueError("invalid project")
            home = match[1]
        else:
            home = scope
        connectors._validate(source, home)
        key, entry = connectors._normalize(source, home, row)
        if entry is None:
            continue
        if scope == MINE and source != "clickup":
            key = home + ("!" if source == "gitlab" else "#") + key
        if key in items and items[key] != entry:
            raise ValueError("conflicting page")
        items[key] = entry
    return items


def read_feed(apps, source, scope):
    try:
        if scope != MINE:
            connectors._validate(source, scope)
        if source == "gitlab":
            rows = _merge_requests(apps, scope)
        elif source == "clickup":
            rows = _clickup(apps, scope)
        elif source == "github":
            rows = _pull_requests(apps, scope)
        else:
            raise ValueError("unknown source")
        return _items(rows, source, scope)
    except (
        TypeError,
        ValueError,
        LookupError,
        OSError,
        AttributeError,
        subprocess.SubprocessError,
    ) as exc:
        raise ConnectorError(
            f"Data {source} belum lengkap atau tidak valid ({type(exc).__name__}). Snapshot lama dipertahankan."
        ) from None


def _metadata(s, key):
    row = s.one("SELECT value FROM metadata WHERE key=?", key, optional=True)
    return json.loads(row["value"]) if row else None


def _put(s, key, value):
    s.sql("INSERT OR REPLACE INTO metadata(key,value) VALUES(?,?)", (key, encode(value)))


def enabled(s, source):
    need(source in PROVIDERS, "Sumber tidak tersedia")
    return _metadata(s, "disabled:" + source) is not True


def integrations(s):
    return [
        {
            "source": name,
            "enabled": enabled(s, name),
            "via": "codex_apps",
            "tools": list(methods),
            "read_only": True,
            "last_sync": _metadata(s, "sync:" + name + ":" + MINE),
        }
        for name, methods in PROVIDERS.items()
    ]


def configure(s, source, allow):
    with s.tx():
        if enabled(s, source) != allow:
            _put(s, "disabled:" + source, not allow)
            s.event(None, "integration", source + (" aktif" if allow else " nonaktif"))
    return {"source": source, "enabled": enabled(s, source)}


def personal_status(s):
    rows = []
    for entry in integrations(s):
        row = entry["last_sync"]
        if not entry["enabled"]:
            row = {
                **(row or {}),
                "source": entry["source"],
                "status": "disabled",
                "complete": False,
                "reason": "disabled",
            }
        if row:
            rows.append(row)
    return rows


def _stage(s, sources, scope):
    staged = {}
    with ExitStack() as stack:
        apps = None
        unavailable = None
        for source in sources:
            try:
                if source == "clickup":
                    retry = _metadata(s, "retry:clickup")
                    if retry and retry > time.time():
                        raise DailyLimit(retry)
                if apps is None:
                    if unavailable:
                        raise unavailable
                    try:
                        apps = stack.enter_context(Apps(s.home))
                    except ConnectorError as error:
                        unavailable = error
                        raise
                staged[source] = read_feed(apps, source, scope)
            except ConnectorError as error:
                staged[source] = error
    return staged


def _publish(s, source, scope, items):
    key = f"sync:{source}:{scope}"
    old = {
        row["external_id"]
        for row in s.rows("SELECT external_id FROM items WHERE source=? AND scope=?", source, scope)
    }
    row = {
        "source": source,
        "scope": scope,
        "via": "codex_apps",
        "open": len(old),
        "changed": 0,
        "removed": 0,
        "complete": True,
    }
    if isinstance(items, ConnectorError):
        previous = _metadata(s, key) or {}
        row.update(
            complete=False,
            last_success=previous.get("last_success"),
            status="cached" if old or previous.get("last_success") else "unavailable",
            reason="connection",
            message=str(items),
        )
        if isinstance(items, DailyLimit):
            _put(s, "retry:clickup", items.until)
            row.update(
                reason="daily_limit", retry_at=datetime.fromtimestamp(items.until, UTC).isoformat()
            )
        s.event(None, "sync_deferred", f"{source} · {row['reason']} · {len(old)} tersimpan")
    else:
        count = connectors._refresh(s.db, source, scope, items)
        row.update(
            open=len(items),
            changed=count,
            removed=len(old - items.keys()),
            status="live",
            last_success=now(),
        )
        if source == "clickup":
            s.sql("DELETE FROM metadata WHERE key='retry:clickup'")
        s.event(
            None,
            "sync",
            f"{source} · {len(items)} terbuka · {count} baru atau berubah · {row['removed']} keluar dari daftar",
        )
    _put(s, key, row)
    return row


def sync_feeds(s, sources, scope=MINE):
    need(bool(sources) and set(sources) <= set(SOURCES), "Sumber tidak tersedia")
    need(scope == MINE or len(sources) == 1, "Satu cakupan per perintah")
    if scope != MINE:
        connectors._validate(sources[0], scope)
    with (s.home / "sync.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ConnectorError("Sinkronisasi sedang berjalan.") from None
        if tuple(sources) == SOURCES:
            sources = [source for source in sources if enabled(s, source)]
            need(sources, "Semua sumber dinonaktifkan. Periksa ork tools.")
        else:
            need(
                all(enabled(s, name) for name in sources),
                "Sumber dinonaktifkan. Periksa ork tools.",
            )
        staged = _stage(s, sources, scope)
        with s.tx():
            result = [_publish(s, src, scope, items) for src, items in staged.items()]
        return {
            "complete": all(r["complete"] for r in result),
            "sources": result,
            **{
                field: sum(row[field] for row in result) for field in ("open", "changed", "removed")
            },
        }
