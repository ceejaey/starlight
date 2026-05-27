from __future__ import annotations

import pytest

from openapi_mcp.catalog import CatalogError, SpecCatalog


def test_loads_yaml_and_json_specs(catalog: SpecCatalog) -> None:
    api_ids = {api.api_id for api in catalog.apis}
    assert api_ids == {"petstore", "notes"}


def test_list_apis_summary(catalog: SpecCatalog) -> None:
    summaries = {api.api_id: api for api in catalog.list_apis()}

    petstore = summaries["petstore"]
    assert petstore.title == "Petstore"
    assert petstore.version == "1.0.0"
    assert petstore.openapi_version == "3.0.3"
    assert petstore.num_operations == 5
    assert "pets" in petstore.tags and "store" in petstore.tags
    assert petstore.servers == ["https://petstore.example.com/v1"]

    notes = summaries["notes"]
    assert notes.openapi_version == "3.1.0"
    assert notes.num_operations == 1


def test_synthesizes_operation_id_when_missing(catalog: SpecCatalog) -> None:
    notes = catalog.get_api("notes")
    op_ids = list(notes.operations_by_id)
    assert op_ids == ["get_notes"]


def test_get_endpoint_details_resolves_refs(catalog: SpecCatalog) -> None:
    detail = catalog.get_endpoint_detail("petstore", "getPet")

    assert detail.method == "GET"
    assert detail.path == "/pets/{petId}"

    # Path-level petId param must be merged into the operation's parameters.
    names = {(p.get("name"), p.get("in")) for p in detail.parameters}
    assert ("petId", "path") in names

    # The 200 response schema should have its $ref resolved.
    body = detail.responses["200"]["content"]["application/json"]["schema"]
    assert body["type"] == "object"
    assert "name" in body["properties"]

    assert detail.servers == ["https://petstore.example.com/v1"]


def test_unknown_api_id_raises(catalog: SpecCatalog) -> None:
    with pytest.raises(CatalogError):
        catalog.get_api("does-not-exist")


def test_unknown_operation_id_raises(catalog: SpecCatalog) -> None:
    with pytest.raises(CatalogError):
        catalog.get_operation("petstore", "nope")
