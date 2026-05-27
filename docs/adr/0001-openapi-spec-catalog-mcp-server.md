# ADR 0001: OpenAPI spec catalog exposed as an MCP server

## Status

Accepted (2026-05-27)

## Context

We need a way for MCP-capable clients (Cursor, Claude Desktop, automation agents) to browse and query a **local collection** of OpenAPI 3.x and Swagger 2.0 documents without calling live HTTP APIs or embedding entire specs in the model context.

Constraints and goals:

- Specs live on disk in a folder the server can read; the path must be configurable for different machines and environments.
- Clients should discover APIs, search operations, and fetch full endpoint detail through a small, predictable tool surface.
- Large spec collections must start quickly; resolving every `$ref` at load time is too expensive.
- The server must integrate with local MCP clients (stdio) and optionally support remote access (HTTP).
- Operators need repeatable configuration (`.env`, wrapper scripts) without editing client-specific JSON for every variable.

Alternatives considered:

| Approach | Why not chosen |
| --- | --- |
| **Expose raw spec files as MCP resources** | Forces clients to parse OpenAPI themselves; poor ergonomics for search and pagination. |
| **Wrap a live API gateway / mock server** | Requires running services and network; out of scope for offline spec review. |
| **Single “dump entire spec” tool** | Blows context windows; no incremental discovery. |
| **TypeScript MCP SDK** | Valid option; Python was chosen for fast iteration, strong YAML/JSON ecosystem, and official `mcp` SDK with FastMCP. |
| **Full OpenAPI validator (e.g. strict lint at load)** | Slow and brittle for heterogeneous real-world folders; we prefer best-effort load with skip-on-error. |

## Decision

Build a **Python MCP server** (`openapi-mcp`) using the official [`mcp`](https://github.com/modelcontextprotocol/python-sdk) package and **FastMCP**, backed by an in-memory **`SpecCatalog`** built at startup from `OPENAPI_SPECS_DIR`.

### Tool surface

Expose exactly three MCP tools:

1. **`list_apis`** — summaries of each loaded document (`api_id`, title, version, tags, servers, operation count).
2. **`search`** — paginated, filterable operation search within one `api_id` (`query`, `method`, `tag`, `limit`, `offset`).
3. **`get_endpoint_details`** — full operation detail for one `api_id` + `operation_id`, with `$ref` resolution.

This models a **catalog → search → detail** workflow that matches how humans and agents explore APIs.

### Catalog and indexing

- On startup, scan `OPENAPI_SPECS_DIR` for `*.json`, `*.yaml`, `*.yml` (non-recursive by default).
- Parse with `yaml.safe_load` (JSON-compatible).
- Derive **`api_id`** from the file stem; suffix on collision.
- Index each HTTP operation with **`operation_id`** from the spec, or a deterministic fallback: `<method>_<sanitized_path>` when missing.
- Sort operations by `(path, method)` for stable pagination.
- **Skip** files that fail to parse; log and continue so one bad spec does not prevent startup.

### Reference resolution

Resolve `$ref` **only** when `get_endpoint_details` is called, using `jsonref` against a `file://` base URI for the spec file. Indexing and search operate on unresolved operation metadata to keep startup fast.

### Search and pagination

- Filters are ANDed: optional case-insensitive substring `query` (operationId, path, method, summary, description), optional `method`, optional exact `tag`.
- Return a **`SearchResult`** envelope: `items`, `total`, `limit`, `offset`, `next_offset`.
- Clamp `limit` to `[1, 200]`; default `50`.

### Configuration

Resolve settings in precedence order:

1. CLI flags  
2. Process environment  
3. `.env` file (`python-dotenv`, `override=False`)

Required: `OPENAPI_SPECS_DIR`. Optional: transport, HTTP host/port/path, explicit env file path.

Provide `.env.example` and `scripts/run-dev.sh` for consistent local launches.

### Transport

- **Default: stdio** — required for Cursor / Claude Desktop; log to **stderr** so stdout remains the MCP wire protocol.
- **Optional: Streamable HTTP** — `mcp.run(transport="streamable-http")` with bind settings from config; default host `127.0.0.1` (no built-in auth).

### Module layout

| Module | Responsibility |
| --- | --- |
| `config.py` | Settings, argparse, dotenv |
| `catalog.py` | Load, index, lookup, lazy `$ref` detail |
| `search.py` | Filter + paginate operations |
| `models.py` | Pydantic response shapes |
| `server.py` | FastMCP tool registration |
| `__main__.py` | CLI entry, logging, transport selection |

## Consequences

### Positive

- Small, teachable tool API; clients do not need OpenAPI expertise to browse specs.
- Fast startup on large folders; heavy `$ref` work is pay-per-detail-call.
- Works locally (stdio) and over HTTP without separate codebases.
- Configuration is reproducible across machines via `.env` and wrapper scripts.
- Typed pydantic models give MCP clients JSON schemas for tool outputs.

### Negative

- **No hot reload** — specs are read once at startup; file changes require a restart.
- **No HTTP authentication** — operators must bind to localhost or add a reverse proxy.
- **Best-effort parsing** — invalid or partial specs may be silently skipped; no central validation report.
- **Incomplete Swagger 2.0 support** — server URLs are inferred from `host` / `basePath` / `schemes`; edge cases may differ from OpenAPI 3.
- **Circular `$ref`** — `jsonref` may leave unresolved proxies at the cycle; callers must tolerate partial trees.
- **Non-recursive directory scan by default** — nested spec folders are ignored unless `recursive=True` is used when constructing `SpecCatalog`.

### Follow-up (out of scope for v0.1)

- File watching and catalog refresh without restart.
- Recursive spec discovery as a configuration flag.
- Optional strict validation mode (report all load errors).
- OAuth or API-key protection for the HTTP transport.
- MCP resources exposing raw spec files for clients that want the full document.

## References

- [Model Context Protocol](https://modelcontextprotocol.io)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [OpenAPI Specification](https://spec.openapis.org/oas/latest.html)
- Implementation: `src/openapi_mcp/`
