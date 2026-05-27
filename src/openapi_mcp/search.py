"""Search helpers for the OpenAPI MCP server.

Provides paginated, deterministic search across the operations of a single API.
"""

from __future__ import annotations

from typing import Iterable

from openapi_mcp.catalog import OperationRecord, SpecCatalog
from openapi_mcp.models import SearchResult


# Hard upper bound on page size; the public tool clamps to this.
MAX_LIMIT = 200
MIN_LIMIT = 1
DEFAULT_LIMIT = 50


def search_operations(
    catalog: SpecCatalog,
    api_id: str,
    *,
    query: str | None = None,
    method: str | None = None,
    tag: str | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> SearchResult:
    """Filter and paginate operations within a single API.

    See `openapi_mcp.server.search` for the full parameter docs (those are the
    descriptions shown to MCP clients).
    """
    api = catalog.get_api(api_id)

    clamped_limit = max(MIN_LIMIT, min(MAX_LIMIT, int(limit)))
    safe_offset = max(0, int(offset))

    normalized_query = _normalize(query)
    normalized_method = method.strip().upper() if isinstance(method, str) and method.strip() else None
    normalized_tag = tag.strip() if isinstance(tag, str) and tag.strip() else None

    filtered = list(
        _apply_filters(
            api.operations,
            query=normalized_query,
            method=normalized_method,
            tag=normalized_tag,
        )
    )

    total = len(filtered)
    page = filtered[safe_offset : safe_offset + clamped_limit]
    next_offset: int | None
    end_index = safe_offset + len(page)
    next_offset = end_index if end_index < total else None

    return SearchResult(
        items=[op.to_summary() for op in page],
        total=total,
        limit=clamped_limit,
        offset=safe_offset,
        next_offset=next_offset,
    )


def _apply_filters(
    operations: Iterable[OperationRecord],
    *,
    query: str | None,
    method: str | None,
    tag: str | None,
) -> Iterable[OperationRecord]:
    for op in operations:
        if method and op.method != method:
            continue
        if tag and tag not in op.tags:
            continue
        if query and not _matches_query(op, query):
            continue
        yield op


def _matches_query(op: OperationRecord, query: str) -> bool:
    haystacks = (
        op.operation_id,
        op.path,
        op.method,
        op.summary or "",
        op.description or "",
    )
    for field_value in haystacks:
        if query in field_value.lower():
            return True
    return False


def _normalize(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip().lower()
    return stripped or None
