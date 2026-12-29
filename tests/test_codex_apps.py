from unittest import TestCase
from unittest.mock import patch

from ork import dashboard
from ork.codex_apps import ALLOWED, Apps
from ork.connectors import ConnectorError
from ork.feeds import read_feed, sync_feeds
from tests.test_store import Base


def mr(project="team/a", iid=4):
    return {
        "iid": iid,
        "title": "Review",
        "state": "opened",
        "reviewers": [{"id": 42}],
        "updated_at": "2026-12-01T00:00:00Z",
        "web_url": f"https://gitlab.com/{project}/-/merge_requests/{iid}",
    }


def task(k="abc"):
    return {
        "id": k,
        "name": "Title",
        "list": {"id": "12"},
        "status": "done dev",
        "date_updated": "1788200000000",
        "url": f"https://app.clickup.com/t/{k}",
    }


def page(tasks, number=0, more=False):
    return {
        "tasks": tasks,
        "count": len(tasks),
        "page": number,
        "has_more": more,
        "next_page": number + 1 if more else None,
    }


class FakeApps:
    def __init__(self, *pages):
        self.calls = []
        self.pages = iter(pages)

    def read(self, name, **args):
        self.calls.append((name, args))
        return next(self.pages)


class NativeFeeds(TestCase):
    def test_reviewer_and_namespaces(self):
        apps = FakeApps(
            {"data": {"id": 42}},
            {"data": [mr()], "pagination": {"next_page": "2", "page": "1", "total": "2"}},
            {"data": [mr("team/b")], "pagination": {"next_page": "", "page": "2", "total": "2"}},
        )
        items = read_feed(apps, "gitlab", "@me")
        self.assertEqual(set(items), {"team/a!4", "team/b!4"})
        self.assertEqual(apps.calls[1][1]["reviewer_id"], 42)
        self.assertEqual(apps.calls[2][1]["page"], 2)

    def test_scoped_project(self):
        apps = FakeApps(
            {"data": [mr()], "pagination": {"next_page": "", "page": "1", "total": "1"}}
        )
        self.assertIn("4", read_feed(apps, "gitlab", "team/a"))
        self.assertEqual(apps.calls[0][1]["project_id"], "team/a")

    def test_clickup_native_shape_and_pagination(self):
        apps = FakeApps(page([task()], more=True), page([task("def")], 1))
        self.assertEqual(set(read_feed(apps, "clickup", "@me")), {"abc", "def"})
        self.assertEqual(apps.calls[0][1]["assignees"], ["me"])
        self.assertFalse(apps.calls[0][1]["include_closed"])
        self.assertEqual(apps.calls[1][1]["page"], 1)

    def test_strict_scope_and_incomplete_page(self):
        for source, scope, data in [
            ("gitlab", "team/b", {"data": [mr()], "pagination": {"page": 1, "next_page": ""}}),
            (
                "gitlab",
                "team/a",
                {"data": [mr()], "pagination": {"page": 1, "next_page": "", "total": "3"}},
            ),
            ("clickup", "10", page([task()])),
            ("clickup", "12", dict(page([task()]), has_more=True, next_page=0)),
            ("clickup", "12", {"tasks": []}),
            ("clickup", "12", page([{**task(), "url": "https://unrelated.example/t/abc"}])),
        ]:
            with self.subTest(source=source), self.assertRaises(ConnectorError):
                read_feed(FakeApps(data), source, scope)

    def test_never_call_mutating_tools(self):
        self.assertEqual(
            ALLOWED,
            {
                "gitlab.get_current_user",
                "gitlab.list_merge_requests",
                "gitlab.list_project_merge_requests",
                "clickup.clickup_filter_tasks",
                "github.search_prs",
            },
        )
        with self.assertRaises(ConnectorError):
            Apps(".").read("gitlab.create_issue")

    def test_tool_error_redaction(self):
        client = Apps(".")
        client.catalog = {"gitlab.get_current_user": {"annotations": {"readOnlyHint": True}}}
        client.tid = "dummy"
        with (
            patch.object(
                client,
                "rpc",
                return_value={"isError": True, "content": [{"text": "private-title"}]},
            ),
            self.assertRaises(ConnectorError) as caught,
        ):
            client.read("gitlab.get_current_user")
        self.assertNotIn("private-title", str(caught.exception))


class Updates(Base):
    def test_replay_removed_and_no_dispatch(self):
        with patch("ork.feeds.Apps") as apps:
            apps.return_value.__enter__.return_value = FakeApps(
                page([task()]), page([task()]), page([])
            )
            first = sync_feeds(self.s, ["clickup"])
            self.assertEqual(first["changed"], 1)
            self.assertEqual(sync_feeds(self.s, ["clickup"])["changed"], 0)
            self.assertEqual(sync_feeds(self.s, ["clickup"])["removed"], 1)
            self.assertEqual(self.s.rows("SELECT * FROM tasks"), [])

    def test_partial_remote_failure_rolls_back(self):
        with patch("ork.feeds.Apps") as apps:
            apps.return_value.__enter__.return_value = FakeApps(
                page([task()]), page([task("def")], more=True), {}
            )
            sync_feeds(self.s, ["clickup"])
            self.assertFalse(sync_feeds(self.s, ["clickup"])["complete"])
            self.assertEqual(dashboard.status(self.s)["items"][0]["external_id"], "abc")

    def test_same_link_one_card(self):
        with patch("ork.feeds.Apps") as apps:
            apps.return_value.__enter__.return_value = FakeApps(page([task()]), page([task()]))
            sync_feeds(self.s, ["clickup"])
            sync_feeds(self.s, ["clickup"], "12")
            self.assertEqual(len(dashboard.status(self.s)["items"]), 1)


class Protocol(TestCase):
    def test_no_elevation_on_unknown_request(self):
        import io
        from types import SimpleNamespace

        client = Apps(".")
        client.process = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO())
        client.buf = bytearray(
            b'{"id":11,"method":"authorization/required","params":{"message":"private"}}\n'
        )
        with self.assertRaises(ConnectorError) as caught:
            client.rpc("initialize")
        self.assertNotIn("private", str(caught.exception))
        self.assertEqual(client.process.stdin.getvalue().count(b"\n"), 1)

    def test_read_hint_required(self):
        a = Apps(".")
        name = "gitlab.get_current_user"
        for flags in [{}, {"readOnlyHint": False}, {"readOnlyHint": True, "destructiveHint": True}]:
            a.catalog = {name: {"annotations": flags}}
            with patch.object(a, "rpc") as rpc, self.assertRaises(ConnectorError):
                a.read(name)
            rpc.assert_not_called()

    def test_get_prs_by_reviewer(self):
        import subprocess

        from ork import connectors
        from ork.feeds import _items

        payload = b'HTTP/2 200 OK\r\n\r\n{"total_count":1,"incomplete_results":false,"items":[{"number":3,"html_url":"https://github.com/owner/repo/pull/3","state":"open","title":"Read me","updated_at":"2026-10-01T00:00:00Z"}]}'
        with patch(
            "ork.connectors.subprocess.run",
            return_value=subprocess.CompletedProcess([], 0, payload),
        ) as run:
            self.assertEqual(
                set(
                    _items(
                        (row for batch in connectors._pages("github", "@me") for row in batch),
                        "github",
                        "@me",
                    )
                ),
                {"owner/repo#3"},
            )
            args = run.call_args.args[0]
            self.assertIn("GET", args)
            self.assertIn("review-requested%3A%40me", args[-1])
            run.return_value.stdout = payload.replace(b"false", b"true")
            with self.assertRaises(ConnectorError):
                list(connectors._pages("github", "@me"))

    def test_reject_wrong_reviewer(self):
        a = FakeApps(
            {"data": {"id": 99}}, {"data": [mr()], "pagination": {"page": 1, "next_page": None}}
        )
        with self.assertRaises(ConnectorError):
            read_feed(a, "gitlab", "@me")

    def test_clickup_date_closed(self):
        a = FakeApps(page([{**task(), "date_closed": "123"}]))
        self.assertFalse(read_feed(a, "clickup", "12"))


class SyncSafety(Base):
    def test_independent_sources(self):
        with (
            patch("ork.feeds.Apps"),
            patch(
                "ork.feeds.read_feed",
                side_effect=[{"a": ("a", "b", "0")}, ConnectorError("failure")],
            ),
        ):
            result = sync_feeds(self.s, ["gitlab", "clickup"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["sources"][1]["status"], "unavailable")
        self.assertEqual(self.s.rows("SELECT source FROM items"), [{"source": "gitlab"}])

    def test_quota_window_reuses_last_good_data_then_expires(self):
        from ork.codex_apps import DailyLimit

        with (
            patch("ork.feeds.Apps"),
            patch(
                "ork.feeds.read_feed", side_effect=[{"abc": ("a", "b", "0")}, DailyLimit(3000), {}]
            ),
            patch("ork.feeds.time.time", return_value=2000),
        ):
            first = sync_feeds(self.s, ["clickup"])
            limited = sync_feeds(self.s, ["clickup"])
        self.assertEqual(limited["sources"][0]["last_success"], first["sources"][0]["last_success"])
        self.assertEqual(limited["sources"][0]["reason"], "daily_limit")
        with patch("ork.feeds.time.time", return_value=2500), patch("ork.feeds.Apps") as apps:
            cached = sync_feeds(self.s, ["clickup"])
            apps.assert_not_called()
            self.assertFalse(cached["complete"])
            self.assertEqual(cached["open"], 1)
        with patch("ork.feeds.time.time", return_value=3001), patch("ork.feeds.Apps") as apps:
            apps.return_value.__enter__.return_value = FakeApps(page([]))
            result = sync_feeds(self.s, ["clickup"])
            self.assertTrue(result["complete"])
            self.assertEqual(result["removed"], 1)
            self.assertFalse(self.s.rows("SELECT * FROM metadata WHERE key='retry:clickup'"))

    def test_daily_error_message(self):
        from ork.codex_apps import quota_until

        with patch("ork.codex_apps.time.time", return_value=0):
            self.assertEqual(
                quota_until(
                    {
                        "content": [
                            {
                                "text": "Daily MCP limit reached (100/100 calls used). Try again in 14h 36m."
                            }
                        ]
                    }
                ),
                877 * 60,
            )
            self.assertIsNone(quota_until({"content": [{"text": "other failure"}]}))

    def test_coordinator_and_worker_roles(self):
        from ork.hc import start
        from ork.mcp import tools

        with patch("ork.hc.launch", side_effect=lambda _s, a: a):
            lead = start(self.s, self.api, "Check requests")
        worker = self.s.reserve(self.task()["id"], 1)
        self.assertNotIn("sync_mine", tools(self.s, worker["id"]))
        self.assertNotIn("references", tools(self.s, worker["id"]))
        actions = tools(self.s, lead["id"])
        with patch("ork.feeds.Apps") as apps:
            apps.return_value.__enter__.return_value = FakeApps(page([task("a"), task("b")]))
            result = actions["sync_mine"][1]("clickup")
        self.assertEqual(result["open"], 2)
        self.assertEqual(
            actions["references"][1]("clickup", limit=1, offset=1)[0]["external_id"], "b"
        )
        with self.assertRaises(ValueError):
            actions["sync_mine"][1]("arbitrary")

    def test_busy_lock_does_not_launch_codex(self):
        import fcntl

        with (self.s.home / "sync.lock").open("a") as lock, patch("ork.feeds.Apps") as apps:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(ConnectorError):
                sync_feeds(self.s, ["clickup"])
            apps.assert_not_called()
