"""Configuration handling for the OpenAPI MCP server.

Settings come from three layers, in order of precedence (highest wins):
    1. CLI flags
    2. Process environment variables
    3. A `.env` file (loaded via python-dotenv, never overrides existing env)

This module exposes:
    - Settings: a frozen dataclass holding the resolved configuration.
    - build_arg_parser(): the argparse.ArgumentParser used by the CLI entry point.
    - load_settings(): parses argv, loads `.env`, and returns a Settings.
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Sequence

from dotenv import load_dotenv


Transport = Literal["stdio", "http"]

DEFAULT_TRANSPORT: Transport = "stdio"
DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 8000
DEFAULT_PATH: str = "/mcp"
DEFAULT_ENV_FILE: str = ".env"


class ConfigError(ValueError):
    """Raised when configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """Resolved server configuration."""

    specs_dir: Path
    transport: Transport
    host: str
    port: int
    path: str
    env_file: Path | None

    @property
    def is_http(self) -> bool:
        return self.transport == "http"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="openapi-mcp",
        description=(
            "MCP server that exposes a directory of OpenAPI specifications via "
            "list_apis, search, and get_endpoint_details tools."
        ),
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help=(
            "Path to a .env file to load before reading configuration. "
            "Defaults to $OPENAPI_MCP_ENV_FILE or ./.env if present."
        ),
    )
    parser.add_argument(
        "--specs-dir",
        default=None,
        help=(
            "Directory containing OpenAPI spec files (*.json, *.yaml, *.yml). "
            "Falls back to $OPENAPI_SPECS_DIR."
        ),
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default=None,
        help='Transport to expose. Defaults to $OPENAPI_MCP_TRANSPORT or "stdio".',
    )
    parser.add_argument(
        "--host",
        default=None,
        help=f'Bind host for HTTP transport. Defaults to $OPENAPI_MCP_HOST or "{DEFAULT_HOST}".',
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"Bind port for HTTP transport. Defaults to $OPENAPI_MCP_PORT or {DEFAULT_PORT}.",
    )
    parser.add_argument(
        "--path",
        default=None,
        help=f'Mount path for HTTP transport. Defaults to $OPENAPI_MCP_PATH or "{DEFAULT_PATH}".',
    )
    return parser


def _resolve_env_file(cli_value: str | None) -> Path | None:
    """Resolve which `.env` file to load (if any)."""
    candidate: str | None = cli_value or os.environ.get("OPENAPI_MCP_ENV_FILE")

    if candidate:
        path = Path(candidate).expanduser()
        if not path.is_file():
            raise ConfigError(f"--env-file path does not exist: {path}")
        return path

    default = Path(DEFAULT_ENV_FILE)
    if default.is_file():
        return default
    return None


def _coerce_transport(value: str) -> Transport:
    normalized = value.strip().lower()
    if normalized in ("stdio", "http"):
        return normalized  # type: ignore[return-value]
    raise ConfigError(
        f'Invalid transport "{value}". Must be one of: stdio, http.'
    )


def _coerce_port(value: str) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f'Invalid port "{value}": must be an integer.') from exc
    if not (1 <= port <= 65535):
        raise ConfigError(f"Invalid port {port}: must be in [1, 65535].")
    return port


def load_settings(argv: Sequence[str] | None = None) -> Settings:
    """Parse CLI args, load `.env`, and return resolved Settings.

    Resolution order (highest wins): CLI flag > process env > .env file.
    `.env` is loaded with override=False so the process env always wins.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    env_file = _resolve_env_file(args.env_file)
    if env_file is not None:
        load_dotenv(env_file, override=False)

    specs_dir_raw = args.specs_dir or os.environ.get("OPENAPI_SPECS_DIR")
    if not specs_dir_raw:
        raise ConfigError(
            "OPENAPI_SPECS_DIR is required. Set it via --specs-dir, an env var, "
            "or a .env file. See .env.example for the full list of options."
        )

    specs_dir = Path(specs_dir_raw).expanduser().resolve()
    if not specs_dir.exists():
        raise ConfigError(f"OPENAPI_SPECS_DIR does not exist: {specs_dir}")
    if not specs_dir.is_dir():
        raise ConfigError(f"OPENAPI_SPECS_DIR is not a directory: {specs_dir}")

    transport = _coerce_transport(
        args.transport or os.environ.get("OPENAPI_MCP_TRANSPORT") or DEFAULT_TRANSPORT
    )

    host = args.host or os.environ.get("OPENAPI_MCP_HOST") or DEFAULT_HOST

    port_raw = (
        str(args.port) if args.port is not None else os.environ.get("OPENAPI_MCP_PORT")
    )
    port = _coerce_port(port_raw) if port_raw else DEFAULT_PORT

    path = args.path or os.environ.get("OPENAPI_MCP_PATH") or DEFAULT_PATH
    if not path.startswith("/"):
        path = "/" + path

    return Settings(
        specs_dir=specs_dir,
        transport=transport,
        host=host,
        port=port,
        path=path,
        env_file=env_file,
    )
