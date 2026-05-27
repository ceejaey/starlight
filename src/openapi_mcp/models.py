"""Pydantic models returned by the MCP tools.

These shapes are intentionally small and JSON-friendly so they serialize cleanly
across the MCP protocol and produce useful JSON schemas for tool clients.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    """Base model that allows extra fields to round-trip when needed."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class ApiSummary(_Model):
    """High-level summary of a single OpenAPI document."""

    api_id: str = Field(description="Stable identifier derived from the spec filename.")
    title: str = Field(description="`info.title` from the OpenAPI document.")
    version: str = Field(description="`info.version` from the OpenAPI document.")
    description: str | None = Field(
        default=None, description="`info.description` if present."
    )
    openapi_version: str | None = Field(
        default=None,
        description='The `openapi` or `swagger` version string (e.g. "3.0.3", "2.0").',
    )
    source_path: str = Field(
        description="Absolute path to the spec file on disk."
    )
    num_operations: int = Field(
        ge=0, description="Total number of operations discovered in the spec."
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Union of all tags used across operations in this API.",
    )
    servers: list[str] = Field(
        default_factory=list,
        description="Server base URLs declared at the top level of the spec.",
    )


class OperationSummary(_Model):
    """Compact reference to a single operation, suitable for search results."""

    api_id: str
    operation_id: str = Field(
        description=(
            "The OpenAPI operationId if present, else a synthesized id "
            'of the form "<method>_<sanitized_path>".'
        )
    )
    method: str = Field(description="Uppercased HTTP method, e.g. GET, POST.")
    path: str = Field(description="Templated URL path, e.g. /pets/{petId}.")
    summary: str | None = None
    tags: list[str] = Field(default_factory=list)


class SearchResult(_Model):
    """Paginated envelope returned by the `search` tool."""

    items: list[OperationSummary] = Field(default_factory=list)
    total: int = Field(
        ge=0, description="Total matches across the full filtered result set."
    )
    limit: int = Field(ge=1, description="Page size used to produce `items`.")
    offset: int = Field(
        ge=0, description="Zero-based offset of the first item in `items`."
    )
    next_offset: int | None = Field(
        default=None,
        description=(
            "Offset to pass on the next call to retrieve the following page, "
            "or null when no more items remain."
        ),
    )


class EndpointDetail(_Model):
    """Full operation detail with `$ref` references resolved."""

    api_id: str
    operation_id: str
    method: str
    path: str
    summary: str | None = None
    description: str | None = None
    tags: list[str] = Field(default_factory=list)
    deprecated: bool = False
    parameters: list[dict[str, Any]] = Field(default_factory=list)
    request_body: dict[str, Any] | None = None
    responses: dict[str, Any] = Field(default_factory=dict)
    security: list[dict[str, Any]] = Field(default_factory=list)
    servers: list[str] = Field(
        default_factory=list,
        description=(
            "Effective server URLs for this operation (operation-level overrides "
            "fall back to the spec-level servers list)."
        ),
    )
