"""MCP server for AI Adoption Radar.

A minimal Model Context Protocol server (stdio transport) exposing a few tools
over :class:`adoption_radar.RadarService`. The server object lives in
:mod:`mcp_server.server`.
"""

from .server import build_server, mcp

__all__ = ["build_server", "mcp"]
