"""Command-line entry point for the OpenAPI MCP server.

Usage:
    python -m openapi_mcp [--env-file PATH] [--specs-dir DIR]
                          [--transport {stdio,http}]
                          [--host HOST] [--port PORT] [--path /mcp]

Configuration resolution (highest precedence first):
    1. CLI flags
    2. Process environment variables
    3. A `.env` file (loaded via python-dotenv)
"""

from __future__ import annotations

import logging
import sys
from typing import Sequence

from openapi_mcp.catalog import SpecCatalog
from openapi_mcp.config import ConfigError, Settings, load_settings
from openapi_mcp.server import build_server


logger = logging.getLogger("openapi_mcp")


def _configure_logging(transport: str) -> None:
    # When using stdio, ALL stdout is the MCP protocol channel, so logs must
    # go to stderr to avoid corrupting the wire format.
    stream = sys.stderr if transport == "stdio" else sys.stdout
    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    if root.handlers:
        # Replace any default handler so we control the output stream.
        for existing in list(root.handlers):
            root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def _run(settings: Settings) -> None:
    catalog = SpecCatalog(settings.specs_dir)
    if not catalog.apis:
        logger.warning(
            "Starting with zero loaded APIs. The server will respond, but "
            "list_apis will be empty until valid specs are placed in %s.",
            settings.specs_dir,
        )

    mcp = build_server(
        catalog,
        host=settings.host,
        port=settings.port,
        streamable_http_path=settings.path,
    )

    if settings.is_http:
        logger.info(
            "Starting OpenAPI MCP server on http://%s:%d%s",
            settings.host,
            settings.port,
            settings.path,
        )
        mcp.run(transport="streamable-http")
    else:
        logger.info("Starting OpenAPI MCP server on stdio")
        mcp.run(transport="stdio")


def main(argv: Sequence[str] | None = None) -> int:
    try:
        settings = load_settings(argv)
    except ConfigError as exc:
        print(f"openapi-mcp: configuration error: {exc}", file=sys.stderr)
        return 2

    _configure_logging(settings.transport)

    if settings.env_file is not None:
        logger.info("Loaded environment from %s", settings.env_file)
    logger.info("Specs directory: %s", settings.specs_dir)

    try:
        _run(settings)
    except KeyboardInterrupt:
        logger.info("Interrupted, shutting down.")
        return 130
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
