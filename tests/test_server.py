from __future__ import annotations

import pytest

from openapi_mcp.catalog import SpecCatalog
from openapi_mcp.server import build_server


@pytest.fixture()
def mcp(catalog: SpecCatalog):
    return build_server(catalog)


async def test_list_apis_tool(mcp) -> None:
    _, structured = await mcp.call_tool("list_apis", {})
    api_ids = {api["api_id"] for api in structured["result"]}
    assert api_ids == {"petstore", "notes"}


async def test_search_tool_paginates(mcp) -> None:
    _, page1 = await mcp.call_tool(
        "search", {"api_id": "petstore", "limit": 2, "offset": 0}
    )
    assert page1["total"] == 5
    assert page1["next_offset"] == 2
    assert len(page1["items"]) == 2

    _, page2 = await mcp.call_tool(
        "search",
        {"api_id": "petstore", "limit": 2, "offset": page1["next_offset"]},
    )
    seen = {op["operation_id"] for op in page1["items"]} | {
        op["operation_id"] for op in page2["items"]
    }
    assert len(seen) == 4  # no overlap


async def test_get_endpoint_details_tool(mcp) -> None:
    _, detail = await mcp.call_tool(
        "get_endpoint_details",
        {"api_id": "petstore", "operation_id": "getPet"},
    )
    assert detail["method"] == "GET"
    assert detail["path"] == "/pets/{petId}"
    names = {p["name"] for p in detail["parameters"]}
    assert "petId" in names


async def test_unknown_api_id_is_value_error(mcp) -> None:
    with pytest.raises(Exception) as exc_info:
        await mcp.call_tool("search", {"api_id": "nope"})
    # FastMCP wraps tool errors, but the message must surface our hint.
    assert "Unknown api_id" in str(exc_info.value) or "nope" in str(exc_info.value)
