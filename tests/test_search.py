from __future__ import annotations

from openapi_mcp.catalog import SpecCatalog
from openapi_mcp.search import MAX_LIMIT, search_operations


def test_search_no_filters_returns_all(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore")
    assert result.total == 5
    assert result.offset == 0
    assert result.next_offset is None
    assert len(result.items) == 5


def test_search_query_substring_case_insensitive(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore", query="ORDER")
    op_ids = [op.operation_id for op in result.items]
    assert op_ids == ["placeOrder"]
    assert result.total == 1


def test_search_method_filter(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore", method="get")
    methods = {op.method for op in result.items}
    assert methods == {"GET"}
    assert result.total == 2


def test_search_tag_filter(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore", tag="store")
    op_ids = [op.operation_id for op in result.items]
    assert op_ids == ["placeOrder"]


def test_search_pagination(catalog: SpecCatalog) -> None:
    page1 = search_operations(catalog, "petstore", limit=2, offset=0)
    assert page1.total == 5
    assert len(page1.items) == 2
    assert page1.next_offset == 2

    page2 = search_operations(
        catalog, "petstore", limit=2, offset=page1.next_offset
    )
    assert len(page2.items) == 2
    assert page2.next_offset == 4

    page3 = search_operations(
        catalog, "petstore", limit=2, offset=page2.next_offset
    )
    assert len(page3.items) == 1
    assert page3.next_offset is None

    # No overlap between pages.
    seen = [op.operation_id for op in (*page1.items, *page2.items, *page3.items)]
    assert len(seen) == len(set(seen)) == 5


def test_search_results_are_stably_sorted(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore")
    keys = [(op.path, op.method) for op in result.items]
    assert keys == sorted(keys)


def test_search_limit_clamped(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore", limit=10_000)
    assert result.limit == MAX_LIMIT


def test_search_offset_past_end(catalog: SpecCatalog) -> None:
    result = search_operations(catalog, "petstore", offset=99)
    assert result.items == []
    assert result.total == 5
    assert result.next_offset is None
