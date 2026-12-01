"""Endpoint serverless GET /api/library."""

from __future__ import annotations

import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import handle_library_request


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        handle_library_request(self, force_sync=False)
