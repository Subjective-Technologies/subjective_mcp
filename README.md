# subjective_mcp

A [Model Context Protocol](https://modelcontextprotocol.io) (MCP) **stdio** server
for Subjective. It is a thin adapter over `subjective_control_lib`, alongside the
`subjective_cli` (`subcli`) and `subjective_pipeline_fastapi` adapters — all three drive the
same `SubjectiveControlService`, so behaviour is consistent across surfaces.

An MCP client (Cursor, Claude Desktop, etc.) launches this server as a subprocess
and gets tools to drive the local Subjective stack: connections, datasources,
pipelines, plugins, context search, logs, and service lifecycle.

## Scope: single-user (by design)

This server operates on **one** `USERDATA_PATH`, exactly like `subcli`. The
multiuser model (per-user R2 prefixes resolved from Firebase bearer tokens) lives
in `subjective_pipeline_fastapi` and is intentionally not duplicated here. A remote,
multiuser MCP transport (Streamable HTTP) can be layered on later — the tool
definitions in `server.py` are transport-agnostic and would be reused.

## Install

From the repository root:

```bash
python -m pip install -r requirements-mcp-stack.txt
```

Or editable, just this package (assuming sibling deps are already installed):

```bash
python -m pip install -e subjective_mcp
```

## Run

```bash
# As an installed console script
subjective-mcp

# Or as a module (from this folder, with sources on the path)
PYTHONPATH=src python -m subjective_mcp
```

The server speaks MCP over **stdio**; it has no stdout chatter of its own and is
meant to be spawned by an MCP client rather than run interactively.

## Configuration

Mirrors `subcli`:

| Env var | Purpose | Default |
| --- | --- | --- |
| `SUBJECTIVE_MCP_PROJECT_ROOT` | Project root used to resolve config | this package directory |
| `SUBJECTIVE_MCP_CONFIG_PATH` | Explicit path to `subjective.conf` | `${PROJECT_ROOT}/subjective.conf` |
| `SUBJECTIVE_LEGACY_ROOT` | Optional legacy Subjective root | unset |

## Register with an MCP client

### Cursor (`.cursor/mcp.json`) or Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "subjective": {
      "command": "subjective-mcp",
      "env": {
        "SUBJECTIVE_MCP_CONFIG_PATH": "/absolute/path/to/subjective_v2/subjective_mcp/subjective.conf"
      }
    }
  }
}
```

If you did not install the console script, use the module form instead:

```json
{
  "mcpServers": {
    "subjective": {
      "command": "python",
      "args": ["-m", "subjective_mcp"],
      "env": {
        "PYTHONPATH": "/absolute/path/to/subjective_v2/subjective_mcp/src"
      }
    }
  }
}
```

## Tools

| Group | Tools |
| --- | --- |
| Config | `get_config` |
| Connections | `list_connections`, `search_connections`, `list_connection_servers`, `list_connection_types`, `create_connection`, `start_connection`, `stop_connection`, `delete_connection` |
| Datasources | `list_datasource_types`, `list_datasource_plugins`, `datasource_metadata`, `install_datasource`, `remove_datasource` |
| Pipelines | `list_pipelines`, `show_pipeline`, `create_pipeline`, `delete_pipeline`, `run_pipeline`, `stop_pipeline`, `list_pipeline_executions` |
| Plugins | `list_plugins`, `list_installed_plugins`, `search_plugins`, `plugin_info`, `install_plugin`, `uninstall_plugin`, `reload_plugins` |
| Context | `search_context`, `rebuild_context_index`, `context_index_status` |
| Logs | `log_sources`, `query_logs`, `logs_chart_data` |
| Service | `service_status`, `start_local_service`, `stop_local_service` |

> Note: starting/stopping a **data source** is done via `start_connection` /
> `stop_connection` on its connection, matching the modern `subcli` behaviour.

Domain errors (`SubjectiveControlError`) are returned as
`{"ok": false, "error": "..."}` rather than raised, so clients get a clean payload.
