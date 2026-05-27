"""Loads and indexes a directory of OpenAPI specifications.

The catalog is built once at startup. Specs that fail to parse are logged and
skipped so a single bad file does not take down the whole server.

`$ref` resolution is deferred until full endpoint detail is requested
(`get_endpoint_details`), using `jsonref`'s lazy proxy. This keeps startup
fast on large multi-file collections.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import jsonref
import yaml

from openapi_mcp.models import (
    ApiSummary,
    EndpointDetail,
    OperationSummary,
)


logger = logging.getLogger(__name__)


SUPPORTED_SUFFIXES = (".json", ".yaml", ".yml")

# Per OpenAPI 3.x; also covers Swagger 2.0 (which uses the same verbs).
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


@dataclass(frozen=True)
class OperationRecord:
    """Indexed view of a single operation within a spec."""

    api_id: str
    operation_id: str
    method: str  # uppercased
    path: str
    summary: str | None
    description: str | None
    tags: tuple[str, ...]
    raw_operation: dict[str, Any]
    path_item: dict[str, Any]

    def to_summary(self) -> OperationSummary:
        return OperationSummary(
            api_id=self.api_id,
            operation_id=self.operation_id,
            method=self.method,
            path=self.path,
            summary=self.summary,
            tags=list(self.tags),
        )


@dataclass
class ApiRecord:
    """Indexed view of a single OpenAPI document."""

    api_id: str
    source_path: Path
    raw_doc: dict[str, Any]
    title: str
    version: str
    description: str | None
    openapi_version: str | None
    servers: list[str] = field(default_factory=list)
    operations: list[OperationRecord] = field(default_factory=list)
    operations_by_id: dict[str, OperationRecord] = field(default_factory=dict)

    def to_summary(self) -> ApiSummary:
        tag_set: set[str] = set()
        for op in self.operations:
            tag_set.update(op.tags)
        return ApiSummary(
            api_id=self.api_id,
            title=self.title,
            version=self.version,
            description=self.description,
            openapi_version=self.openapi_version,
            source_path=str(self.source_path),
            num_operations=len(self.operations),
            tags=sorted(tag_set),
            servers=list(self.servers),
        )


class CatalogError(LookupError):
    """Raised when a catalog lookup (api_id or operation_id) fails."""


class SpecCatalog:
    """Loads, indexes, and queries a directory of OpenAPI specs."""

    def __init__(self, specs_dir: Path, *, recursive: bool = False):
        self.specs_dir = specs_dir
        self.recursive = recursive
        self._apis: dict[str, ApiRecord] = {}
        self._load()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    @property
    def apis(self) -> list[ApiRecord]:
        return list(self._apis.values())

    def list_apis(self) -> list[ApiSummary]:
        return [api.to_summary() for api in self._apis.values()]

    def get_api(self, api_id: str) -> ApiRecord:
        api = self._apis.get(api_id)
        if api is None:
            known = ", ".join(sorted(self._apis)) or "<none loaded>"
            raise CatalogError(
                f'Unknown api_id "{api_id}". Known api_ids: {known}.'
            )
        return api

    def get_operation(self, api_id: str, operation_id: str) -> OperationRecord:
        api = self.get_api(api_id)
        op = api.operations_by_id.get(operation_id)
        if op is None:
            raise CatalogError(
                f'Unknown operation_id "{operation_id}" for api "{api_id}". '
                f"Use the search tool to discover valid operation_ids."
            )
        return op

    def get_endpoint_detail(self, api_id: str, operation_id: str) -> EndpointDetail:
        """Return full operation detail with `$ref` references resolved."""
        api = self.get_api(api_id)
        op = self.get_operation(api_id, operation_id)
        resolved_doc = _resolve_refs(api.raw_doc, api.source_path)

        # Re-fetch the resolved operation by (path, method) so we get the
        # `$ref`-expanded view rather than the raw one.
        path_item = (resolved_doc.get("paths") or {}).get(op.path) or {}
        resolved_op = path_item.get(op.method.lower()) or {}

        parameters = _merge_parameters(
            path_item.get("parameters"), resolved_op.get("parameters")
        )

        operation_servers = _coerce_server_urls(resolved_op.get("servers"))
        if not operation_servers:
            operation_servers = list(api.servers)

        return EndpointDetail(
            api_id=api_id,
            operation_id=operation_id,
            method=op.method,
            path=op.path,
            summary=resolved_op.get("summary") or op.summary,
            description=resolved_op.get("description") or op.description,
            tags=list(resolved_op.get("tags") or op.tags),
            deprecated=bool(resolved_op.get("deprecated", False)),
            parameters=parameters,
            request_body=_as_dict(resolved_op.get("requestBody")),
            responses=_as_dict(resolved_op.get("responses")) or {},
            security=list(resolved_op.get("security") or []),
            servers=operation_servers,
        )

    # ------------------------------------------------------------------ #
    # Internal loading
    # ------------------------------------------------------------------ #

    def _load(self) -> None:
        files = sorted(self._discover_files())
        if not files:
            logger.warning(
                "No OpenAPI spec files found in %s (looked for %s)",
                self.specs_dir,
                ", ".join(f"*{s}" for s in SUPPORTED_SUFFIXES),
            )
            return

        used_ids: set[str] = set()
        for path in files:
            try:
                doc = _load_doc(path)
            except Exception as exc:  # noqa: BLE001 - log and skip
                logger.error("Failed to load %s: %s", path, exc)
                continue

            if not isinstance(doc, dict):
                logger.error(
                    "Skipping %s: top-level document is not a JSON/YAML object.",
                    path,
                )
                continue

            try:
                api = _build_api_record(path, doc, used_ids)
            except Exception as exc:  # noqa: BLE001 - log and skip
                logger.error("Failed to index %s: %s", path, exc)
                continue

            self._apis[api.api_id] = api
            used_ids.add(api.api_id)
            logger.info(
                "Loaded API %r (%d operations) from %s",
                api.api_id,
                len(api.operations),
                path,
            )

    def _discover_files(self) -> Iterable[Path]:
        iterator = (
            self.specs_dir.rglob("*") if self.recursive else self.specs_dir.iterdir()
        )
        for path in iterator:
            if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
                yield path


# ---------------------------------------------------------------------- #
# Loading helpers
# ---------------------------------------------------------------------- #


def _load_doc(path: Path) -> Any:
    """Parse a JSON or YAML file into a Python object."""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return yaml.safe_load(text)


def _unique_api_id(stem: str, used_ids: set[str]) -> str:
    candidate = _sanitize_id(stem) or "api"
    if candidate not in used_ids:
        return candidate
    counter = 2
    while f"{candidate}_{counter}" in used_ids:
        counter += 1
    new_id = f"{candidate}_{counter}"
    logger.warning(
        'Duplicate api_id "%s" detected; using "%s" instead.', candidate, new_id
    )
    return new_id


def _build_api_record(
    path: Path, doc: dict[str, Any], used_ids: set[str]
) -> ApiRecord:
    info = doc.get("info") or {}
    title = str(info.get("title") or path.stem)
    version = str(info.get("version") or "0.0.0")
    description = info.get("description")
    if description is not None:
        description = str(description)

    openapi_version = doc.get("openapi") or doc.get("swagger")
    if openapi_version is not None:
        openapi_version = str(openapi_version)

    servers = _coerce_server_urls(doc.get("servers")) or _swagger_servers(doc)

    api_id = _unique_api_id(path.stem, used_ids)

    api = ApiRecord(
        api_id=api_id,
        source_path=path.resolve(),
        raw_doc=doc,
        title=title,
        version=version,
        description=description,
        openapi_version=openapi_version,
        servers=servers,
    )

    seen_op_ids: set[str] = set()
    paths = doc.get("paths") or {}
    if not isinstance(paths, dict):
        return api

    for url_path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method in HTTP_METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue

            operation_id = str(op.get("operationId") or "").strip()
            if not operation_id:
                operation_id = _synthesize_op_id(method, url_path)

            if operation_id in seen_op_ids:
                operation_id = _unique_op_id(operation_id, seen_op_ids)
            seen_op_ids.add(operation_id)

            tags = tuple(
                str(t) for t in (op.get("tags") or []) if isinstance(t, (str, int))
            )
            summary = op.get("summary")
            description_op = op.get("description")

            record = OperationRecord(
                api_id=api_id,
                operation_id=operation_id,
                method=method.upper(),
                path=str(url_path),
                summary=str(summary) if summary is not None else None,
                description=str(description_op) if description_op is not None else None,
                tags=tags,
                raw_operation=op,
                path_item=path_item,
            )
            api.operations.append(record)
            api.operations_by_id[operation_id] = record

    api.operations.sort(key=lambda r: (r.path, r.method))
    return api


_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def _sanitize_id(value: str) -> str:
    return _SANITIZE_RE.sub("_", value).strip("_")


def _synthesize_op_id(method: str, url_path: str) -> str:
    sanitized_path = _sanitize_id(url_path) or "root"
    return f"{method.lower()}_{sanitized_path}"


def _unique_op_id(base: str, used: set[str]) -> str:
    counter = 2
    while f"{base}_{counter}" in used:
        counter += 1
    return f"{base}_{counter}"


def _coerce_server_urls(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    urls: list[str] = []
    for entry in value:
        if isinstance(entry, dict):
            url = entry.get("url")
            if isinstance(url, str):
                urls.append(url)
        elif isinstance(entry, str):
            urls.append(entry)
    return urls


def _swagger_servers(doc: dict[str, Any]) -> list[str]:
    """Best-effort conversion of Swagger 2.0 host/basePath/schemes -> URLs."""
    host = doc.get("host")
    if not isinstance(host, str) or not host:
        return []
    base_path = doc.get("basePath") or ""
    schemes = doc.get("schemes") or ["https"]
    if not isinstance(schemes, list):
        schemes = ["https"]
    return [f"{scheme}://{host}{base_path}" for scheme in schemes if scheme]


def _merge_parameters(
    path_params: Any, op_params: Any
) -> list[dict[str, Any]]:
    """Merge path-level + operation-level parameters per the OpenAPI rules.

    Operation-level parameters override path-level ones with the same (name, in).
    """
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for param in _iter_params(path_params):
        key = (str(param.get("name", "")), str(param.get("in", "")))
        merged[key] = param
    for param in _iter_params(op_params):
        key = (str(param.get("name", "")), str(param.get("in", "")))
        merged[key] = param
    return list(merged.values())


def _iter_params(value: Any) -> Iterable[dict[str, Any]]:
    if not isinstance(value, list):
        return
    for item in value:
        if isinstance(item, dict):
            yield item


def _as_dict(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    return None


def _resolve_refs(doc: dict[str, Any], source_path: Path) -> dict[str, Any]:
    """Resolve `$ref` pointers within a spec document.

    `jsonref` returns lazy proxy objects that materialize on access. We use a
    `file://` base URI so any `$ref` paths interpreted as absolute resolve
    against the spec's own location.
    """
    base_uri = source_path.resolve().as_uri()
    try:
        return jsonref.replace_refs(
            doc,
            base_uri=base_uri,
            proxies=False,
            lazy_load=False,
        )
    except Exception as exc:  # noqa: BLE001 - degrade to unresolved
        logger.warning(
            "Failed to fully resolve $refs for %s: %s. Returning unresolved doc.",
            source_path,
            exc,
        )
        return doc
