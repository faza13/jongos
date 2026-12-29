from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from ork import hc, mcp
from ork.connectors import ConnectorError
from ork.feeds import SOURCES, configure, integrations, read_feed, sync_feeds
from tests.test_codex_apps import FakeApps
from tests.test_store import Base


def pr(i, created=None):
    stamp = (datetime(2026, 1, 1, tzinfo=UTC) - timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "title": "Test",
        "url": f"https://github.com/org/repo/pull/{i}",
        "state": "open",
        "issue_number": i,
        "updated_at": stamp,
        "created_at": created or stamp,
    }


class Integrations(Base):
    def test_assigned_reviews_only(self):
        apps = FakeApps({"issues": [pr(5)]})
        self.assertEqual(list(read_feed(apps, "github", "@me")), ["org/repo#5"])
        name, args = apps.calls[0]
        self.assertEqual(name, "github.search_prs")
        self.assertIn("review-requested:@me", args["query"])

    def test_mcp_scope_two_pages_with_timestamp_tie(self):
        rows = [pr(i) for i in range(1, 101)]
        last = rows[-1]["created_at"]
        apps = FakeApps({"issues": rows}, {"issues": [rows[-1], pr(101, last), pr(102)]})
        self.assertEqual(len(read_feed(apps, "github", "org/repo")), 102)
        self.assertIn("created:<=" + last, apps.calls[-1][1]["query"])

    def test_incomplete_invalid_and_nonadvancing_pages(self):
        rows = [pr(i) for i in range(1, 101)]
        ties = [pr(i, rows[0]["created_at"]) for i in range(1, 101)]
        for pages in [
            [{"issues": rows}, {"issues": []}],
            [{"issues": ties}, {"issues": ties}],
            [{"issues": [pr(3), pr(1)]}],
            [{"issues": [dict(pr(1), url="https://wrong.invalid")]}],
            [{"issues": [], "incomplete_results": True}],
            [{"issues": [dict(pr(3), issue_number=99)]}],
        ]:
            with self.assertRaises(ConnectorError):
                read_feed(FakeApps(*pages), "github", "org/repo")

    def test_unavailable_mcp_does_not_call_gh(self):
        with (
            patch("ork.feeds.Apps", side_effect=ConnectorError("Unavailable")),
            patch("ork.connectors._pages") as direct,
        ):
            result = sync_feeds(self.s, ["github"])
            self.assertFalse(result["complete"])
            direct.assert_not_called()

    def test_operator_controls_and_coordinator_access(self):
        with patch("ork.hc.launch", side_effect=lambda s, a: a):
            lead = hc.start(self.s, self.home, "test")
        actions = mcp.tools(self.s, lead["id"])
        self.assertEqual(actions["integrations"][1](), integrations(self.s))
        self.assertNotIn("configure", actions)
        for name in ("clickup", "gitlab"):
            configure(self.s, name, False)
        with patch("ork.feeds.Apps") as apps:
            apps.return_value.__enter__.return_value = FakeApps({"issues": [pr(2)]}, {"issues": []})
            self.assertEqual(
                [s["source"] for s in sync_feeds(self.s, SOURCES)["sources"]], ["github"]
            )
            self.assertTrue(actions["sync_scope"][1]("github", "org/repo")["complete"])
            with self.assertRaises(ValueError):
                actions["sync_scope"][1]("gitlab", "org/repo")
        configure(self.s, "github", False)
        with patch("ork.feeds.Apps") as apps, self.assertRaises(ValueError):
            actions["sync_mine"][1]()
        apps.assert_not_called()
        self.assertEqual(len(self.s.rows("select * from items")), 1)
        self.assertTrue(configure(self.s, "github", True)["enabled"])
        with self.assertRaises(ValueError):
            configure(self.s, "other", False)
