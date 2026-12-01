"""Servidor web local para Next Read (puerto 8766)."""

from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from notion_sync import load_cached_library, sync_from_notion, update_book_status
from recommender import prepare_library_payload, recommend_book, recommend_with_gemini

PROJECT_DIR = Path(__file__).resolve().parent
WEB_DIR = PROJECT_DIR / "public"
_SYNC_LOCK = threading.Lock()


def _get_or_sync_library() -> dict[str, Any]:
    library = load_cached_library(max_age_seconds=1800)
    if library is not None:
        return library
    with _SYNC_LOCK:
        library = load_cached_library(max_age_seconds=1800)
        if library is not None:
            return library
        return sync_from_notion()


class NextReadHandler(BaseHTTPRequestHandler):
    """Manejador HTTP local que replica las rutas de Vercel."""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/library":
            try:
                library = _get_or_sync_library()
                self._send_json(HTTPStatus.OK, prepare_library_payload(library))
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            return

        rel_path = "index.html" if path in {"/", ""} else path.lstrip("/")
        target_file = (WEB_DIR / rel_path).resolve()
        if not str(target_file).startswith(str(WEB_DIR.resolve())) or not target_file.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Archivo no encontrado"})
            return

        mime, _ = mimetypes.guess_type(str(target_file))
        content_type = (
            f"{mime or 'application/octet-stream'}; charset=utf-8"
            if (mime or "").startswith("text/") or mime == "application/javascript"
            else (mime or "application/octet-stream")
        )
        data = target_file.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/sync":
            try:
                with _SYNC_LOCK:
                    library = sync_from_notion()
                self._send_json(HTTPStatus.OK, prepare_library_payload(library))
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            return

        if path == "/api/recommend":
            try:
                body = self._read_json()
                payload = prepare_library_payload(_get_or_sync_library())
                result = recommend_book(
                    payload,
                    mode=body.get("mode", "same_genre"),
                    ref_book_id=body.get("ref_book_id"),
                    excluded_ids=body.get("excluded_ids") or [],
                    filters=body.get("filters") or {},
                )
                self._send_json(HTTPStatus.OK, result)
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "message": str(exc)})
            return

        if path == "/api/gemini":
            try:
                body = self._read_json()
                payload = prepare_library_payload(_get_or_sync_library())
                result = recommend_with_gemini(
                    payload,
                    mode=body.get("mode", "atmosphere"),
                    ref_book_id=body.get("ref_book_id"),
                    mood_prompt=body.get("mood_prompt", ""),
                    excluded_ids=body.get("excluded_ids") or [],
                    filters=body.get("filters") or {},
                )
                self._send_json(HTTPStatus.OK, result)
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "message": str(exc)})
            return

        if path == "/api/status":
            try:
                body = self._read_json()
                page_id = (body.get("book_id") or "").strip()
                new_status = (body.get("status") or "Leyendo").strip()
                if not page_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "message": "Falta book_id."})
                    return
                updated = update_book_status(page_id, new_status)
                payload = prepare_library_payload(_get_or_sync_library())
                self._send_json(HTTPStatus.OK, {"ok": True, "updated": updated, "library": payload})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "message": str(exc)})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint no encontrado"})


def run_server(host: str = "127.0.0.1", port: int = 8766, open_browser: bool = True) -> None:
    server = ThreadingHTTPServer((host, port), NextReadHandler)
    url = f"http://{host}:{port}"
    print(f"Next Read escuchando en {url} (Ctrl+C para salir)")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCerrando servidor...")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Servidor local de Next Read")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, open_browser=not args.no_browser)
