"""Endpoint serverless POST /api/gemini."""

from __future__ import annotations

import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import get_library, read_json_body, send_json
from recommender import prepare_library_payload, recommend_with_gemini


class handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        try:
            body = read_json_body(self)
            library = get_library(force_sync=False)
            payload = prepare_library_payload(library)
            result = recommend_with_gemini(
                payload,
                mode=body.get("mode", "atmosphere"),
                ref_book_id=body.get("ref_book_id"),
                mood_prompt=body.get("mood_prompt", ""),
                excluded_ids=body.get("excluded_ids") or [],
                filters=body.get("filters") or {},
            )
            send_json(self, HTTPStatus.OK, result)
        except Exception as exc:
            send_json(self, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "message": str(exc)})
