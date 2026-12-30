"""Launch options for callers that use the current Herdr MCP configuration."""

from . import hc, provider_args


def options(s, a, config):
    return provider_args.options(s, a, config, hc.mcp_servers)
