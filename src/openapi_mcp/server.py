"""FastMCP server wiring for the OpenAPI MCP server.

`build_server(catalog)` returns a configured `FastMCP` instance with the three
tools registered against the supplied `SpecCatalog`.
"""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from openapi_mcp.catalog import CatalogError, SpecCatalog
from openapi_mcp.models import (
    ApiSummary,
    EndpointDetail,
    SearchResult,
)
from openapi_mcp.search import DEFAULT_LIMIT, search_operations


logger = logging.getLogger(__name__)


SERVER_NAME = "openapi-catalog"
SERVER_INSTRUCTIONS = (
    "Browse a local collection of OpenAPI specifications. "
    "Start with `list_apis` to discover loaded specs, then use `search` to "
    "find operations within a chosen API, and `get_endpoint_details` to fetch "
    "full operation details (with $ref resolution)."
)


def build_server(
    catalog: SpecCatalog,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    streamable_http_path: str = "/mcp",
) -> FastMCP:
    """Create a FastMCP server bound to the given catalog.

    `host`, `port`, and `streamable_http_path` are only used when the server is
    run with the streamable-http transport. They are accepted unconditionally
    so the same instance can be configured either way.
    """

    mcp = FastMCP(
        SERVER_NAME,
        instructions=SERVER_INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=streamable_http_path,
    )

    @mcp.tool()
    def list_apis() -> list[ApiSummary]:
        """List all OpenAPI documents loaded from the configured specs directory.

        Returns a summary for each API including its `api_id` (use this as the
        key for the other tools), title, version, OpenAPI/Swagger version,
        operation count, declared servers, and the union of tags used across
        its operations.
        """
        return catalog.list_apis()

    @mcp.tool()
    def search(
        api_id: str,
        query: str | None = None,
        method: str | None = None,
        tag: str | None = None,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
    ) -> SearchResult:
        """Search the operations of a single API with pagination.

        Filters (all optional, ANDed together):
        - `query`: case-insensitive substring match against operationId, path,
          method, summary, and description.
        - `method`: HTTP method filter (e.g. "GET", "POST"). Case-insensitive.
        - `tag`: exact-match OpenAPI tag filter.

        Pagination:
        - `limit`: page size (default 50, clamped to [1, 200]).
        - `offset`: zero-based offset into the filtered result set.

        Returns a `SearchResult` envelope with `items`, `total`, `limit`,
        `offset`, and `next_offset` (null when there are no more pages).
        Results are sorted by (path, method) so paging is stable.
        """
        try:
            return search_operations(
                catalog,
                api_id,
                query=query,
                method=method,
                tag=tag,
                limit=limit,
                offset=offset,
            )
        except CatalogError as exc:
            raise ValueError(str(exc)) from exc

    @mcp.tool()
    def get_endpoint_details(api_id: str, operation_id: str) -> EndpointDetail:
        """Return the full details of one operation, with $ref pointers resolved.

        Use `list_apis` to find a valid `api_id` and `search` to find a valid
        `operation_id`. The returned `EndpointDetail` includes parameters
        (merged from path-level + operation-level), request body, responses,
        security requirements, deprecation, and effective server URLs.
        """
        try:
            return catalog.get_endpoint_detail(api_id, operation_id)
        except CatalogError as exc:
            raise ValueError(str(exc)) from exc

    return mcp
