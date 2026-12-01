"""Endpoint serverless POST /api/status para actualizar el estado de un libro en Notion."""

from __future__ import annotations

import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import get_library, read_json_body, send_json
from notion_sync import update_book_status
from recommender import prepare_library_payload


class handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        try:
            body = read_json_body(self)
            page_id = (body.get("book_id") or "").strip()
            new_status = (body.get("status") or "Leyendo").strip()
            if not page_id:
                send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "message": "Falta book_id."})
                return

            updated = update_book_status(page_id, new_status)
            library = get_library(force_sync=False)
            payload = prepare_library_payload(library)
            send_json(self, HTTPStatus.OK, {"ok": True, "updated": updated, "library": payload})
        except Exception as exc:
            send_json(self, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "message": str(exc)})
