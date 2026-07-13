"""Subjective MCP server (stdio).

Exposes the ``subjective_control_lib`` ``SubjectiveControlService`` surface as
Model Context Protocol tools. This is a third thin adapter alongside
``subjective_cli`` (CLI) and ``subjective_pipeline_fastapi`` (HTTP): all three share the
same service object, so behaviour stays consistent across surfaces.

This server is single-user by design — it operates on one ``USERDATA_PATH``,
the same way ``subcli`` does. Multiuser scoping (per-user R2 prefixes via
Firebase tokens) lives in ``subjective_pipeline_fastapi`` and is intentionally not
replicated here; a remote, multiuser MCP transport can be layered on later.

Run it with::

    python -m subjective_mcp            # from this package with PYTHONPATH=src
    subjective-mcp                      # after `pip install -e subjective_mcp`

Configuration mirrors ``subcli``:

* ``SUBJECTIVE_MCP_PROJECT_ROOT`` — project root used to resolve config.
* ``SUBJECTIVE_MCP_CONFIG_PATH``  — explicit path to ``subjective.conf``.
* ``SUBJECTIVE_LEGACY_ROOT``      — optional legacy Subjective root.
"""

from __future__ import annotations

import functools
import os
import sys
from pathlib import Path
from typing import Any, Callable, TextIO, TypeVar

from mcp.server.fastmcp import FastMCP

from subjective_control import (
    SubjectiveControlError,
    SubjectiveControlService,
    load_subjective_control_config,
)

F = TypeVar("F", bound=Callable[..., Any])


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


@functools.lru_cache(maxsize=1)
def _service() -> SubjectiveControlService:
    """Build (and cache) the single control service this server operates on.

    Cached so every tool call reuses the same service instance, matching the
    process-lifetime model the CLI assumes.
    """
    project_root = Path(
        os.environ.get("SUBJECTIVE_MCP_PROJECT_ROOT", str(_repo_root()))
    ).resolve()
    config_path = os.environ.get("SUBJECTIVE_MCP_CONFIG_PATH") or str(
        project_root / "subjective.conf"
    )
    legacy_root = os.environ.get("SUBJECTIVE_LEGACY_ROOT")
    config = load_subjective_control_config(
        project_root=project_root,
        config_path=config_path,
        legacy_subjective_root=legacy_root,
    )
    return SubjectiveControlService(config)


def _guard(func: F) -> F:
    """Convert domain errors into structured tool results.

    ``SubjectiveControlError`` is the library's expected/user-facing failure
    type; surface it as ``{"ok": False, "error": ...}`` rather than a raw MCP
    exception so clients get a clean, actionable payload.
    """

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except SubjectiveControlError as exc:
            return {"ok": False, "error": str(exc)}

    return wrapper  # type: ignore[return-value]


def _parse_params(param: list[str] | None) -> dict[str, Any]:
    """Parse ``["key=value", ...]`` pairs into a dict (mirrors `subcli --param`)."""
    result: dict[str, Any] = {}
    for item in param or []:
        if "=" not in item:
            raise SubjectiveControlError(f"Invalid param '{item}'; expected key=value.")
        key, value = item.split("=", 1)
        result[key.strip()] = value.strip()
    return result


def build_server() -> FastMCP:
    mcp = FastMCP("subjective")

    # ------------------------------------------------------------------ config
    @mcp.tool()
    @_guard
    def get_config(key: str | None = None) -> Any:
        """Show resolved Subjective configuration. With `key`, return one value;
        otherwise return the full raw config mapping."""
        service = _service()
        if key:
            return {"key": key, "value": service.resolved_config_value(key)}
        return service.raw_config()

    # ------------------------------------------------------------- connections
    @mcp.tool()
    @_guard
    def list_connections() -> list[dict[str, Any]]:
        """List the user's configured data source connections."""
        return _service().list_connections()

    @mcp.tool()
    @_guard
    def search_connections(query: str) -> list[dict[str, Any]]:
        """Search configured connections by name/type/server."""
        return _service().search_connections(query)

    @mcp.tool()
    @_guard
    def list_connection_servers() -> list[dict[str, Any]]:
        """List servers known to the connection editor."""
        return _service().list_connection_servers()

    @mcp.tool()
    @_guard
    def list_connection_types() -> list[str]:
        """List available connection (data source) type names."""
        return _service().list_connection_types()

    @mcp.tool()
    @_guard
    def create_connection(
        name: str,
        datasource: str,
        server: str = "localhost",
        params: list[str] | None = None,
        start_at_startup: bool = False,
    ) -> dict[str, Any]:
        """Create a connection. `params` are `key=value` strings merged into the
        connection record (matches `subcli connection create --param`)."""
        return _service().create_connection(
            name,
            datasource,
            server=server,
            params=_parse_params(params),
            start_at_startup=start_at_startup,
        )

    @mcp.tool()
    @_guard
    def start_connection(name: str, timeout: int = 120) -> dict[str, Any]:
        """Start a configured connection (launches the data source process)."""
        return _service().start_connection(name, timeout=timeout)

    @mcp.tool()
    @_guard
    def stop_connection(name: str) -> dict[str, Any]:
        """Stop a running connection."""
        return _service().stop_connection(name)

    @mcp.tool()
    @_guard
    def delete_connection(name: str) -> dict[str, Any]:
        """Delete a configured connection."""
        return _service().delete_connection(name)

    # -------------------------------------------------------------- datasources
    @mcp.tool()
    @_guard
    def list_datasource_types() -> list[str]:
        """List data source type names available to the manager."""
        return _service().list_datasource_types()

    @mcp.tool()
    @_guard
    def list_datasource_plugins() -> list[dict[str, Any]]:
        """List installed data source plugins."""
        return _service().list_datasource_plugins()

    @mcp.tool()
    @_guard
    def datasource_metadata(class_name: str) -> dict[str, Any]:
        """Return metadata (ports, schema, icon info) for a data source class."""
        return _service().datasource_metadata(class_name)

    @mcp.tool()
    @_guard
    def install_datasource(name: str) -> dict[str, Any]:
        """Install a data source plugin by name."""
        return _service().install_datasource(name)

    @mcp.tool()
    @_guard
    def remove_datasource(name: str) -> dict[str, Any]:
        """Remove an installed data source plugin by name."""
        return _service().remove_datasource(name)

    # ---------------------------------------------------------------- pipelines
    @mcp.tool()
    @_guard
    def list_pipelines() -> list[dict[str, Any]]:
        """List saved pipelines."""
        return _service().list_pipelines()

    @mcp.tool()
    @_guard
    def show_pipeline(name: str) -> dict[str, Any]:
        """Show a single pipeline's document/summary."""
        return _service().show_pipeline(name)

    @mcp.tool()
    @_guard
    def create_pipeline(name: str) -> dict[str, Any]:
        """Create a new empty pipeline."""
        return _service().create_pipeline(name)

    @mcp.tool()
    @_guard
    def delete_pipeline(name: str) -> dict[str, Any]:
        """Delete a pipeline."""
        return _service().delete_pipeline(name)

    @mcp.tool()
    @_guard
    def run_pipeline(name: str) -> dict[str, Any]:
        """Run a pipeline."""
        return _service().run_pipeline(name)

    @mcp.tool()
    @_guard
    def stop_pipeline(name: str) -> dict[str, Any]:
        """Stop a running pipeline."""
        return _service().stop_pipeline(name)

    @mcp.tool()
    @_guard
    def list_pipeline_executions(name: str | None = None) -> dict[str, Any]:
        """List pipeline executions, optionally filtered to one pipeline."""
        return _service().list_pipeline_executions(name)

    # ------------------------------------------------------------------ plugins
    @mcp.tool()
    @_guard
    def list_plugins() -> list[dict[str, Any]]:
        """List plugins known to the registry."""
        return _service().list_plugins()

    @mcp.tool()
    @_guard
    def list_installed_plugins() -> list[dict[str, Any]]:
        """List installed plugins."""
        return _service().list_installed_plugins()

    @mcp.tool()
    @_guard
    def search_plugins(query: str) -> list[dict[str, Any]]:
        """Search the plugin registry."""
        return _service().search_plugins(query)

    @mcp.tool()
    @_guard
    def plugin_info(name: str) -> dict[str, Any]:
        """Show details for a single plugin."""
        return _service().plugin_info(name)

    @mcp.tool()
    @_guard
    def install_plugin(name: str) -> dict[str, Any]:
        """Install a plugin by name."""
        return _service().install_plugin(name)

    @mcp.tool()
    @_guard
    def uninstall_plugin(name: str) -> dict[str, Any]:
        """Uninstall a plugin by name."""
        return _service().uninstall_plugin(name)

    @mcp.tool()
    @_guard
    def reload_plugins() -> dict[str, Any]:
        """Reload the plugin registry from disk/manager."""
        return _service().reload_plugins()

    # ------------------------------------------------------------------ context
    @mcp.tool()
    @_guard
    def search_context(query: str, connection: str | None = None) -> list[dict[str, Any]]:
        """Search the context index, optionally scoped to one connection."""
        return _service().search_context(query, connection=connection)

    @mcp.tool()
    @_guard
    def rebuild_context_index() -> dict[str, Any]:
        """Rebuild the context search index."""
        return _service().rebuild_context_index()

    @mcp.tool()
    @_guard
    def context_index_status() -> dict[str, Any]:
        """Report context index status (size, freshness)."""
        return _service().context_index_status()

    # --------------------------------------------------------------------- logs
    @mcp.tool()
    @_guard
    def log_sources(limit: int | None = None, offset: int = 0) -> dict[str, Any]:
        """List available log sources/files."""
        return _service().log_sources(limit=limit, offset=offset)

    @mcp.tool()
    @_guard
    def query_logs(
        connection: str | None = None,
        process: str | None = None,
        source: str | None = None,
        search: str | None = None,
        regex: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        page: int = 1,
        page_size: int | None = None,
    ) -> dict[str, Any]:
        """Query logs with optional filters and pagination. Only non-empty
        filters are applied."""
        filters: dict[str, Any] = {"page": page}
        if page_size is not None:
            filters["page_size"] = page_size
        for key, value in (
            ("connection", connection),
            ("process", process),
            ("source", source),
            ("search", search),
            ("regex", regex),
            ("start_date", start_date),
            ("end_date", end_date),
        ):
            if value not in (None, ""):
                filters[key] = value
        return _service().query_logs(**filters)

    @mcp.tool()
    @_guard
    def logs_chart_data(
        connection: str | None = None,
        process: str | None = None,
        source: str | None = None,
        search: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        """Return aggregated log chart data for the given filters."""
        filters: dict[str, Any] = {}
        for key, value in (
            ("connection", connection),
            ("process", process),
            ("source", source),
            ("search", search),
            ("start_date", start_date),
            ("end_date", end_date),
        ):
            if value not in (None, ""):
                filters[key] = value
        return _service().logs_chart_data(**filters)

    # ------------------------------------------------------------------ service
    @mcp.tool()
    @_guard
    def service_status() -> dict[str, Any]:
        """Report local service status (Redis, manager, running data sources)."""
        return _service().service_status()

    @mcp.tool()
    @_guard
    def start_local_service() -> dict[str, Any]:
        """Start the local Subjective service (Redis + DataSourceManager)."""
        return _service().start_local_service()

    @mcp.tool()
    @_guard
    def stop_local_service() -> dict[str, Any]:
        """Stop the local Subjective service."""
        return _service().stop_local_service()

    return mcp


class _StdoutToStderrShim:
    """Route stray ``print()`` output to stderr while keeping fd-1 for MCP.

    The MCP stdio transport writes JSON-RPC to ``sys.stdout.buffer`` (the raw
    fd-1 binary stream). Meanwhile ``subjective_control_lib`` / BBConfig emit
    human-readable lines via ``print()`` at config-load time, which would
    corrupt that protocol stream. This shim forwards text writes (``print``) to
    stderr but exposes the *original* ``buffer`` so the transport still owns
    fd 1.
    """

    def __init__(self, real_stdout: TextIO, err: TextIO) -> None:
        self.buffer = real_stdout.buffer  # JSON-RPC channel (real fd 1)
        self._err = err

    def write(self, data: str) -> int:
        return self._err.write(data)

    def flush(self) -> None:
        self._err.flush()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._err, name)


def main() -> int:
    """Console-script / module entry point. Serves MCP over stdio.

    Installs a stdout shim first so the protocol stream stays clean, then
    eagerly builds the service so configuration errors surface at startup.
    """
    sys.stdout = _StdoutToStderrShim(sys.__stdout__, sys.stderr)  # type: ignore[assignment]
    _service()
    build_server().run()
    return 0
