#!/usr/bin/env python3
"""
pieces-unchained — Zero-dependency Python CLI replacement for PiecesOS MCP.

Connects directly to the PiecesOS localhost OpenAPI REST API (ports 39300..39333)
with native macOS/Windows OS fallbacks for filesystem, browser history, and time
computations. Read-only on internal PiecesOS storage databases; never modifies
check-in blobs, Couchbase Lite files, or vector stores.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import fnmatch
import json
import os
import platform
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Ensure UTF-8 stdout/stderr on Windows consoles (e.g., cp1252 over SSH)
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

DEFAULT_PORT_START = 39300
DEFAULT_PORT_END = 39333

# Complete 15-entity metadata mapping matching verified PiecesOS 12.6.2 OpenAPI routes.
ENTITY_SPECS: dict[str, dict[str, Any]] = {
    "workstream_summary": {
        "plural": "workstream_summaries",
        "single_method": "GET",
        "single_path": "/workstream_summary/{id}?transferables=true",
        "batch_path": "/workstream_summaries/batch",
        "batch_req_key": "workstreamSummaries",
        "batch_resp_key": "workstreamSummaries",
        "search_path": "/workstream_summaries/search?transferables=true",
        "search_key": "workstreamSummaries",
        "material_type": "WORKSTREAM_SUMMARIES",
        "collection_path": "/workstream_summaries?transferables=false",
        "vector_supported": False,  # use /materials/search/vector or /qgpt/relevance
    },
    "workstream_event": {
        "plural": "workstream_events",
        "single_method": "GET",
        "single_path": "/workstream_event/{id}?transferables=true",
        "batch_path": "/workstream_events/batch/fetch",
        "batch_req_key": "workstreamEvents",
        "batch_resp_key": "workstreamEvents",
        "search_path": "/workstream_events/search?transferables=true",
        "search_key": "workstreamEvents",
        "material_type": "WORKSTREAM_EVENTS",
        "identifiers_path": "/workstream_events/identifiers",
        "collection_path": "/workstream_events?transferables=false",
        "vector_supported": False,
    },
    "annotation": {
        "plural": "annotations",
        "single_method": "GET",
        "single_path": "/annotation/{id}",
        "batch_path": "/annotations/batch/fetch",
        "batch_req_key": "annotations",
        "batch_resp_key": "annotations",
        "search_path": "/annotations/search?transferables=true",
        "search_key": "annotations",
        "material_type": "ANNOTATIONS",
        "collection_path": "/annotations?transferables=false",
        "vector_supported": False,
    },
    "tag": {
        "plural": "tags",
        "single_method": "GET",
        "single_path": "/tag/{id}?transferables=true",
        "batch_path": "/tags/batch/fetch",
        "batch_req_key": "tags",
        "batch_resp_key": "tags",
        "search_path": "/tags/search?transferables=true",
        "search_key": "tags",
        "material_type": "TAGS",
        "collection_path": "/tags?transferables=false",
        "vector_supported": True,
    },
    "anchor": {
        "plural": "anchors",
        "single_method": "GET",
        "single_path": "/anchor/{id}?transferables=true",
        "batch_path": "/anchors/batch/fetch",
        "batch_req_key": "anchors",
        "batch_resp_key": "anchors",
        "search_path": "/anchors/search?transferables=true",
        "search_key": "anchors",
        "material_type": "ANCHORS",
        "collection_path": "/anchors?transferables=false",
        "vector_supported": False,
    },
    "anchor_point": {
        "plural": "anchor_points",
        "single_method": "GET",
        "single_path": "/anchor_point/{id}",
        "batch_path": "/anchor_points/batch/fetch",
        "batch_req_key": "anchorPoints",
        "batch_resp_key": "anchorPoints",
        "search_path": None,
        "material_type": "ANCHOR_POINTS",
        "collection_path": "/anchor_points?transferables=false",
        "vector_supported": False,
    },
    "hint": {
        "plural": "hints",
        "single_method": "POST",  # Verified: GET /hint/{id} returns 404; POST returns 200
        "single_path": "/hint/{id}",
        "batch_path": "/hints/batch/fetch",
        "batch_req_key": "hints",
        "batch_resp_key": "hints",
        "search_path": "/hints/search?transferables=true",
        "search_key": "hints",
        "material_type": "HINTS",
        "collection_path": "/hints?transferables=false",
        "vector_supported": True,
    },
    "person": {
        "plural": "persons",
        "single_method": "GET",
        "single_path": "/person/{id}?transferables=true",
        "batch_path": "/persons/batch/fetch",
        "batch_req_key": "persons",
        "batch_resp_key": "persons",
        "search_path": "/persons/search?transferables=true",
        "search_key": "persons",
        "material_type": "PERSONS",
        "collection_path": "/persons?transferables=false",
        "vector_supported": False,
    },
    "website": {
        "plural": "websites",
        "single_method": "GET",
        "single_path": "/website/{id}?transferables=true",
        "batch_path": "/websites/batch/fetch",
        "batch_req_key": "websites",
        "batch_resp_key": "websites",
        "search_path": "/websites/search?transferables=true",
        "search_key": "websites",
        "material_type": "WEBSITES",
        "collection_path": "/websites?transferables=false",
        "vector_supported": False,
    },
    "range": {
        "plural": "ranges",
        "single_method": "GET",
        "single_path": "/range/{id}",
        "batch_path": "/ranges/batch/fetch",
        "batch_req_key": "ranges",
        "batch_resp_key": "ranges",
        "search_path": None,
        "material_type": "RANGES",
        "collection_path": "/ranges?transferables=false",
        "vector_supported": False,
    },
    "conversation": {
        "plural": "conversations",
        "single_method": "GET",
        "single_path": "/conversation/{id}?transferables=true",
        "batch_path": "/conversations/batch/fetch",
        "batch_req_key": "conversations",
        "batch_resp_key": "conversations",
        "search_path": "/conversations/search?transferables=true",
        "search_key": "conversations",
        "material_type": "CONVERSATIONS",
        "identifiers_path": "/conversations/identifiers",
        "collection_path": "/conversations?transferables=false",
        "vector_supported": False,
    },
    "conversation_message": {
        "plural": "conversation_messages",
        "single_method": "GET",
        "single_path": "/message/{id}?transferables=true",
        "batch_path": "/messages/batch/fetch",
        "batch_req_key": "conversationMessages",
        "batch_resp_key": "conversationMessages",
        "search_path": "/messages/search?transferables=true",
        "search_key": "conversationMessages",
        "material_type": "CONVERSATION_MESSAGES",
        "collection_path": "/messages?transferables=false",
        "vector_supported": False,
    },
    "connector": {
        "plural": "connectors",
        "single_method": "BATCH",  # GET /connector/{id} returns 404 in 12.6.2
        "single_path": "/connectors/batch/fetch",
        "batch_path": "/connectors/batch/fetch",
        "batch_req_key": "connectors",
        "batch_resp_key": "connectors",
        "search_path": "/connectors/search?transferables=true",
        "search_key": "connectors",
        "material_type": None,
        "collection_path": "/connectors?transferables=false",
        "vector_supported": False,
    },
    "wpe_source": {
        "plural": "wpe_sources",
        "single_method": "GET",
        "single_path": "/workstream_pattern_engine/source/{id}",
        "batch_path": "/workstream_pattern_engine/sources/batch/fetch",
        "batch_req_key": "workstreamPatternEngineSources",
        "batch_resp_key": "identifiedWorkstreamPatternEngineSources",
        "search_path": "/workstream_pattern_engine/sources/search?transferables=true",
        "search_key": "identifiedWorkstreamPatternEngineSources",
        "material_type": "WORKSTREAM_PATTERN_ENGINE_SOURCES",
        "collection_path": "/workstream_pattern_engine/sources?transferables=false",
        "vector_supported": False,
    },
    "wpe_source_window": {
        "plural": "wpe_source_windows",
        "single_method": "GET",
        "single_path": "/workstream_pattern_engine/source_window/{id}?transferables=true",
        "batch_path": "/workstream_pattern_engine/source_windows/batch/fetch",
        "batch_req_key": "workstreamPatternEngineSourceWindows",
        "batch_resp_key": "workstreamPatternEngineSourceWindows",
        "search_path": "/workstream_pattern_engine/source_windows/search?transferables=true",
        "search_key": "workstreamPatternEngineSourceWindows",
        "material_type": "WORKSTREAM_PATTERN_ENGINE_SOURCE_WINDOWS",
        "collection_path": "/workstream_pattern_engine/source_windows?transferables=false",
        "vector_supported": False,
    },
}

ENTITY_ALIASES: dict[str, str] = {}
for _k, _v in ENTITY_SPECS.items():
    ENTITY_ALIASES[_k] = _k
    ENTITY_ALIASES[_v["plural"]] = _k
    if _v["material_type"]:
        ENTITY_ALIASES[_v["material_type"].lower()] = _k
ENTITY_ALIASES.update(
    {
        "summary": "workstream_summary",
        "summaries": "workstream_summary",
        "event": "workstream_event",
        "events": "workstream_event",
        "message": "conversation_message",
        "messages": "conversation_message",
        "source": "wpe_source",
        "sources": "wpe_source",
        "source_window": "wpe_source_window",
        "source_windows": "wpe_source_window",
    }
)


class PiecesRestError(RuntimeError):
    """Structured error carrying HTTP status or local diagnostic state."""

    def __init__(self, message: str, status: int | None = None, state: str = "ERROR"):
        super().__init__(message)
        self.status = status
        self.state = state


def current_pieces_platform() -> str:
    sys_name = platform.system().upper()
    if sys_name == "DARWIN":
        return "MACOS"
    if sys_name == "WINDOWS":
        return "WINDOWS"
    return "LINUX"


def _cache_dir() -> Path:
    if platform.system() == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "pieces-unchained"
    if platform.system() == "Darwin":
        return Path.home() / "Library" / "Caches" / "pieces-unchained"
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "pieces-unchained"


def _app_cache_file() -> Path:
    return _cache_dir() / "connect_cache.json"


def _load_connect_cache() -> dict[str, Any]:
    path = _app_cache_file()
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_connect_cache(data: dict[str, Any]) -> None:
    try:
        path = _app_cache_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def discover_base_url(
    explicit_url: str | None = None,
    explicit_port: int | None = None,
    timeout: float = 0.35,
) -> str:
    """Resolve PiecesOS base URL via explicit args, env, cache, or 39300..39333 scan."""
    if explicit_url:
        return explicit_url.rstrip("/")
    env_url = os.environ.get("PIECES_REST_URL") or os.environ.get("PIECES_OS_URL")
    if env_url and not explicit_port:
        return env_url.rstrip("/")
    if explicit_port:
        return f"http://127.0.0.1:{explicit_port}"
    env_port = os.environ.get("PIECES_REST_PORT") or os.environ.get("PIECES_OS_PORT")
    if env_port:
        try:
            port_num = int(env_port.strip())
            if not (1 <= port_num <= 65535):
                raise ValueError("out of range")
        except ValueError as exc:
            raise PiecesRestError(f"Invalid PIECES_REST_PORT / PIECES_OS_PORT: {env_port!r}") from exc
        return f"http://127.0.0.1:{port_num}"

    cache = _load_connect_cache()
    cached_port = cache.get("port")
    ports: list[int] = []
    if isinstance(cached_port, int):
        ports.append(cached_port)
    ports.extend(p for p in range(DEFAULT_PORT_START, DEFAULT_PORT_END + 1) if p != cached_port)

    for port in ports:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=timeout):
                pass
            req = urllib.request.Request(f"http://127.0.0.1:{port}/.well-known/health", method="GET")
            with urllib.request.urlopen(req, timeout=max(timeout, 1.0)) as resp:
                if resp.status == 200 and resp.read().decode("utf-8", errors="replace").startswith("ok"):
                    return f"http://127.0.0.1:{port}"
        except Exception:
            continue

    raise PiecesRestError(
        "PiecesOS is not reachable on http://127.0.0.1:39300..39333. "
        "Start PiecesOS or pass --url / --port explicitly.",
        status=None,
        state="OFFLINE",
    )


class PiecesClient:
    """Thin stdlib HTTP client wrapping PiecesOS REST + application registration."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 15.0,
        application_id: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.application_id = application_id

    def request(
        self,
        method: str,
        path: str,
        body: Any | None = None,
        extra_headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> tuple[int, Any]:
        url = self.base_url + path
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.application_id:
            headers["application"] = self.application_id
        if extra_headers:
            headers.update(extra_headers)
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                if not raw:
                    return resp.status, None
                try:
                    return resp.status, json.loads(raw)
                except json.JSONDecodeError:
                    return resp.status, raw
        except urllib.error.HTTPError as err:
            try:
                raw = err.read().decode("utf-8", errors="replace")
            finally:
                err.close()
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = raw
            return err.code, parsed
        except urllib.error.URLError as err:
            raise PiecesRestError(f"Connection error calling {url}: {err}", state="OFFLINE") from err

    def get(self, path: str, timeout: float | None = None) -> tuple[int, Any]:
        return self.request("GET", path, None, timeout=timeout)

    def post(self, path: str, body: Any = None, timeout: float | None = None) -> tuple[int, Any]:
        return self.request("POST", path, body, timeout=timeout)

    def ensure_connected(self, force: bool = False) -> dict[str, Any]:
        cache = _load_connect_cache()
        port = _extract_port(self.base_url)
        if not force and not self.application_id:
            cached_id = cache.get("applications", {}).get(str(port), {}).get("id")
            if cached_id:
                self.application_id = cached_id
                return {"cached": True, "application": {"id": cached_id}}

        payload = {
            "application": {
                "name": "OPEN_SOURCE",
                "version": "1.0.0",
                "platform": current_pieces_platform(),
            }
        }
        status, resp = self.post("/connect", payload)
        if status >= 400 or not isinstance(resp, dict) or "application" not in resp:
            raise PiecesRestError(f"/connect failed ({status}): {resp}", status=status)
        app_id = resp["application"]["id"]
        self.application_id = app_id

        apps = cache.get("applications", {})
        apps[str(port)] = {"id": app_id, "updated_at": _utc_now_iso()}
        cache["port"] = port
        cache["applications"] = apps
        _save_connect_cache(cache)
        return {"cached": False, "application": resp["application"]}


def _extract_port(base_url: str) -> int:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.port:
        return parsed.port
    return 443 if parsed.scheme == "https" else 80


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _strip_schema(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_schema(v) for k, v in obj.items() if k != "schema"}
    if isinstance(obj, list):
        return [_strip_schema(x) for x in obj]
    return obj


def _to_toon(value: Any, indent: int = 0) -> str:
    """Compact deterministic TOON-style serializer preserving all keys cleanly."""
    pad = "  " * indent
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        if "\n" in value or len(value) > 120 or value == "":
            return json.dumps(value, ensure_ascii=False)
        return value
    if isinstance(value, list):
        if not value:
            return "[]"
        if all(not isinstance(item, (dict, list)) for item in value):
            return f"[{len(value)}]: " + ", ".join(_to_toon(i, 0) for i in value)
        lines: list[str] = []
        for idx, item in enumerate(value):
            rendered = _to_toon(item, indent + 1)
            if "\n" in rendered:
                lines.append(f"{pad}- [{idx}]:\n{rendered}")
            else:
                lines.append(f"{pad}- {rendered}")
        return "\n".join(lines)
    if isinstance(value, dict):
        if not value:
            return "{}"
        lines = []
        for key, val in value.items():
            if isinstance(val, dict) and val:
                lines.append(f"{pad}{key}:")
                lines.append(_to_toon(val, indent + 1))
            elif isinstance(val, list) and val and any(isinstance(i, (dict, list)) for i in val):
                lines.append(f"{pad}{key}[{len(val)}]:")
                lines.append(_to_toon(val, indent + 1))
            else:
                lines.append(f"{pad}{key}: {_to_toon(val, indent + 1)}")
        return "\n".join(lines)
    return str(value)


def emit(data: Any, fmt: str = "json", compact_schema: bool = False) -> None:
    payload = _strip_schema(data) if compact_schema else data
    if fmt == "toon":
        print(_to_toon(payload))
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))


def _resolve_entity(name: str) -> str:
    key = name.strip().lower().replace("-", "_")
    if key not in ENTITY_ALIASES:
        valid = ", ".join(sorted(ENTITY_SPECS.keys()))
        raise PiecesRestError(f"Unknown entity '{name}'. Valid entities: {valid}")
    return ENTITY_ALIASES[key]


def _redact_user(user_obj: Any) -> Any:
    if not isinstance(user_obj, dict):
        return user_obj
    cloned = json.loads(json.dumps(user_obj))
    user = cloned.get("user", cloned)
    if isinstance(user, dict) and isinstance(user.get("descope"), dict):
        open_ai = user["descope"].get("open_AI")
        if isinstance(open_ai, dict) and open_ai.get("api_key"):
            open_ai["api_key"] = "[REDACTED]"
    return cloned


def cmd_health(args: argparse.Namespace) -> int:
    try:
        base_url = discover_base_url(args.url, args.port)
    except PiecesRestError as err:
        emit(
            {
                "status": "OFFLINE",
                "reachable": False,
                "rest_write_ready": False,
                "error": str(err),
                "remediation": (
                    "PiecesOS daemon is not listening on 127.0.0.1:39300..39333. "
                    "Launch PiecesOS; offline fs-*, browser-*, and time-* commands remain available."
                ),
            },
            args.format,
        )
        return 2

    client = PiecesClient(base_url, timeout=args.timeout, application_id=args.application_id)
    _, health_val = client.get("/.well-known/health")
    _, version_val = client.get("/.well-known/version")
    user_status, user_body = client.get("/user")
    models_status, _ = client.get("/models")
    token_status, _ = client.get("/user/token/metadata")

    mcp_probe_blocked = False
    try:
        mcp_status, mcp_body = client.request(
            "POST",
            "/model_context_protocol/2025-03-26/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pieces-unchained", "version": "1.0.0"},
                },
            },
            extra_headers={"Accept": "application/json, text/event-stream"},
            timeout=3.0,
        )
        if mcp_status == 200 and isinstance(mcp_body, str) and "Check-in Required" in mcp_body:
            mcp_probe_blocked = True
    except Exception:
        mcp_status = 0

    user_record = (user_body.get("user") or user_body) if isinstance(user_body, dict) else {}
    user_email = user_record.get("email") if isinstance(user_record, dict) else None
    has_cached_user = bool(isinstance(user_record, dict) and (user_record.get("id") or user_email))
    rest_write_ready = user_status == 200 and models_status == 200 and has_cached_user

    if user_status == 401 or models_status == 401 or (user_status == 200 and not has_cached_user):
        state = "SIGNED_OUT_401"
        remediation = (
            "PiecesOS is running, but no user account is cached locally (/user empty or /models 401). "
            "Sign into Pieces Desktop once to populate local user state; REST storage cannot work until "
            "a local user exists. Offline fs-*, browser-*, and time-* subcommands still work."
        )
        exit_code = 1
    elif rest_write_ready and (token_status >= 400 or mcp_probe_blocked):
        state = "MCP_GATED_REST_READY"
        remediation = "Local user cache active and REST read/write is READY. Prefer pieces_rest.py over gated MCP."
        exit_code = 0
    elif rest_write_ready:
        state = "FULL"
        remediation = "PiecesOS REST and user token metadata are both healthy."
        exit_code = 0
    else:
        state = "DEGRADED"
        remediation = f"Unexpected /user ({user_status}) or /models ({models_status}) status."
        exit_code = 1

    emit(
        {
            "status": state,
            "base_url": base_url,
            "version": version_val,
            "well_known_health": health_val,
            "user_http_status": user_status,
            "models_http_status": models_status,
            "user_email": user_email,
            "token_metadata_status": token_status,
            "mcp_initialize_status": mcp_status,
            "rest_write_ready": rest_write_ready,
            "remediation": remediation,
        },
        args.format,
    )
    return exit_code


def _require_client(args: argparse.Namespace, connect: bool = True) -> PiecesClient:
    base_url = discover_base_url(args.url, args.port)
    client = PiecesClient(base_url, timeout=args.timeout, application_id=args.application_id)
    if connect:
        client.ensure_connected(force=False)
    return client


def cmd_connect(args: argparse.Namespace) -> int:
    client = _require_client(args, connect=False)
    if args.dry_run:
        emit(
            {
                "dry_run": True,
                "endpoint": f"{client.base_url}/connect",
                "payload": {
                    "application": {
                        "name": "OPEN_SOURCE",
                        "version": "1.0.0",
                        "platform": current_pieces_platform(),
                    }
                },
            },
            args.format,
        )
        return 0
    res = client.ensure_connected(force=True)
    emit(res, args.format, compact_schema=True)
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    client = _require_client(args)
    status, data = client.get("/models")
    if status >= 400:
        raise PiecesRestError(f"GET /models failed ({status}): {data}", status=status)
    models = data.get("iterable", []) if isinstance(data, dict) else []
    if args.match:
        needle = args.match.lower()
        models = [
            m
            for m in models
            if needle in (m.get("name") or "").lower()
            or needle in (m.get("unique") or "").lower()
            or needle == (m.get("id") or "").lower()
        ]
    if args.summary:
        out = [
            {
                "id": m.get("id"),
                "name": m.get("name"),
                "unique": m.get("unique"),
                "provider": m.get("provider"),
                "cloud": m.get("cloud"),
            }
            for m in models[: args.limit]
        ]
        emit({"count": len(models), "models": out}, args.format)
    else:
        emit({"iterable": models[: args.limit]}, args.format, compact_schema=True)
    return 0


def _pick_model(client: PiecesClient, model_hint: str | None) -> dict[str, Any]:
    status, data = client.get("/models")
    if status >= 400 or not isinstance(data, dict):
        raise PiecesRestError(f"GET /models failed ({status}): {data}", status=status)
    models: list[dict[str, Any]] = data.get("iterable", [])
    if not models:
        raise PiecesRestError("GET /models returned 0 models.")
    if model_hint:
        needle = model_hint.lower()
        for m in models:
            if (
                m.get("id", "").lower() == needle
                or (m.get("unique") or "").lower() == needle
                or needle in (m.get("name") or "").lower()
            ):
                return m
        raise PiecesRestError(f"Model matching '{model_hint}' not found in /models.")

    # Prefer registered fast Gemini/chat model matching PiecesOS defaults, else first model
    for pref in ("gemini-3.1-flash-lite", "gemini-2.5-flash", "gemini"):
        for m in models:
            if pref in (m.get("unique") or "").lower():
                return m
    return models[0]


def _resolve_or_create_tag(client: PiecesClient, text: str, dry_run: bool = False) -> tuple[str, bool]:
    """Return (tag_id, created_bool). Searches existing tags before POST /tags/create."""
    normalized = text.strip()
    if not normalized:
        raise PiecesRestError("Tag text cannot be empty.")

    # Fast check via FTS search first so huge tag stores don't need full /tags scan
    st, fts = client.post(
        "/tags/search?transferables=false",
        {"engines": {"iterable": [{"query": normalized, "full_text": {}}]}},
    )
    if st == 200 and isinstance(fts, dict):
        hits = fts.get("iterable", [])
        if hits:
            candidate_ids = [h.get("identifier") for h in hits if h.get("identifier")]
            if candidate_ids:
                bst, bdata = client.post("/tags/batch/fetch", {"tags": candidate_ids[:25]})
                if bst == 200 and isinstance(bdata, dict):
                    for t in bdata.get("tags", {}).get("iterable", []):
                        if (t.get("text") or "").strip().lower() == normalized.lower():
                            return t["id"], False

    if dry_run:
        return f"dry-run-tag:{normalized}", True

    cst, created = client.post("/tags/create", {"text": normalized, "mechanism": "MANUAL"})
    if cst >= 400 or not isinstance(created, dict) or "id" not in created:
        raise PiecesRestError(f"POST /tags/create failed ({cst}): {created}", status=cst)
    return created["id"], True


def cmd_create_memory(args: argparse.Namespace) -> int:
    summary_text = args.summary
    if args.summary_file:
        summary_path = Path(args.summary_file)
        if not summary_path.is_file():
            raise PiecesRestError(f"Summary file not found: {args.summary_file}")
        try:
            summary_text = summary_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise PiecesRestError(f"Failed to read summary file {args.summary_file}: {exc}") from exc
    website_urls = getattr(args, "websites", None) or []
    if not summary_text or not args.description:
        raise PiecesRestError("--description and --summary (or --summary-file) are required.")

    client = _require_client(args, connect=not args.dry_run)
    if args.dry_run:
        plan = {
            "dry_run": True,
            "steps": [
                "POST /connect -> acquire application UUID",
                f"GET /models -> select model matching {args.model!r}",
                "POST /workstream_summaries/create",
                *[f"Resolve/create tag {t!r} & POST /workstream_summary/{{id}}/tags/associate/{{tag_id}}" for t in (args.tag or [])],
                *[f"POST /anchors/create ({f}) & associate" for f in (args.file or [])],
                *[f"POST /websites/create ({u}) & associate" for u in website_urls],
                "Verify via GET /workstream_summary/{id} and GET /tag/{tag_id}",
            ],
            "payload_preview": {
                "name": args.name or args.description[:120],
                "mechanism": "EXTERNAL_AGENT",
                "annotations": [
                    {"text": args.description, "type": "DESCRIPTION", "mechanism": "MANUAL"},
                    {"text": summary_text, "type": "SUMMARY", "mechanism": "MANUAL"},
                ],
                "tags": args.tag or [],
                "files": args.file or [],
                "websites": website_urls,
            },
        }
        emit(plan, args.format)
        return 0

    model = _pick_model(client, args.model)
    payload = {
        "name": args.name or args.description[:120],
        "model": model,
        "mechanism": "EXTERNAL_AGENT",
        "annotations": [
            {"text": args.description, "type": "DESCRIPTION", "mechanism": "MANUAL"},
            {"text": summary_text, "type": "SUMMARY", "mechanism": "MANUAL"},
        ],
    }
    st, created = client.post("/workstream_summaries/create", payload)
    if st >= 400 or not isinstance(created, dict) or "id" not in created:
        if st == 401:
            raise PiecesRestError(
                "HTTP 401 Unauthenticated on POST /workstream_summaries/create. "
                "Local PiecesOS has no signed-in user cache.",
                status=401,
                state="SIGNED_OUT_401",
            )
        raise PiecesRestError(f"POST /workstream_summaries/create failed ({st}): {created}", status=st)

    ws_id = created["id"]

    # Tags + bidirectional verification
    tag_results: list[dict[str, Any]] = []
    for t in args.tag or []:
        tag_id, was_created = _resolve_or_create_tag(client, t)
        ast, _ = client.post(f"/workstream_summary/{ws_id}/tags/associate/{tag_id}")
        if ast not in (200, 204):
            raise PiecesRestError(f"Tag associate failed ({ast}) for tag {t}", status=ast)
        tag_results.append({"text": t, "id": tag_id, "created": was_created})

    # File anchors
    anchor_results: list[dict[str, Any]] = []
    for fpath in args.file or []:
        p = Path(fpath)
        a_type = "DIRECTORY" if p.is_dir() else "FILE"
        ast, anchor = client.post(
            "/anchors/create",
            {
                "fullpath": str(p),
                "name": p.name or str(p),
                "type": a_type,
                "platform": current_pieces_platform(),
            },
        )
        if ast in (200, 201) and isinstance(anchor, dict) and "id" in anchor:
            client.post(f"/workstream_summary/{ws_id}/anchors/associate/{anchor['id']}")
            anchor_results.append({"path": str(p), "id": anchor["id"]})

    # Websites
    website_results: list[dict[str, Any]] = []
    for url in website_urls:
        wst, site = client.post(
            "/websites/create",
            {"url": url, "name": url, "mechanism": "MANUAL"},
        )
        if wst in (200, 201) and isinstance(site, dict) and "id" in site:
            client.post(f"/workstream_summary/{ws_id}/websites/associate/{site['id']}")
            website_results.append({"url": url, "id": site["id"]})

    # Read-back verification
    vst, verified_ws = client.get(f"/workstream_summary/{ws_id}")
    if vst != 200 or not isinstance(verified_ws, dict):
        raise PiecesRestError(f"Verification GET /workstream_summary/{ws_id} failed ({vst})", status=vst)
    ws_tag_indices = set((verified_ws.get("tags") or {}).get("indices", {}).keys())
    for tr in tag_results:
        tst, verified_tag = client.get(f"/tag/{tr['id']}")
        tag_summaries = set(((verified_tag or {}).get("summaries") or {}).get("indices", {}).keys()) if tst == 200 else set()
        tr["verified_on_summary"] = tr["id"] in ws_tag_indices
        tr["verified_on_tag"] = ws_id in tag_summaries

    emit(
        {
            "workstream_summary_id": ws_id,
            "name": verified_ws.get("name"),
            "created": verified_ws.get("created"),
            "annotation_ids": list((verified_ws.get("annotations") or {}).get("indices", {}).keys()),
            "tags": tag_results,
            "anchors": anchor_results,
            "websites": website_results,
            "verified": all(t["verified_on_summary"] and t["verified_on_tag"] for t in tag_results),
        },
        args.format,
    )
    return 0


def cmd_tag_create(args: argparse.Namespace) -> int:
    client = _require_client(args, connect=not args.dry_run)
    if args.dry_run:
        emit({"dry_run": True, "endpoint": "/tags/create", "payload": {"text": args.text, "mechanism": "MANUAL"}}, args.format)
        return 0
    tag_id, created = _resolve_or_create_tag(client, args.text)
    emit({"id": tag_id, "text": args.text, "created": created}, args.format)
    return 0


def _associate_op(args: argparse.Namespace, action: str) -> int:
    client = _require_client(args, connect=not args.dry_run)
    path = f"/workstream_summary/{args.summary_id}/tags/{action}/{args.tag_id}"
    if args.dry_run:
        emit({"dry_run": True, "method": "POST", "path": path}, args.format)
        return 0
    st, body = client.post(path)
    if st not in (200, 204):
        raise PiecesRestError(f"POST {path} failed ({st}): {body}", status=st)
    emit({"action": action, "summary_id": args.summary_id, "tag_id": args.tag_id, "status": st}, args.format)
    return 0


def _snapshot_one(client: PiecesClient, entity_key: str, item_id: str) -> Any:
    spec = ENTITY_SPECS[entity_key]
    if spec["single_method"] == "BATCH":
        st, body = client.post(spec["batch_path"], {spec["batch_req_key"]: [item_id]})
        if st >= 400:
            raise PiecesRestError(f"POST {spec['batch_path']} failed ({st}): {body}", status=st)
        items = (body.get(spec["batch_resp_key"]) or {}).get("iterable", [])
        if not items:
            raise PiecesRestError(f"{entity_key} '{item_id}' not found", status=404)
        return items[0]
    path = spec["single_path"].format(id=urllib.parse.quote(item_id, safe=""))
    if spec["single_method"] == "POST":
        st, body = client.post(path, {})
    else:
        st, body = client.get(path)
    if st >= 400:
        raise PiecesRestError(f"{spec['single_method']} {path} failed ({st}): {body}", status=st)
    return body


def cmd_snapshot(args: argparse.Namespace) -> int:
    entity_key = _resolve_entity(args.entity)
    client = _require_client(args)
    emit(_snapshot_one(client, entity_key, args.id), args.format, compact_schema=True)
    return 0


def cmd_batch_snapshot(args: argparse.Namespace) -> int:
    entity_key = _resolve_entity(args.entity)
    spec = ENTITY_SPECS[entity_key]
    client = _require_client(args)

    ids: list[str] = []
    for raw in args.ids:
        for part in raw.split(","):
            part = part.strip()
            if part:
                ids.append(part)
    if not ids:
        raise PiecesRestError("At least one ID must be passed via --ids.")

    st, body = client.post(spec["batch_path"], {spec["batch_req_key"]: ids})
    if st == 200 and isinstance(body, dict) and spec["batch_resp_key"] in body:
        emit(body, args.format, compact_schema=True)
        return 0

    # Safe fallback via concurrent single snapshots if a batch endpoint returns error
    results: list[Any] = []
    errors: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(ids))) as pool:
        futs = {pool.submit(_snapshot_one, client, entity_key, i): i for i in ids}
        for fut in concurrent.futures.as_completed(futs):
            item_id = futs[fut]
            try:
                results.append(fut.result())
            except Exception as exc:
                errors.append({"id": item_id, "error": str(exc)})
    emit({"entity": entity_key, "iterable": results, "errors": errors}, args.format, compact_schema=True)
    return 0


def cmd_identifiers(args: argparse.Namespace) -> int:
    client = _require_client(args)
    raw_type = args.type.strip().upper().replace("-", "_")
    # Map entity aliases if someone passes singular e.g. workstream_summary
    if raw_type.lower() in ENTITY_ALIASES:
        mat_type = ENTITY_SPECS[ENTITY_ALIASES[raw_type.lower()]]["material_type"] or raw_type
    else:
        mat_type = raw_type

    payload: dict[str, Any] = {"material_type": mat_type, "limit": args.limit}
    created: dict[str, Any] = {}
    if args.created_after:
        created["from"] = {"value": args.created_after}
    if args.created_before:
        created["to"] = {"value": args.created_before}
    if created:
        payload["created"] = created

    st, body = client.post("/materials/identifiers", payload)
    if st == 200 and isinstance(body, dict) and "identifiers" in body:
        emit(body, args.format, compact_schema=True)
        return 0

    # Fallback: direct identifiers endpoint or bounded transferables=false listing
    matched = next((v for v in ENTITY_SPECS.values() if v.get("material_type") == mat_type), None)
    if matched and matched.get("identifiers_path"):
        fst, fbody = client.get(f"{matched['identifiers_path']}?limit={args.limit}")
        if fst == 200 and isinstance(fbody, dict):
            ids = [x.get("id") for x in fbody.get("iterable", []) if isinstance(x, dict) and x.get("id")]
            emit({"material_type": mat_type, "identifiers": ids[: args.limit], "fallback": matched["identifiers_path"]}, args.format)
            return 0
    if matched and matched.get("collection_path"):
        cst, cbody = client.get(matched["collection_path"])
        if cst == 200 and isinstance(cbody, dict):
            ids = [x.get("id") for x in cbody.get("iterable", []) if isinstance(x, dict) and x.get("id")]
            emit({"material_type": mat_type, "identifiers": ids[: args.limit], "fallback": matched["collection_path"]}, args.format)
            return 0

    raise PiecesRestError(f"POST /materials/identifiers failed ({st}): {body}", status=st)


def _search_entity(
    client: PiecesClient,
    entity_key: str,
    query: str | None,
    mode: str,
    created_from: str | None,
    created_to: str | None,
    threshold: float,
    limit: int,
) -> dict[str, Any]:
    spec = ENTITY_SPECS[entity_key]

    if mode == "vector":
        if spec["vector_supported"] and spec["search_path"]:
            st, body = client.post(
                spec["search_path"],
                {"engines": {"iterable": [{"query": query or "", "embeddings": {}}]}},
            )
            if st == 200 and isinstance(body, dict):
                return {"entity": entity_key, "engine": "embeddings", "results": body.get("iterable", [])[:limit]}
        if spec.get("material_type") in ("WORKSTREAM_SUMMARIES", "WORKSTREAM_EVENTS", "TAGS", "HINTS"):
            st, body = client.post(
                "/materials/search/vector",
                {
                    "query": query or "",
                    "material_type": spec["material_type"],
                    "threshold": threshold,
                    "limit": limit,
                },
            )
            if st == 200 and isinstance(body, dict):
                return {
                    "entity": entity_key,
                    "engine": "materials_vector",
                    "results": body.get("results", [])[:limit],
                }
        # Final fallback to QGPT relevance / FTS
        mode = "fts"

    engine: dict[str, Any] = {}
    if query:
        engine["query"] = query
        if mode in ("fts", "hybrid"):
            engine["full_text"] = {}
    if created_from or created_to:
        temporal_created: dict[str, Any] = {}
        if created_from:
            temporal_created["from"] = {"value": created_from}
        if created_to:
            temporal_created["to"] = {"value": created_to}
        engine["temporal"] = {"created": temporal_created}

    if not spec["search_path"]:
        raise PiecesRestError(f"Entity '{entity_key}' does not expose a /search endpoint; use identifiers + batch-snapshot.")

    st, body = client.post(spec["search_path"], {"engines": {"iterable": [engine]}})
    if st == 200 and isinstance(body, dict):
        return {"entity": entity_key, "engine": mode, "results": body.get("iterable", [])[:limit]}
    raise PiecesRestError(f"POST {spec['search_path']} failed ({st}): {body}", status=st)


def cmd_search(args: argparse.Namespace) -> int:
    client = _require_client(args)
    target = args.entity.strip().lower().replace("-", "_")

    if target == "materials":
        mat_type = (args.material_type or "WORKSTREAM_SUMMARIES").upper()
        st, body = client.post(
            "/materials/search/vector",
            {
                "query": args.query or "",
                "material_type": mat_type,
                "threshold": args.threshold,
                "limit": args.limit,
            },
        )
        if st >= 400:
            raise PiecesRestError(f"POST /materials/search/vector failed ({st}): {body}", status=st)
        emit(body, args.format, compact_schema=True)
        return 0

    if target == "signals":
        st, body = client.post(
            "/signals/search",
            {"engines": {"iterable": [{"query": args.query or "", "embeddings": {}}]}},
        )
        if st == 200:
            emit(body, args.format, compact_schema=True)
            return 0
        q_enc = urllib.parse.quote(args.query or "")
        st2, body2 = client.get(f"/search/neural_code?query={q_enc}")
        if st2 >= 400:
            raise PiecesRestError(f"Signals search failed ({st}/{st2}): {body2}", status=st2)
        emit(body2, args.format, compact_schema=True)
        return 0

    entity_key = _resolve_entity(target)
    res = _search_entity(
        client,
        entity_key,
        args.query,
        args.mode,
        args.created_from,
        args.created_to,
        args.threshold,
        args.limit,
    )
    if args.hydrate and res.get("results"):
        ids = [r.get("identifier") for r in res["results"] if isinstance(r, dict) and r.get("identifier")]
        if ids:
            spec = ENTITY_SPECS[entity_key]
            bst, bbody = client.post(spec["batch_path"], {spec["batch_req_key"]: ids[: args.limit]})
            if bst == 200 and isinstance(bbody, dict):
                res["hydrated"] = (bbody.get(spec["batch_resp_key"]) or {}).get("iterable", [])
    emit(res, args.format, compact_schema=True)
    return 0


def cmd_search_memory(args: argparse.Namespace) -> int:
    client = _require_client(args)
    modalities = args.modality or ["workstream_summary", "workstream_event", "hint", "annotation", "tag", "person", "website"]
    entities = [_resolve_entity(m) for m in modalities if ENTITY_SPECS[_resolve_entity(m)]["search_path"]]

    def _run_one(ek: str) -> dict[str, Any]:
        try:
            r = _search_entity(
                client,
                ek,
                args.query,
                "fts",
                args.created_from,
                args.created_to,
                0.35,
                args.limit,
            )
            hits = r.get("results", [])
            if args.mode != "lean" and hits:
                ids = [h.get("identifier") for h in hits if isinstance(h, dict) and h.get("identifier")]
                if ids:
                    spec = ENTITY_SPECS[ek]
                    bst, bbody = client.post(spec["batch_path"], {spec["batch_req_key"]: ids[: args.limit]})
                    if bst == 200 and isinstance(bbody, dict):
                        r["items"] = (bbody.get(spec["batch_resp_key"]) or {}).get("iterable", [])
            return r
        except Exception as exc:
            return {"entity": ek, "results": [], "error": str(exc)}

    results_by_entity: dict[str, Any] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(entities)))) as pool:
        for res in pool.map(_run_one, entities):
            ek = res["entity"]
            items = res.get("items") or res.get("results") or []
            if args.sort == "recency" and res.get("items"):
                items = sorted(
                    items,
                    key=lambda x: ((x.get("updated") or x.get("created") or {}).get("value") or ""),
                    reverse=True,
                )
            elif args.sort == "relevance" and res.get("results"):
                items = items  # already similarity ordered
            res["count"] = len(items)
            results_by_entity[ek] = res

    emit({"query": args.query, "sort": args.sort, "mode": args.mode, "modalities": results_by_entity}, args.format, compact_schema=True)
    return 0


def cmd_ask_memory(args: argparse.Namespace) -> int:
    client = _require_client(args)
    qgpt_status, qgpt_body = client.post(
        "/qgpt/relevance",
        {"query": args.query, "options": {"database": True, "question": False}},
    )
    fts_entities = ["workstream_summary", "workstream_event"] if args.scope == "ltm" else ["workstream_summary", "hint", "annotation"]
    evidence: dict[str, Any] = {}
    for ek in fts_entities:
        try:
            r = _search_entity(client, ek, args.query, "fts", args.created_from, args.created_to, 0.35, args.limit)
            ids = [h.get("identifier") for h in r.get("results", []) if h.get("identifier")][: args.limit]
            hydrated = []
            if ids:
                spec = ENTITY_SPECS[ek]
                bst, bbody = client.post(spec["batch_path"], {spec["batch_req_key"]: ids})
                if bst == 200 and isinstance(bbody, dict):
                    hydrated = (bbody.get(spec["batch_resp_key"]) or {}).get("iterable", [])
            evidence[ek] = {"matches": r.get("results", []), "hydrated": hydrated}
        except Exception as exc:
            evidence[ek] = {"error": str(exc)}

    emit(
        {
            "query": args.query,
            "scope": args.scope,
            "qgpt_relevance_status": qgpt_status,
            "qgpt_relevance": qgpt_body if qgpt_status == 200 else None,
            "evidence": evidence,
        },
        args.format,
        compact_schema=True,
    )
    return 0


def cmd_persona(args: argparse.Namespace) -> int:
    client = _require_client(args)
    _, user_body = client.get("/user")
    _, persons_body = client.get("/persons?transferables=false")
    _, ann_body = client.post(
        "/annotations/search?transferables=true",
        {"engines": {"iterable": [{"query": "HIERARCHICAL_PROFILE_SUMMARY", "full_text": {}}]}},
    )
    profile_annotations: list[Any] = []
    if isinstance(ann_body, dict) and ann_body.get("iterable"):
        ids = [a.get("identifier") for a in ann_body["iterable"] if a.get("identifier")][:20]
        if ids:
            bst, bbody = client.post("/annotations/batch/fetch", {"annotations": ids})
            if bst == 200 and isinstance(bbody, dict):
                profile_annotations = [
                    a for a in bbody.get("annotations", {}).get("iterable", []) if "PROFILE" in str(a.get("type", "")).upper()
                ]
    emit(
        {
            "user": _redact_user(user_body),
            "persons_count": len((persons_body or {}).get("iterable", [])) if isinstance(persons_body, dict) else 0,
            "persons": (persons_body or {}).get("iterable", [])[:25] if isinstance(persons_body, dict) else [],
            "profile_annotations": profile_annotations,
        },
        args.format,
        compact_schema=True,
    )
    return 0


def cmd_list_gcal_connectors(args: argparse.Namespace) -> int:
    client = _require_client(args)
    st, body = client.get("/connectors?transferables=true")
    if st >= 400 or not isinstance(body, dict):
        raise PiecesRestError(f"GET /connectors failed ({st}): {body}", status=st)
    items = body.get("iterable", [])
    gcal = [c for c in items if "GCAL" in json.dumps(c).upper() or "GOOGLE_CALENDAR" in json.dumps(c).upper()]
    if args.id:
        gcal = [c for c in gcal if c.get("id") == args.id]
    emit(
        {
            "total_connectors": len(items),
            "gcal_connectors": gcal,
            "boundary_note": (
                "Google Calendar event CRUD (get/create/patch/delete) is served through cloud OAuth in the "
                "gated MCP; use native Calendar CLI/MCP tools instead."
            ),
        },
        args.format,
        compact_schema=True,
    )
    return 0


# ---------------------------------------------------------------------------
# Local OS Native Fallbacks (work cleanly even when PiecesOS is offline/401)
# ---------------------------------------------------------------------------

def _chrome_ts_to_iso(webkit_us: int | float | None) -> str | None:
    if not webkit_us:
        return None
    epoch = dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc)
    return (epoch + dt.timedelta(microseconds=int(webkit_us))).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safari_ts_to_iso(cf_sec: int | float | None) -> str | None:
    if cf_sec is None:
        return None
    epoch = dt.datetime(2001, 1, 1, tzinfo=dt.timezone.utc)
    return (epoch + dt.timedelta(seconds=float(cf_sec))).strftime("%Y-%m-%dT%H:%M:%SZ")


def _firefox_ts_to_iso(unix_us: int | float | None) -> str | None:
    if not unix_us:
        return None
    return dt.datetime.fromtimestamp(int(unix_us) / 1_000_000, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _discover_browser_sources(custom_root: str | None = None) -> list[dict[str, Any]]:
    if custom_root:
        root = Path(custom_root)
        found: list[dict[str, Any]] = []
        for p in root.rglob("*"):
            if p.name == "History" and p.is_file():
                found.append({"browser": "chromium", "kind": "history", "path": p})
            elif p.name == "Bookmarks" and p.is_file():
                found.append({"browser": "chromium", "kind": "bookmarks", "path": p})
            elif p.name == "places.sqlite" and p.is_file():
                found.append({"browser": "firefox", "kind": "places", "path": p})
            elif p.name == "History.db" and p.is_file():
                found.append({"browser": "safari", "kind": "history", "path": p})
        return found

    home = Path.home()
    candidates: list[tuple[str, str, Path]] = []
    if platform.system() == "Darwin":
        app_sup = home / "Library" / "Application Support"
        candidates.extend(
            [
                ("chrome", "history", app_sup / "Google/Chrome/Default/History"),
                ("chrome", "bookmarks", app_sup / "Google/Chrome/Default/Bookmarks"),
                ("brave", "history", app_sup / "BraveSoftware/Brave-Browser/Default/History"),
                ("brave", "bookmarks", app_sup / "BraveSoftware/Brave-Browser/Default/Bookmarks"),
                ("edge", "history", app_sup / "Microsoft Edge/Default/History"),
                ("arc", "history", app_sup / "Arc/User Data/Default/History"),
                ("safari", "history", home / "Library/Safari/History.db"),
            ]
        )
        ff_dir = app_sup / "Firefox/Profiles"
        if ff_dir.is_dir():
            for prof in ff_dir.iterdir():
                if (prof / "places.sqlite").is_file():
                    candidates.append(("firefox", "places", prof / "places.sqlite"))
    elif platform.system() == "Windows":
        local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData/Local"))
        roaming = Path(os.environ.get("APPDATA") or (home / "AppData/Roaming"))
        candidates.extend(
            [
                ("chrome", "history", local_app / "Google/Chrome/User Data/Default/History"),
                ("chrome", "bookmarks", local_app / "Google/Chrome/User Data/Default/Bookmarks"),
                ("brave", "history", local_app / "BraveSoftware/Brave-Browser/User Data/Default/History"),
                ("brave", "bookmarks", local_app / "BraveSoftware/Brave-Browser/User Data/Default/Bookmarks"),
                ("edge", "history", local_app / "Microsoft/Edge/User Data/Default/History"),
                ("edge", "bookmarks", local_app / "Microsoft/Edge/User Data/Default/Bookmarks"),
            ]
        )
        ff_dir = roaming / "Mozilla/Firefox/Profiles"
        if ff_dir.is_dir():
            for prof in ff_dir.iterdir():
                if (prof / "places.sqlite").is_file():
                    candidates.append(("firefox", "places", prof / "places.sqlite"))
    else:
        cfg = home / ".config"
        candidates.extend(
            [
                ("chrome", "history", cfg / "google-chrome/Default/History"),
                ("chrome", "bookmarks", cfg / "google-chrome/Default/Bookmarks"),
                ("chromium", "history", cfg / "chromium/Default/History"),
            ]
        )

    return [{"browser": b, "kind": k, "path": p} for b, k, p in candidates if p.is_file()]


def _query_chromium_history(db_path: Path, query: str | None, limit: int) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory() as tmpdir:
        copy_path = Path(tmpdir) / "History.sqlite"
        shutil.copy2(db_path, copy_path)
        conn = sqlite3.connect(f"file:{copy_path.as_posix()}?mode=ro", uri=True)
        try:
            sql = "SELECT url, title, visit_count, last_visit_time FROM urls"
            params: list[Any] = []
            if query:
                sql += " WHERE lower(url) LIKE ? OR lower(title) LIKE ?"
                like = f"%{query.lower()}%"
                params.extend([like, like])
            sql += " ORDER BY last_visit_time DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return [
                {
                    "url": r[0],
                    "title": r[1] or "",
                    "visit_count": r[2],
                    "last_visited": _chrome_ts_to_iso(r[3]),
                }
                for r in rows
            ]
        finally:
            conn.close()


def _query_firefox_places(db_path: Path, query: str | None, limit: int, include_bookmarks: bool) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory() as tmpdir:
        copy_path = Path(tmpdir) / "places.sqlite"
        shutil.copy2(db_path, copy_path)
        conn = sqlite3.connect(f"file:{copy_path.as_posix()}?mode=ro", uri=True)
        try:
            sql = "SELECT url, title, visit_count, last_visit_date FROM moz_places"
            params: list[Any] = []
            if query:
                sql += " WHERE lower(url) LIKE ? OR lower(title) LIKE ?"
                like = f"%{query.lower()}%"
                params.extend([like, like])
            sql += " ORDER BY COALESCE(last_visit_date, 0) DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            out = [
                {
                    "kind": "history",
                    "url": r[0],
                    "title": r[1] or "",
                    "visit_count": r[2],
                    "last_visited": _firefox_ts_to_iso(r[3]),
                }
                for r in rows
            ]
            if include_bookmarks:
                bsql = (
                    "SELECT p.url, COALESCE(b.title, p.title), b.dateAdded "
                    "FROM moz_bookmarks b JOIN moz_places p ON b.fk = p.id"
                )
                bparams: list[Any] = []
                if query:
                    bsql += " WHERE lower(p.url) LIKE ? OR lower(COALESCE(b.title, p.title)) LIKE ?"
                    like = f"%{query.lower()}%"
                    bparams.extend([like, like])
                bsql += " ORDER BY b.dateAdded DESC LIMIT ?"
                bparams.append(limit)
                for r in conn.execute(bsql, bparams).fetchall():
                    out.append(
                        {
                            "kind": "bookmark",
                            "url": r[0],
                            "title": r[1] or "",
                            "added": _firefox_ts_to_iso(r[2]),
                        }
                    )
            return out
        finally:
            conn.close()


def _query_safari_history(db_path: Path, query: str | None, limit: int) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory() as tmpdir:
        copy_path = Path(tmpdir) / "History.db"
        shutil.copy2(db_path, copy_path)
        conn = sqlite3.connect(f"file:{copy_path.as_posix()}?mode=ro", uri=True)
        try:
            sql = (
                "SELECT hi.url, hv.title, hi.visit_count, MAX(hv.visit_time) AS vt "
                "FROM history_items hi LEFT JOIN history_visits hv ON hv.history_item = hi.id "
            )
            params: list[Any] = []
            if query:
                sql += "WHERE lower(hi.url) LIKE ? OR lower(COALESCE(hv.title, '')) LIKE ? "
                like = f"%{query.lower()}%"
                params.extend([like, like])
            sql += "GROUP BY hi.id ORDER BY vt DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return [
                {
                    "url": r[0],
                    "title": r[1] or "",
                    "visit_count": r[2],
                    "last_visited": _safari_ts_to_iso(r[3]),
                }
                for r in rows
            ]
        finally:
            conn.close()


def _walk_chrome_bookmarks(node: Any, needle: str | None, out: list[dict[str, Any]], limit: int) -> None:
    if len(out) >= limit:
        return
    if isinstance(node, dict):
        if node.get("type") == "url":
            url = node.get("url", "")
            name = node.get("name", "")
            if not needle or needle in url.lower() or needle in name.lower():
                out.append({"kind": "bookmark", "title": name, "url": url})
        for child in node.get("children", []) or []:
            _walk_chrome_bookmarks(child, needle, out, limit)
    elif isinstance(node, list):
        for child in node:
            _walk_chrome_bookmarks(child, needle, out, limit)


def cmd_browser_activity(args: argparse.Namespace) -> int:
    sources = _discover_browser_sources(args.browser_root)
    if args.browser:
        sources = [s for s in sources if s["browser"] == args.browser.lower()]

    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    for src in sources:
        if src["kind"] == "bookmarks":
            continue
        try:
            if src["kind"] == "places":
                rows = _query_firefox_places(src["path"], args.query, args.limit, include_bookmarks=False)
            elif src["browser"] == "safari":
                rows = _query_safari_history(src["path"], args.query, args.limit)
            else:
                rows = _query_chromium_history(src["path"], args.query, args.limit)
            for row in rows:
                row["browser"] = src["browser"]
                items.append(row)
        except Exception as exc:
            warnings.append(f"{src['browser']} ({src['path']}): {exc}")

    items.sort(key=lambda x: x.get("last_visited") or "", reverse=True)
    emit({"items": items[: args.limit], "warnings": warnings}, args.format)
    return 0


def cmd_browser_lookup(args: argparse.Namespace) -> int:
    sources = _discover_browser_sources(args.browser_root)
    if args.browser:
        sources = [s for s in sources if s["browser"] == args.browser.lower()]

    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    needle = args.query.lower() if args.query else None

    for src in sources:
        try:
            if src["kind"] == "bookmarks":
                raw = json.loads(src["path"].read_text(encoding="utf-8"))
                found: list[dict[str, Any]] = []
                for root_val in (raw.get("roots") or {}).values():
                    _walk_chrome_bookmarks(root_val, needle, found, args.limit)
                for row in found:
                    row["browser"] = src["browser"]
                items.extend(found)
            elif src["kind"] == "places":
                rows = _query_firefox_places(src["path"], args.query, args.limit, include_bookmarks=True)
                for row in rows:
                    row["browser"] = src["browser"]
                items.extend(rows)
            elif src["browser"] == "safari":
                rows = _query_safari_history(src["path"], args.query, args.limit)
                for row in rows:
                    row["kind"] = "history"
                    row["browser"] = "safari"
                items.extend(rows)
            else:
                rows = _query_chromium_history(src["path"], args.query, args.limit)
                for row in rows:
                    row["kind"] = "history"
                    row["browser"] = src["browser"]
                items.extend(rows)
        except Exception as exc:
            warnings.append(f"{src['browser']} ({src['path']}): {exc}")

    emit({"query": args.query, "items": items[: args.limit], "warnings": warnings}, args.format)
    return 0


def cmd_fs_search_paths(args: argparse.Namespace) -> int:
    root = Path(args.path).expanduser().resolve()
    if not root.exists():
        raise PiecesRestError(f"Path does not exist: {root}")
    skip_dirs = set(args.skip_dir or [".git", "node_modules", "__pycache__", ".venv", "Library"])
    matches: list[str] = []

    for cur, dirs, files in os.walk(root):
        rel = Path(cur).relative_to(root)
        depth = 0 if rel == Path(".") else len(rel.parts)
        if args.max_depth is not None and depth >= args.max_depth:
            dirs[:] = []
        else:
            dirs[:] = [d for d in sorted(dirs) if d not in skip_dirs]

        for name in sorted(dirs if args.type == "dir" else ([] if args.type == "file" else dirs + files)):
            if fnmatch.fnmatch(name.lower(), args.pattern.lower()):
                matches.append(str(Path(cur) / name))
                if len(matches) >= args.limit:
                    emit({"root": str(root), "pattern": args.pattern, "matches": matches}, args.format)
                    return 0
        if args.type == "file":
            for name in sorted(files):
                if fnmatch.fnmatch(name.lower(), args.pattern.lower()):
                    matches.append(str(Path(cur) / name))
                    if len(matches) >= args.limit:
                        emit({"root": str(root), "pattern": args.pattern, "matches": matches}, args.format)
                        return 0

    emit({"root": str(root), "pattern": args.pattern, "matches": matches}, args.format)
    return 0


def cmd_fs_search_text(args: argparse.Namespace) -> int:
    root = Path(args.path).expanduser().resolve()
    if not root.exists():
        raise PiecesRestError(f"Path does not exist: {root}")

    flags = 0 if args.case_sensitive else re.IGNORECASE
    pattern = re.compile(args.pattern if args.regex else re.escape(args.pattern), flags)
    hits: list[dict[str, Any]] = []
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv"}

    files_to_scan: list[Path] = []
    if root.is_file():
        files_to_scan = [root]
    else:
        for cur, dirs, files in os.walk(root):
            dirs[:] = [d for d in sorted(dirs) if d not in skip_dirs]
            for f in sorted(files):
                if args.glob and not fnmatch.fnmatch(f.lower(), args.glob.lower()):
                    continue
                files_to_scan.append(Path(cur) / f)

    for fp in files_to_scan:
        try:
            with fp.open("r", encoding="utf-8", errors="replace") as fh:
                for idx, line in enumerate(fh, 1):
                    if pattern.search(line):
                        hits.append({"file": str(fp), "line": idx, "text": line.rstrip("\r\n")[:400]})
                        if len(hits) >= args.limit:
                            emit({"root": str(root), "query": args.pattern, "matches": hits}, args.format)
                            return 0
        except Exception:
            continue

    emit({"root": str(root), "query": args.pattern, "matches": hits}, args.format)
    return 0


def cmd_fs_read_chunk(args: argparse.Namespace) -> int:
    fp = Path(args.path).expanduser().resolve()
    if not fp.is_file():
        raise PiecesRestError(f"File does not exist: {fp}")
    start = max(1, args.start_line)
    end = args.end_line if args.end_line and args.end_line >= start else start + 199
    lines: list[dict[str, Any]] = []
    total_lines = 0
    with fp.open("r", encoding="utf-8", errors="replace") as fh:
        for idx, line in enumerate(fh, 1):
            total_lines = idx
            if start <= idx <= end:
                lines.append({"line": idx, "text": line.rstrip("\r\n")})
    emit({"file": str(fp), "start_line": start, "end_line": end, "total_lines": total_lines, "lines": lines}, args.format)
    return 0


def _resolve_tz(name: str | None) -> dt.tzinfo:
    """Resolve a timezone cleanly without requiring external tzdata for UTC."""
    if not name or name.strip().upper() in ("UTC", "ETC/UTC", "GMT", "Z"):
        return dt.timezone.utc
    cleaned = name.strip()
    m = re.match(r"^(?:UTC)?([+-])(\d{1,2})(?::?(\d{2}))?$", cleaned, re.IGNORECASE)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours, mins = int(m.group(2)), int(m.group(3) or 0)
        return dt.timezone(sign * dt.timedelta(hours=hours, minutes=mins), name=cleaned)
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise PiecesRestError(
            f"Unknown timezone '{name}'. Install 'tzdata' for IANA zones on Windows or pass UTC/+HH:MM."
        ) from exc


def _parse_iso(ts: str) -> dt.datetime:
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(ts)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def cmd_time_compute(args: argparse.Namespace) -> int:
    tz = _resolve_tz(args.tz)
    if args.op == "now":
        now = dt.datetime.now(tz)
        emit({"iso": now.isoformat(), "utc": now.astimezone(dt.timezone.utc).isoformat(), "tz": str(tz)}, args.format)
        return 0
    if args.op == "add":
        base = _parse_iso(args.timestamp) if args.timestamp else dt.datetime.now(tz)
        out = base + dt.timedelta(days=args.days, hours=args.hours, minutes=args.minutes, seconds=args.seconds)
        emit({"base": base.isoformat(), "result": out.isoformat()}, args.format)
        return 0
    if args.op == "diff":
        if not args.timestamp or not args.to_timestamp:
            raise PiecesRestError("time-compute diff requires --timestamp and --to-timestamp.")
        t1 = _parse_iso(args.timestamp)
        t2 = _parse_iso(args.to_timestamp)
        delta = t2 - t1
        emit({"from": t1.isoformat(), "to": t2.isoformat(), "seconds": delta.total_seconds(), "days": delta.total_seconds() / 86400.0}, args.format)
        return 0
    if args.op == "convert":
        if not args.timestamp:
            raise PiecesRestError("time-compute convert requires --timestamp.")
        base = _parse_iso(args.timestamp)
        emit({"source": base.isoformat(), "converted": base.astimezone(tz).isoformat(), "tz": str(tz)}, args.format)
        return 0
    raise PiecesRestError(f"Unsupported time-compute op: {args.op}")


def cmd_extract_temporal_range(args: argparse.Namespace) -> int:
    tz = _resolve_tz(args.tz)
    now = _parse_iso(args.now).astimezone(tz) if args.now else dt.datetime.now(tz)
    expr = args.expression.strip().lower()

    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if expr in ("today",):
        start, end = start_of_today, start_of_today + dt.timedelta(days=1)
    elif expr in ("yesterday",):
        start, end = start_of_today - dt.timedelta(days=1), start_of_today
    elif expr in ("this week",):
        start = start_of_today - dt.timedelta(days=start_of_today.weekday())
        end = start + dt.timedelta(days=7)
    elif expr in ("last week",):
        end = start_of_today - dt.timedelta(days=start_of_today.weekday())
        start = end - dt.timedelta(days=7)
    elif expr in ("this month",):
        start = start_of_today.replace(day=1)
        end = (start + dt.timedelta(days=32)).replace(day=1)
    elif m := re.match(r"^(?:last|past)\s+(\d+)\s+(minute|minutes|hour|hours|day|days|week|weeks)$", expr):
        n = int(m.group(1))
        unit = m.group(2).rstrip("s")
        delta = {
            "minute": dt.timedelta(minutes=n),
            "hour": dt.timedelta(hours=n),
            "day": dt.timedelta(days=n),
            "week": dt.timedelta(weeks=n),
        }[unit]
        start, end = now - delta, now
    else:
        raise PiecesRestError(
            f"Unrecognized temporal expression '{args.expression}'. "
            "Supported: today, yesterday, 'this week', 'last week', 'this month', 'last N minutes|hours|days|weeks'."
        )

    emit(
        {
            "expression": args.expression,
            "from_utc": start.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "to_utc": end.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "from_local": start.isoformat(),
            "to_local": end.isoformat(),
        },
        args.format,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", default=argparse.SUPPRESS, help="Explicit PiecesOS base URL (e.g. http://127.0.0.1:39300)")
    common.add_argument("--port", type=int, default=argparse.SUPPRESS, help="Explicit PiecesOS localhost port")
    common.add_argument("--timeout", type=float, default=argparse.SUPPRESS, help="HTTP timeout seconds (default 15)")
    common.add_argument("--application-id", default=argparse.SUPPRESS, help="Explicit Pieces /connect application UUID")
    common.add_argument("--format", choices=["json", "toon"], default=argparse.SUPPRESS, help="Output format: json or toon")
    common.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS, help="Preview mutations without sending writes")

    parser = argparse.ArgumentParser(
        prog="pieces_rest.py",
        description="Drop-in localhost OpenAPI REST + native OS replacement for all 69 PiecesOS MCP tools.",
    )
    parser.add_argument("--url", default=None, help="Explicit PiecesOS base URL")
    parser.add_argument("--port", type=int, default=None, help="Explicit PiecesOS localhost port")
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout seconds")
    parser.add_argument("--application-id", default=None, help="Explicit Pieces /connect application UUID")
    parser.add_argument("--format", choices=["json", "toon"], default="json", help="Output format: json or toon")
    parser.add_argument("--dry-run", action="store_true", default=False, help="Preview mutations without writing")

    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("health", parents=[common], help="Diagnose PiecesOS port, REST auth, and MCP status")
    p.set_defaults(func=cmd_health)

    p = sub.add_parser("connect", parents=[common], help="Register application via POST /connect and cache UUID")
    p.set_defaults(func=cmd_connect)

    p = sub.add_parser("models", parents=[common], help="List registered models via GET /models")
    p.add_argument("--match", default=None, help="Filter substring matching name, unique slug, or ID")
    p.add_argument("--summary", action="store_true", help="Return compact model fields")
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_models)

    p = sub.add_parser("persona", parents=[common], help="Read cached user profile, persons, and profile annotations")
    p.set_defaults(func=cmd_persona)

    p = sub.add_parser("create-memory", parents=[common], help="Create WorkstreamSummary with tags, anchors, websites, and verify")
    p.add_argument("--name", default=None, help="WorkstreamSummary title (defaults to truncated description)")
    p.add_argument("--description", required=True, help="DESCRIPTION annotation")
    p.add_argument("--summary", default=None, help="SUMMARY annotation body")
    p.add_argument("--summary-file", default=None, help="Read SUMMARY annotation body from UTF-8 file")
    p.add_argument("--tag", action="append", default=[], help="Repeatable tag text to resolve/create and associate")
    p.add_argument("--file", action="append", default=[], help="Repeatable file/dir path anchor to create and associate")
    p.add_argument("--website", dest="websites", action="append", default=[], help="Repeatable website URL to associate")
    p.add_argument("--model", default=None, help="Preferred model name/unique/UUID")
    p.set_defaults(func=cmd_create_memory)

    p = sub.add_parser("tag-create", parents=[common], help="Find existing tag or create one via POST /tags/create")
    p.add_argument("--text", required=True)
    p.set_defaults(func=cmd_tag_create)

    for action in ("associate", "disassociate"):
        p = sub.add_parser(action, parents=[common], help=f"{action.title()} a tag on a WorkstreamSummary")
        p.add_argument("--summary-id", required=True)
        p.add_argument("--tag-id", required=True)
        p.set_defaults(func=lambda a, act=action: _associate_op(a, act))

    p = sub.add_parser("snapshot", parents=[common], help="Fetch a single entity snapshot across all 15 entity types")
    p.add_argument("--entity", "--type", dest="entity", required=True)
    p.add_argument("--id", required=True)
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("batch-snapshot", parents=[common], help="Batch-fetch multiple entity snapshots across all 15 types")
    p.add_argument("--entity", "--type", dest="entity", required=True)
    p.add_argument("--ids", nargs="+", required=True)
    p.set_defaults(func=cmd_batch_snapshot)

    p = sub.add_parser("identifiers", parents=[common], help="Enumerate bounded identifiers across 14 material types")
    p.add_argument("--type", required=True, help="MaterialType enum (e.g. WORKSTREAM_SUMMARIES, TAGS)")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--created-after", default=None)
    p.add_argument("--created-before", default=None)
    p.set_defaults(func=cmd_identifiers)

    p = sub.add_parser("search", parents=[common], help="Search FTS, vector embeddings, materials vector, or signals")
    p.add_argument("--entity", "--type", dest="entity", required=True, help="Entity type, 'materials', or 'signals'")
    p.add_argument("--query", default=None)
    p.add_argument("--mode", choices=["fts", "vector", "hybrid", "temporal"], default="fts")
    p.add_argument("--material-type", default=None, help="When --entity materials, target MaterialType enum")
    p.add_argument("--threshold", type=float, default=0.35)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--created-from", default=None)
    p.add_argument("--created-to", default=None)
    p.add_argument("--hydrate", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("search-memory", parents=[common], help="Parallel multi-modality memory search with hydration")
    p.add_argument("--query", "--hints", dest="query", required=True)
    p.add_argument("--modality", action="append", default=[])
    p.add_argument("--sort", choices=["relevance", "recency"], default="relevance")
    p.add_argument("--mode", choices=["standard", "lean"], default="standard")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--created-from", default=None)
    p.add_argument("--created-to", default=None)
    p.set_defaults(func=cmd_search_memory)

    p = sub.add_parser("ask-memory", parents=[common], help="Gather local QGPT relevance + FTS evidence for Q&A")
    p.add_argument("--query", "--question", dest="query", required=True)
    p.add_argument("--scope", choices=["memory", "ltm"], default="memory")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--created-from", default=None)
    p.add_argument("--created-to", default=None)
    p.set_defaults(func=cmd_ask_memory)

    p = sub.add_parser("list-gcal-connectors", parents=[common], help="List locally connected Google Calendar connectors")
    p.add_argument("--id", default=None)
    p.set_defaults(func=cmd_list_gcal_connectors)

    p = sub.add_parser("browser-activity", parents=[common], help="Read recent local browser history (offline safe SQLite copy)")
    p.add_argument("--query", default=None)
    p.add_argument("--browser", default=None)
    p.add_argument("--browser-root", default=None, help="Override browser profile root (testing)")
    p.add_argument("--limit", type=int, default=25)
    p.set_defaults(func=cmd_browser_activity)

    p = sub.add_parser("browser-lookup", parents=[common], help="Search local browser history and bookmarks (offline safe)")
    p.add_argument("--query", default=None)
    p.add_argument("--browser", default=None)
    p.add_argument("--browser-root", default=None)
    p.add_argument("--limit", type=int, default=25)
    p.set_defaults(func=cmd_browser_lookup)

    p = sub.add_parser("fs-search-paths", parents=[common], help="Glob search filesystem paths")
    p.add_argument("--path", default=".")
    p.add_argument("--pattern", required=True)
    p.add_argument("--type", choices=["all", "file", "dir"], default="all")
    p.add_argument("--max-depth", type=int, default=None)
    p.add_argument("--skip-dir", action="append", default=[])
    p.add_argument("--limit", type=int, default=100)
    p.set_defaults(func=cmd_fs_search_paths)

    p = sub.add_parser("fs-search-text", parents=[common], help="Search file contents with regex/substring")
    p.add_argument("--path", default=".")
    p.add_argument("--pattern", required=True)
    p.add_argument("--glob", default=None)
    p.add_argument("--regex", action="store_true")
    p.add_argument("--case-sensitive", action="store_true")
    p.add_argument("--limit", type=int, default=100)
    p.set_defaults(func=cmd_fs_search_text)

    p = sub.add_parser("fs-read-chunk", parents=[common], help="Read a bounded line range from a UTF-8 file")
    p.add_argument("--path", required=True)
    p.add_argument("--start-line", type=int, default=1)
    p.add_argument("--end-line", type=int, default=None)
    p.set_defaults(func=cmd_fs_read_chunk)

    p = sub.add_parser("time-compute", parents=[common], help="Deterministic timezone & timedelta calculations")
    p.add_argument("--op", choices=["now", "add", "diff", "convert"], default="now")
    p.add_argument("--timestamp", default=None)
    p.add_argument("--to-timestamp", default=None)
    p.add_argument("--tz", default="UTC")
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--hours", type=int, default=0)
    p.add_argument("--minutes", type=int, default=0)
    p.add_argument("--seconds", type=int, default=0)
    p.set_defaults(func=cmd_time_compute)

    p = sub.add_parser("extract-temporal-range", parents=[common], help="Resolve relative time phrases into ISO UTC bounds")
    p.add_argument("--expression", required=True)
    p.add_argument("--tz", default="UTC")
    p.add_argument("--now", default=None)
    p.set_defaults(func=cmd_extract_temporal_range)

    p = sub.add_parser("external-boundary", parents=[common], help="Show documented host replacement for cloud-gated MCP tools")
    p.add_argument(
        "tool",
        choices=[
            "web_search",
            "get_gcal_event",
            "get_gcal_events",
            "create_gcal_event",
            "patch_gcal_event",
            "delete_gcal_event",
        ],
    )
    p.set_defaults(func=cmd_external_boundary)

    return parser


def cmd_external_boundary(args: argparse.Namespace) -> int:
    if args.tool == "web_search":
        msg = "web_search relies on external Perplexity proxy inside gated MCP. Use the host agent's native search_web tool or curl/fetch instead."
    else:
        msg = f"{args.tool} relies on Google Calendar cloud OAuth inside gated MCP. Use native Calendar CLI/MCP (e.g. gws/gog) instead."
    emit({"tool": args.tool, "state": "EXTERNAL_BOUNDARY", "recommended_alternative": msg}, args.format)
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except PiecesRestError as err:
        emit({"error": str(err), "state": err.state, "status": err.status}, getattr(args, "format", "json"))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
