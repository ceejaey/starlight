# Starlight: OpenAPI MCP Server

A [Model Context Protocol](https://modelcontextprotocol.io) server that exposes
a local directory of OpenAPI (or Swagger 2.0) documents to MCP-aware clients
such as Cursor and Claude Desktop.

It loads every `*.json`, `*.yaml`, and `*.yml` file from a configurable folder
and offers three tools:

| Tool | Purpose |
| --- | --- |
| `list_apis` | Enumerate the loaded APIs (id, title, version, server URLs, tag union, operation count). |
| `search` | Paginated search of operations within one API, filtered by free-text query, HTTP method, and/or tag. |
| `get_endpoint_details` | Full operation detail (with `$ref` references resolved) for a given `api_id` + `operation_id`. |

The server can run over either **stdio** (default; for local MCP clients like
Cursor) or **Streamable HTTP** (for networked deployments).

## Requirements

- Python 3.10 or newer.

## Install

```bash
git clone <this-repo>
cd <this-repo>
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

This exposes both `python -m openapi_mcp` and the `openapi-mcp` console script.

## Configure

Copy `.env.example` to `.env` and edit at least `OPENAPI_SPECS_DIR`:

```bash
cp .env.example .env
$EDITOR .env
```

Settings are resolved from CLI flags, then process env, then a `.env` file (in
that order of precedence). The full set of variables:

| Variable | Default | Description |
| --- | --- | --- |
| `OPENAPI_SPECS_DIR` | _(required)_ | Absolute path to the folder containing your spec files. |
| `OPENAPI_MCP_TRANSPORT` | `stdio` | `stdio` or `http`. |
| `OPENAPI_MCP_HOST` | `127.0.0.1` | Bind host for the HTTP transport. |
| `OPENAPI_MCP_PORT` | `8000` | Bind port for the HTTP transport. |
| `OPENAPI_MCP_PATH` | `/mcp` | Mount path for the HTTP transport. |
| `OPENAPI_MCP_ENV_FILE` | `./.env` (if present) | Path to a `.env` file to load at startup. |

## Run

### stdio (for Cursor / Claude Desktop)

```bash
python -m openapi_mcp
```

Cursor `mcp.json` snippet:

```json
{
  "mcpServers": {
    "openapi": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "openapi_mcp"],
      "env": {
        "OPENAPI_SPECS_DIR": "/absolute/path/to/openapi/specs"
      }
    }
  }
}
```

### Streamable HTTP

```bash
python -m openapi_mcp --transport http --port 8000
```

Then point any MCP HTTP client at `http://127.0.0.1:8000/mcp`.

### Convenience launcher

`scripts/run-dev.sh` reads `./.env` (or a specified file) and runs the server
with the same configuration every time:

```bash
./scripts/run-dev.sh                # uses ./.env
./scripts/run-dev.sh ./envs/dev.env # uses a specific env file
```

## Tool reference

### `list_apis() -> ApiSummary[]`

Returns one summary per loaded spec. Each summary has:

- `api_id` — derived from the filename stem; use this for the other tools.
- `title`, `version`, `description`, `openapi_version`.
- `source_path` — absolute path on disk.
- `num_operations`, `tags`, `servers`.

### `search(api_id, query?, method?, tag?, limit=50, offset=0) -> SearchResult`

Filters operations within one API:

- `query` — case-insensitive substring match against `operationId`, `path`,
  `method`, `summary`, and `description`.
- `method` — HTTP method filter (e.g. `"GET"`, `"POST"`); case-insensitive.
- `tag` — exact-match tag filter.

Pagination:

- `limit` — page size (default 50, clamped to `[1, 200]`).
- `offset` — zero-based offset into the filtered result set.

The returned envelope contains `items`, `total`, `limit`, `offset`, and
`next_offset` (null when no more pages remain). Results are deterministically
ordered by `(path, method)` so paging is stable across calls.

### `get_endpoint_details(api_id, operation_id) -> EndpointDetail`

Returns the operation's `summary`, `description`, `tags`, merged `parameters`
(path-level + operation-level), `request_body`, `responses`, `security`,
`deprecated` flag, and effective server URLs. All `$ref` pointers are resolved.

## Tests

```bash
pytest
```

## Documentation

Architecture decisions and design rationale are recorded in [docs/](docs/):

- [ADR 0001: OpenAPI spec catalog exposed as an MCP server](docs/adr/0001-openapi-spec-catalog-mcp-server.md)
