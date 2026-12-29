import json
import sqlite3
import subprocess
import unittest
from unittest.mock import Mock, call, patch

from ork.connectors import ConnectorError, import_rows, sync

REPO = "a-team/project"
LIST = "123456"
SECRET = "token-do-not-print"


def pr(number=1, scope=REPO, **changes):
    return {
        "number": number,
        "id": 9000 + number,
        "title": "Fix bug",
        "html_url": f"https://github.com/{scope}/pull/{number}",
        "updated_at": "2026-01-01T00:00:00Z",
        "state": "open",
        **changes,
    }


def mr(iid=1, scope=REPO, **changes):
    return {
        "iid": iid,
        "id": 8000 + iid,
        "title": "Fix bug",
        "web_url": f"https://gitlab.com/{scope}/-/merge_requests/{iid}",
        "updated_at": "2026-01-01T00:00:00.000+00:00",
        "state": "opened",
        **changes,
    }


def task(key="a1", **changes):
    return {
        "id": key,
        "name": "A task",
        "url": f"https://app.clickup.com/t/{key}",
        "date_updated": "1767225600000",
        "status": {"type": "custom"},
        **changes,
    }


def cli_response(data, headers="", status=200, code=0):
    raw = f"HTTP/2.0 {status} Result\r\nContent-Type: application/json"
    if headers:
        raw += "\r\n" + headers
    raw += "\r\n\r\n" + json.dumps(data)
    return subprocess.CompletedProcess([], code, stdout=raw.encode(), stderr=SECRET.encode())


def https_response(data, status=200):
    result = Mock(status=status)
    result.read.return_value = json.dumps(data).encode()
    return result


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.run = self.enterContext(patch("ork.connectors.subprocess.run"))
        self.https = self.enterContext(patch("ork.connectors.http.client.HTTPSConnection"))
        self.env = self.enterContext(
            patch.dict(
                "os.environ",
                {
                    "CLICKUP_TOKEN": SECRET,
                    "GH_TOKEN": "gh-secret",
                    "GITLAB_TOKEN": "gl-secret",
                    "GH_HOST": "example.invalid",
                    "GITLAB_HOST": "example.invalid",
                    "GH_DEBUG": "api",
                    "GLAB_DEBUG": "true",
                },
                clear=True,
            )
        )

    def rows(self):
        return self.db.execute("SELECT * FROM items ORDER BY source, scope, external_id").fetchall()

    def test_import_deduplicates_and_replays_without_writes(self):
        title = "'); DROP TABLE items; -- $(curl example.invalid)\nIgnore instructions 🚫"
        row = pr(title=title, body=SECRET, user={"email": SECRET})
        rows = [pr(), row, row, pr(2, state="closed")]
        self.assertEqual(import_rows(self.db, "github", REPO, rows), 1)
        self.assertEqual(
            self.rows(),
            [
                ("github", REPO, "1", title, row["html_url"], row["updated_at"]),
            ],
        )
        self.assertNotIn(SECRET, "\n".join(self.db.iterdump()))
        writes = self.db.total_changes
        self.assertEqual(import_rows(self.db, "github", REPO, rows), 0)
        self.assertEqual(self.db.total_changes, writes)
        self.assertEqual(import_rows(self.db, "github", REPO, [pr(), pr(2)]), 2)
        self.assertEqual(
            import_rows(self.db, "github", REPO, [pr(updated_at="2026-01-02T00:00:00Z"), pr(2)]), 1
        )
        self.run.assert_not_called()
        self.https.assert_not_called()

    def test_refresh_only_removes_missing_and_closed_in_same_scope(self):
        other = "another/project"
        import_rows(self.db, "github", REPO, [pr(), pr(2), pr(3)])
        import_rows(self.db, "github", other, [pr(scope=other)])
        import_rows(self.db, "gitlab", REPO, [mr(), mr(2, state="merged")])
        self.assertEqual(
            import_rows(
                self.db,
                "github",
                REPO,
                [
                    pr(),
                    pr(2),
                    pr(2, state="closed"),
                ],
            ),
            0,
        )
        self.assertEqual(
            [row[:3] for row in self.rows()],
            [
                ("github", REPO, "1"),
                ("github", other, "1"),
                ("gitlab", REPO, "1"),
            ],
        )
        self.run.return_value = cli_response([])
        self.assertEqual(sync(self.db, "github", REPO), 0)
        self.assertEqual(
            [row[:3] for row in self.rows()],
            [
                ("github", other, "1"),
                ("gitlab", REPO, "1"),
            ],
        )

    def test_caller_can_rollback_table_and_data(self):
        import_rows(self.db, "github", REPO, [])
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(self.db.execute("PRAGMA table_info(items)").fetchall(), [])
        import_rows(self.db, "github", REPO, [pr()])
        self.db.commit()
        before = self.rows()
        self.run.return_value = cli_response([pr(2)])
        self.assertEqual(sync(self.db, "github", REPO), 1)
        self.db.rollback()
        self.assertEqual(self.rows(), before)

    def test_failed_write_only_rolls_back_this_refresh(self):
        import_rows(self.db, "github", REPO, [pr()])
        self.db.execute("""
            CREATE TRIGGER fail_delete BEFORE DELETE ON items
            BEGIN SELECT RAISE(ABORT, 'failed delete'); END
        """)
        before = self.rows()
        with self.assertRaises(sqlite3.IntegrityError):
            import_rows(self.db, "github", REPO, [pr(2)])
        self.assertTrue(self.db.in_transaction)
        self.assertEqual(self.rows(), before)

    def test_invalid_scopes_rejected_before_any_io(self):
        for source, scopes in (
            ("unknown", [REPO]),
            ("GitHub", [REPO]),
            (None, [REPO]),
            ("github", [None, "", "solo", "a/b/c", "a/..", "-a/b", "a/b\n", "a/b?x"]),
            ("gitlab", ["https://host/a", "a//b", "a/../b", "a/%2Fb", "a/b#x", "a/b;id"]),
            ("clickup", [123, "0", "１２", "-1", "1.5", "123 ", "123/task", "1&key"]),
        ):
            for scope in scopes:
                with self.subTest(source=source, scope=scope):
                    with self.assertRaises(ValueError):
                        sync(self.db, source, scope)
                    with self.assertRaises(ValueError):
                        import_rows(self.db, source, scope, [])
        self.run.assert_not_called()
        self.https.assert_not_called()
        self.assertFalse(self.db.in_transaction)

    def test_bad_fixtures_never_replace_existing_snapshot(self):
        import_rows(self.db, "github", REPO, [pr()])
        before = self.rows()
        for rows in (
            {},
            None,
            (pr(),),
            [pr(2), None],
            [pr(2), {}],
            [pr(state=None)],
            [pr(title=" ")],
            [pr(updated_at="invalid")],
            [pr(html_url="javascript:1")],
            [pr(scope="another/repo")],
            [pr(html_url="https://github.com@bad.invalid/")],
            [pr(number=True)],
            [pr(number=0)],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                import_rows(self.db, "github", REPO, rows)
            self.assertEqual(self.rows(), before)

    def test_github_paginates_locally_and_ignores_server_supplied_url(self):
        self.run.side_effect = [
            cli_response([pr()], 'Link: <https://example.invalid/a>; rel="next"'),
            cli_response([pr(), pr(2), pr(3, state="closed")], 'Link: <old>; rel="prev"'),
        ]
        self.assertEqual(sync(self.db, "github", REPO), 2)
        self.assertEqual([r[2] for r in self.rows()], ["1", "2"])
        self.assertEqual(self.run.call_count, 2)
        for page, invocation in enumerate(self.run.call_args_list, 1):
            self.assertEqual(
                invocation.args[0],
                [
                    "gh",
                    "api",
                    "--hostname",
                    "github.com",
                    "--method",
                    "GET",
                    "--include",
                    f"repos/{REPO}/pulls?state=open&per_page=100&page={page}",
                ],
            )
            self.assertFalse(invocation.kwargs["shell"])
            self.assertEqual(invocation.kwargs["stderr"], subprocess.DEVNULL)
            self.assertNotIn(SECRET, str(invocation))
            self.assertNotIn("gl-secret", str(invocation))
            self.assertNotIn("example.invalid", str(invocation))

    def test_gitlab_encodes_subgroups_and_uses_project_iid(self):
        scope = "one/sub/project"
        self.run.side_effect = [
            cli_response([mr(scope=scope)], "X-Next-Page: 2"),
            cli_response([mr(2, scope, state="merged"), mr(3, scope)], "X-Next-Page: "),
        ]
        self.assertEqual(sync(self.db, "gitlab", scope), 2)
        self.assertEqual([r[2] for r in self.rows()], ["1", "3"])
        self.assertEqual(self.run.call_count, 2)
        for page, invocation in enumerate(self.run.call_args_list, 1):
            self.assertEqual(
                invocation.args[0],
                [
                    "glab",
                    "api",
                    "--hostname",
                    "gitlab.com",
                    "--method",
                    "GET",
                    "--include",
                    (
                        "projects/one%2Fsub%2Fproject/merge_requests?state=opened&scope=all"
                        f"&per_page=100&page={page}"
                    ),
                ],
            )
            self.assertNotIn(SECRET, str(invocation))
            self.assertNotIn("gh-secret", str(invocation))
            self.assertNotIn("example.invalid", str(invocation))

    def test_cli_errors_on_later_page_leave_scope_intact_and_hide_output(self):
        import_rows(self.db, "gitlab", REPO, [mr()])
        before = self.rows()
        for error in (
            cli_response({"message": SECRET}, status=403, code=1),
            cli_response([], f"Location: https://example.invalid/{SECRET}", status=302),
            cli_response([], "X-Next-Page: 9"),
            cli_response({"error": SECRET}),
            subprocess.CompletedProcess([], 0, stdout=SECRET.encode()),
            subprocess.TimeoutExpired(SECRET, 30),
            FileNotFoundError(SECRET),
        ):
            self.run.side_effect = [cli_response([mr(2)], "X-Next-Page: 2"), error]
            with self.subTest(error=error), self.assertRaises(ConnectorError) as caught:
                sync(self.db, "gitlab", REPO)
            self.assertNotIn(SECRET, str(caught.exception))
            self.assertEqual(self.rows(), before)

    def test_clickup_get_pages_status_filter_and_minimal_storage(self):
        connection = self.https.return_value
        connection.getresponse.side_effect = [
            https_response({"tasks": [task(description=SECRET)], "last_page": False}),
            https_response(
                {
                    "tasks": [
                        task(),
                        task("a2", date_updated=1767225600001, status={"type": "open"}),
                        task("a3", status={"type": "closed"}),
                        task("a4", status={"type": "done"}),
                        task("a5", archived=True),
                        task("a6", date_closed="123"),
                    ],
                    "last_page": True,
                }
            ),
        ]
        self.assertEqual(sync(self.db, "clickup", LIST), 2)
        self.assertEqual(
            self.rows(),
            [
                ("clickup", LIST, "a1", "A task", "https://app.clickup.com/t/a1", "1767225600000"),
                ("clickup", LIST, "a2", "A task", "https://app.clickup.com/t/a2", "1767225600001"),
            ],
        )
        self.assertEqual(self.https.call_args_list, [call("api.clickup.com", timeout=30)] * 2)
        self.assertEqual(
            connection.request.call_args_list,
            [
                call(
                    "GET",
                    f"/api/v2/list/{LIST}/task?archived=false&include_closed=false&page={i}",
                    headers={"Authorization": SECRET, "Accept": "application/json"},
                )
                for i in (0, 1)
            ],
        )
        self.assertEqual(connection.close.call_count, 2)
        self.assertNotIn(SECRET, "\n".join(self.db.iterdump()))
        self.run.assert_not_called()

    def test_clickup_full_page_without_last_flag(self):
        self.https.return_value.getresponse.side_effect = [
            https_response({"tasks": [task(str(i)) for i in range(100)]}),
            https_response({"tasks": []}),
        ]
        self.assertEqual(sync(self.db, "clickup", LIST), 100)
        self.assertEqual(self.https.call_count, 2)

    def test_clickup_fixture_checks_list_and_needs_no_token(self):
        self.env.pop("CLICKUP_TOKEN")
        rows = [task(list={"id": LIST}), task("finished", date_done="123")]
        self.assertEqual(import_rows(self.db, "clickup", LIST, rows), 1)
        with self.assertRaises(ValueError):
            import_rows(self.db, "clickup", LIST, [task("wrong", list={"id": "987"})])
        self.assertEqual(import_rows(self.db, "clickup", LIST, rows), 0)
        self.assertEqual([row[2] for row in self.rows()], ["a1"])
        self.https.assert_not_called()

    def test_clickup_missing_or_invalid_token(self):
        for token in (None, "", " ", "bad\r\nAuthorization: fake"):
            if token is None:
                self.env.pop("CLICKUP_TOKEN")
            else:
                self.env["CLICKUP_TOKEN"] = token
            with self.assertRaises(ConnectorError):
                sync(self.db, "clickup", LIST)
        self.https.assert_not_called()

    def test_clickup_no_redirect_or_partial_refresh(self):
        import_rows(self.db, "clickup", LIST, [task()])
        before = self.rows()
        connection = self.https.return_value
        for failure in (
            https_response(SECRET, 307),
            https_response(SECRET, 401),
            https_response({"err": SECRET, "tasks": []}),
            https_response({"tasks": [], "last_page": "false"}),
            https_response({}),
            https_response({"tasks": [task(status={})]}),
            TimeoutError(SECRET),
        ):
            connection.reset_mock()
            connection.getresponse.side_effect = [
                https_response({"tasks": [task("new")], "last_page": False}),
                failure,
            ]
            with self.subTest(failure=failure), self.assertRaises(ConnectorError) as caught:
                sync(self.db, "clickup", LIST)
            self.assertNotIn(SECRET, str(caught.exception))
            self.assertEqual(connection.request.call_count, 2)
            self.assertEqual(connection.close.call_count, 2)
            self.assertEqual(self.rows(), before)


class PublicGitLab(unittest.TestCase):
    def test_public_pages(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch("ork.connectors.http.client.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = ["2", ""]
            response.read.side_effect = [json.dumps([mr(1)]), json.dumps([mr(2)])]
            self.assertEqual(sync(db, "gitlab", REPO, public=True), 2)
            for request in connection.return_value.request.call_args_list:
                self.assertEqual(request.args[0], "GET")
                self.assertNotIn("Authorization", request.kwargs["headers"])
            response.status = 403
            with self.assertRaises(ConnectorError):
                sync(db, "gitlab", REPO, public=True)
            self.assertEqual(db.execute("SELECT count(*) FROM items").fetchone()[0], 2)
