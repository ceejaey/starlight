#!/usr/bin/env bash
# One-shot dev launcher for the OpenAPI MCP server.
# Usage:
#   ./scripts/run-dev.sh                # uses ./.env
#   ./scripts/run-dev.sh ./envs/dev.env # uses a specific env file
set -euo pipefail

ENV_FILE="${1:-./.env}"

if [[ ! -f "$ENV_FILE" ]]; then
    echo "error: env file not found at: $ENV_FILE" >&2
    echo "hint:  copy .env.example to .env and edit OPENAPI_SPECS_DIR" >&2
    exit 1
fi

exec python -m openapi_mcp --env-file "$ENV_FILE"
