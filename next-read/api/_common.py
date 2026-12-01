"""Utilidades compartidas para las funciones serverless de Vercel (/api/*)."""

from __future__ import annotations

import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from notion_sync import load_cached_library, sync_from_notion
from recommender import prepare_library_payload


def get_library(force_sync: bool = False) -> dict[str, Any]:
    """Obtiene la biblioteca desde caché reciente (/tmp) o sincroniza desde Notion."""
    if not force_sync:
        cached = load_cached_library(max_age_seconds=300)
        if cached is not None:
            return cached
    return sync_from_notion()


def read_json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    """Lee y decodifica el cuerpo JSON de una petición POST."""
    length = int(handler.headers.get("Content-Length") or "0")
    if length <= 0:
        return {}
    raw = handler.rfile.read(length).decode("utf-8")
    return json.loads(raw) if raw.strip() else {}


def send_json(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def handle_library_request(handler: BaseHTTPRequestHandler, force_sync: bool = False) -> None:
    try:
        library = get_library(force_sync=force_sync)
        payload = prepare_library_payload(library)
        send_json(handler, HTTPStatus.OK, payload)
    except Exception as exc:
        send_json(handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
