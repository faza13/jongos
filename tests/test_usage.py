import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from ork.usage import _BLOCK, _TAIL, latest_usage, read_usage


def event(totals=None, limits=None, timestamp="2026-12-29T11:20:55.456Z"):
    return (
        json.dumps(
            {
                "type": "event_msg",
                "timestamp": timestamp,
                "payload": {
                    "type": "token_count",
                    "info": {"total_token_usage": totals, "last_token_usage": {"total_tokens": 99}},
                    "rate_limits": limits,
                },
            }
        )
        + "\n"
    )


class Usage(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(home)))
        self.root = home / "sessions"
        self.root.mkdir()
        self.log = self.root / "rollout-test.jsonl"

    def test_latest_cumulative_not_sum_or_last_turn(self):
        totals = {
            "total_tokens": 155,
            "input_tokens": 120,
            "cached_input_tokens": 100,
            "output_tokens": 35,
            "reasoning_output_tokens": 20,
        }
        primary = {"used_percent": 22.5, "window_minutes": 300, "resets_at": 1800000000}
        limits = {"limit_id": "codex", "primary": primary, "secondary": {"used_percent": 0}}
        self.log.write_text(event({"total_tokens": 100}) + event(totals, limits))
        snapshot = read_usage(self.log)
        self.assertEqual(
            snapshot,
            {
                **totals,
                "timestamp": "2026-12-29T11:20:55.456Z",
                "rate_limits": {
                    "primary": primary,
                    "secondary": {"used_percent": 0, "window_minutes": None, "resets_at": None},
                },
            },
        )
        self.assertEqual(latest_usage(), snapshot)

    def test_malformed_and_incomplete_events_do_not_hide_previous_record(self):
        self.log.write_bytes(
            event({"total_tokens": 0}).encode()
            + b'\xff"token_count"\n[]\n{"type":"event_msg","payload":["token_count"]}\n'
            + event().encode()
            + event({"total_tokens": 42}).replace("event_msg", "response_item").encode()
            + b'{"type":"event_msg","payload":{"type":"token_count"'
        )
        self.assertEqual(read_usage(self.log)["total_tokens"], 0)
        self.assertIsNone(latest_usage())

    def test_quota_only_event_does_not_erase_session_total(self):
        self.log.write_text(
            event({"total_tokens": 160})
            + event(None, {"primary": {"used_percent": 15}}, "2026-12-29T13:20:00Z")
        )
        self.assertIsNone(read_usage(self.log)["total_tokens"])
        row = read_usage(self.log, require_total=True)
        self.assertEqual(row["total_tokens"], 160)
        self.assertEqual(row["timestamp"], "2026-12-29T11:20:55.456Z")
        self.assertEqual(latest_usage()["rate_limits"]["primary"]["used_percent"], 15)

    def test_only_safe_numbers_and_valid_timestamp(self):
        self.log.write_text(
            event(
                {"input_tokens": "secret", "cached_input_tokens": -3, "output_tokens": False},
                {
                    "primary": {"used_percent": 22, "resets_at": "secret"},
                    "secondary": {"used_percent": float("nan")},
                    "credits": "secret",
                },
                timestamp="secret",
            )
        )
        row = read_usage(self.log)
        self.assertIsNone(row["timestamp"])
        self.assertIsNone(row["total_tokens"])
        self.assertIsNone(row["input_tokens"])
        self.assertIsNone(row["cached_input_tokens"])
        self.assertIsNone(row["output_tokens"])
        self.assertIsNone(row["rate_limits"]["secondary"])
        self.assertNotIn("secret", json.dumps(row))
        self.assertIsNone(latest_usage())

    def test_recovers_record_spanning_blocks_and_respects_read_cap(self):
        payload = event({"total_tokens": 25}).encode()
        self.log.write_bytes(b"prefix\n" + payload + b"x" * (_BLOCK - 7))
        self.assertEqual(read_usage(self.log)["total_tokens"], 25)
        self.log.write_bytes(payload + b"x" * _TAIL)
        with patch("ork.usage.os.pread", wraps=os.pread) as read:
            self.assertIsNone(read_usage(self.log))
        self.assertEqual(sum(call.args[1] for call in read.call_args_list), _TAIL)

    def test_latest_dated_codex_quota_across_logs(self):
        yesterday = self.root / (date.today() - timedelta(days=1)).strftime("%Y/%m/%d")
        yesterday.mkdir(parents=True)
        prev = yesterday / "rollout-prev.jsonl"
        prev.write_text(
            event(None, {"secondary": {"used_percent": 33}}, "2026-12-29T00:01:00Z")
            + event({"total_tokens": 18})
            + event({"total_tokens": 20}, {"limit_id": "other", "primary": {"used_percent": 40}})
        )
        self.log.write_text(
            event(None, {"primary": {"used_percent": 11}}, "2026-12-29T07:00:00+07:00")
        )
        os.utime(prev, (1, 1))
        self.assertEqual(read_usage(prev)["total_tokens"], 20)
        self.assertIsNone(read_usage(prev)["rate_limits"]["primary"])
        result = latest_usage()
        self.assertEqual(result["timestamp"], "2026-12-29T00:01:00Z")
        self.assertEqual(result["rate_limits"]["secondary"]["used_percent"], 33)
        self.assertIsNone(result["total_tokens"])

    def test_skip_unknown_files_symlinks_directories_and_pipes(self):
        self.assertIsNone(read_usage(self.log))
        source = self.root / "ignored.jsonl"
        source.write_text(event({"total_tokens": 88}, {"primary": {"used_percent": 15}}))
        self.log.symlink_to(source)
        self.assertIsNone(read_usage(self.log))
        self.assertIsNone(read_usage(source))
        pipe = self.root / "rollout-pipe.jsonl"
        os.mkfifo(pipe)
        self.assertIsNone(read_usage(pipe))
        folder = self.root / "rollout-folder.jsonl"
        folder.mkdir()
        self.assertIsNone(read_usage(folder))
        self.assertIsNone(latest_usage())

    def test_limit_global_sampling(self):
        for n in range(12):
            item = self.root / f"rollout-{n}.jsonl"
            item.write_text(event(None, {"primary": {"used_percent": 20}}) if n == 0 else "")
            os.utime(item, (n, n))
        self.assertIsNone(latest_usage())
