"""OpenAPI MCP server package.

Exposes a directory of OpenAPI specifications as MCP tools:
- list_apis: enumerate loaded APIs
- search: paginated search of operations within an API
- get_endpoint_details: full operation detail (with $ref resolution)
"""

from openapi_mcp.config import Settings
from openapi_mcp.catalog import SpecCatalog
from openapi_mcp.models import (
    ApiSummary,
    EndpointDetail,
    OperationSummary,
    SearchResult,
)

__all__ = [
    "ApiSummary",
    "EndpointDetail",
    "OperationSummary",
    "SearchResult",
    "Settings",
    "SpecCatalog",
]

__version__ = "0.1.0"
