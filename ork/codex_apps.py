"""Use Codex's own connected apps in an ephemeral stdio session, without a model turn."""

import json
import os
import re
import select
import subprocess
import time
from pathlib import Path

from .connectors import ConnectorError

PROVIDERS = {
    "gitlab": (
        "gitlab.get_current_user",
        "gitlab.list_merge_requests",
        "gitlab.list_project_merge_requests",
    ),
    "clickup": ("clickup.clickup_filter_tasks",),
    "github": ("github.search_prs",),
}
ALLOWED = frozenset(name for group in PROVIDERS.values() for name in group)
_MAX_MESSAGE = 32 * 1024 * 1024


class DailyLimit(ConnectorError):
    def __init__(self, until):
        self.until = until
        super().__init__("Kuota harian MCP ClickUp habis.")


def quota_until(response):
    """Only extract the delay from a provider error. Never forward its contents."""
    for block in response.get("content", []):
        if not isinstance(block, dict):
            continue
        text = str(block.get("text", ""))[:4096]
        if "daily mcp limit reached" not in text.lower():
            continue
        delay = re.search(r"try again in\s+(?:(\d{1,2})h\s*)?(?:(\d{1,2})m)?", text, re.IGNORECASE)
        minutes = (int(delay[1] or 0) * 60 + int(delay[2] or 0)) if delay else 0
        return int(time.time()) + (min(minutes or 30, 1440) + 1) * 60
    return None


class Apps:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.process = None
        self.buf = bytearray()
        self.sequence = 0
        self.catalog = {}
        self.tid = None

    def __enter__(self):
        try:
            self.start()
            return self
        except (
            OSError,
            ValueError,
            TypeError,
            LookupError,
            AttributeError,
            subprocess.SubprocessError,
            ConnectorError,
        ) as e:
            self.close()
            if isinstance(e, ConnectorError):
                raise
            raise ConnectorError(
                "Codex Apps tidak siap. Periksa instalasi dan login Codex."
            ) from None

    def __exit__(self, *exc):
        self.close()

    def close(self):
        p = self.process
        if p is None:
            return
        p.stdin.close()
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        finally:
            p.stdout.close()
            self.process = None

    def start(self):
        args = ["codex", "--disable", "plugins", "--disable", "multi_agent"]
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "GITLAB_TOKEN",
                "GITLAB_ACCESS_TOKEN",
                "CLICKUP_TOKEN",
                "GH_TOKEN",
                "GITHUB_TOKEN",
            }
        }
        inventory = subprocess.check_output(
            [*args, "mcp", "list", "--json"],
            cwd=self.folder,
            env=env,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        for item in json.loads(inventory):
            name = item["name"]
            if item["enabled"] and name != "codex_apps":
                if not re.fullmatch(r"[\w-]+", name):
                    raise ConnectorError("Nama server MCP tidak valid")
                args += ["-c", f"mcp_servers.{name}.enabled=false"]
        self.process = subprocess.Popen(
            [*args, "app-server", "--stdio"],
            cwd=self.folder,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        self.rpc(
            "initialize",
            clientInfo={"name": "ork", "version": "1.7.0"},
            capabilities={"experimentalApi": True, "explicitGatewayOauth": True},
        )
        self.send({"method": "initialized"})
        thread = self.rpc("thread/start", ephemeral=True, sandbox="read-only", cwd=str(self.folder))
        self.tid = thread["thread"]["id"]
        cursor = None
        for _ in range(20):
            info = self.rpc(
                "mcpServerStatus/list",
                threadId=self.tid,
                serverName="codex_apps",
                detail="toolsAndAuthOnly",
                cursor=cursor,
            )
            for server in info["data"]:
                if server["name"] == "codex_apps" and not server.get("toolsError"):
                    self.catalog.update({k: v for k, v in server["tools"].items() if k in ALLOWED})
            cursor = info.get("nextCursor")
            if not cursor:
                break
        if not self.catalog:
            raise ConnectorError(
                "Codex Apps tidak tersedia. Periksa koneksi GitLab atau ClickUp di Codex."
            )

    def send(self, msg):
        raw = (json.dumps({"jsonrpc": "2.0", **msg}) + "\n").encode()
        while raw:
            n = self.process.stdin.write(raw)
            if not n:
                raise ConnectorError("Koneksi ke Codex terputus")
            raw = raw[n:]

    def rpc(self, method, **params):
        self.sequence += 1
        self.send({"id": self.sequence, "method": method, "params": params})
        deadline = time.monotonic() + 60
        stream = self.process.stdout
        while time.monotonic() < deadline:
            if b"\n" not in self.buf:
                if not select.select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
                    break
                chunk = os.read(stream.fileno(), 65536)
                if not chunk:
                    raise ConnectorError("Codex menutup koneksi MCP")
                self.buf.extend(chunk)
                if len(self.buf) > _MAX_MESSAGE:
                    raise ConnectorError("Respons Codex terlalu besar")
                continue
            line, _, self.buf = self.buf.partition(b"\n")
            reply = json.loads(line)
            if "method" in reply:
                if "id" in reply:
                    raise ConnectorError(
                        "Codex memerlukan tindakan pengguna. Periksa koneksi aplikasi di Codex."
                    )
                continue
            if reply.get("id") != self.sequence:
                continue
            if "error" in reply or not isinstance(reply.get("result"), dict):
                raise ConnectorError(
                    f"Codex menolak {method}. Periksa versi CLI dan koneksi aplikasi."
                )
            return reply["result"]
        raise ConnectorError(f"Waktu tunggu {method} habis. Data sebelumnya dipertahankan.")

    def read(self, name, **params):
        tool = self.catalog.get(name) or {}
        flags = tool.get("annotations") or {}
        if (
            name not in ALLOWED
            or flags.get("readOnlyHint") is not True
            or flags.get("destructiveHint")
        ):
            raise ConnectorError(f"Alat baca {name} tidak tersedia. Periksa koneksi Codex Apps.")
        response = self.rpc(
            "mcpServer/tool/call",
            threadId=self.tid,
            server="codex_apps",
            tool=name,
            arguments=params,
        )
        data = response.get("structuredContent")
        if response.get("isError") and name == "clickup.clickup_filter_tasks":
            until = quota_until(response)
            if until:
                raise DailyLimit(until)
        if response.get("isError") or not isinstance(data, dict):
            raise ConnectorError(
                f"Gagal membaca {name}. Periksa koneksi dan akses cakupan di Codex."
            )
        return data
