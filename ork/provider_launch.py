"""Session-specific launch arguments for Claude Code and Antigravity CLI."""

import json

from .common import need


def options(s, a, config):
    from . import hc

    provider = config["provider"]
    need(provider in ("claude", "agy"), "Penyedia agen tidak didukung.")
    result = ["--dangerously-skip-permissions"]
    for key in ("model", "effort"):
        if config.get(key):
            result.extend(["--" + key, config[key]])
    if provider == "claude":
        # Claude's --mcp-config is variadic. End it before appending the prompt.
        servers = {"mcpServers": hc.mcp_servers(s, a)}
        return [*result, "--mcp-config", json.dumps(servers, ensure_ascii=False), "--"]
    # Keep HC_TERMINAL_ID bound to this terminal instead of a shared daemon.
    return [*result, "--no-server"]
