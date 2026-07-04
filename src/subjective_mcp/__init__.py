"""Subjective MCP server package.

A thin Model Context Protocol (stdio) adapter over ``subjective_control_lib``,
mirroring the ``subjective_cli`` (``subcli``) adapter. It exposes the same
``SubjectiveControlService`` surface as MCP tools so LLM clients can drive the
local Subjective stack (connections, datasources, pipelines, plugins, context,
logs, service lifecycle).
"""

from .server import build_server, main

__all__ = ["build_server", "main"]
