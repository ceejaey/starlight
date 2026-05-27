from __future__ import annotations

from pathlib import Path

import pytest

from openapi_mcp.catalog import SpecCatalog


FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture()
def catalog(fixtures_dir: Path) -> SpecCatalog:
    return SpecCatalog(fixtures_dir)
