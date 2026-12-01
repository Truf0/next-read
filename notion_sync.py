"""Sincronización de bases de datos de Notion a caché local JSON (compatible con local y Vercel)."""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
PROJECT_DIR = Path(__file__).resolve().parent
IS_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
DATA_DIR = Path("/tmp/next-read-data") if IS_SERVERLESS else (PROJECT_DIR / "data")
CACHE_PATH = DATA_DIR / "library.json"
SCHEMA_PATH = PROJECT_DIR / "schema.json"


def load_dotenv(env_path: Path | None = None) -> None:
    """Carga variables KEY=VALUE desde .env sin dependencias externas."""
    target = env_path or (PROJECT_DIR / ".env")
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def extract_notion_id(raw_value: str) -> str:
    """Extrae un UUID de 32 caracteres hexadecimales desde una URL o ID de Notion."""
    cleaned = raw_value.strip().split("?", 1)[0].split("#", 1)[0]
    uuid_match = re.search(
        r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
        cleaned,
    )
    if uuid_match:
        return uuid_match.group(1).lower()

    hex_match = re.search(r"([0-9a-fA-F]{32})(?:/)?$", cleaned)
    if hex_match:
        h = hex_match.group(1).lower()
        return f"{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"

    raise ValueError(
        "No se pudo reconocer un ID válido de base de datos en NOTION_DATABASE_ID."
    )


def _notion_request(method: str, path: str, token: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url=f"{NOTION_API_BASE}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def query_all_pages(database_id: str, token: str) -> list[dict[str, Any]]:
    """Obtiene todas las páginas de una base de datos de Notion manejando paginación."""
    pages: list[dict[str, Any]] = []
    start_cursor: str | None = None

    while True:
        body: dict[str, Any] = {"page_size": 100}
        if start_cursor:
            body["start_cursor"] = start_cursor
        response = _notion_request("POST", f"/databases/{database_id}/query", token, body)
        pages.extend(response.get("results", []))
        if not response.get("has_more"):
            break
        start_cursor = response.get("next_cursor")
        if not start_cursor:
            break

    return pages


def _prop_text(prop: dict[str, Any] | None) -> str:
    if not prop:
        return ""
    ptype = prop.get("type")
    if ptype in {"title", "rich_text"}:
        return "".join(part.get("plain_text", "") for part in prop.get(ptype, [])).strip()
    if ptype == "formula":
        formula = prop.get("formula") or {}
        if formula.get("type") == "string":
            return (formula.get("string") or "").strip()
    return ""


def _prop_status_or_select(prop: dict[str, Any] | None) -> str:
    if not prop:
        return ""
    ptype = prop.get("type")
    if ptype in {"status", "select"}:
        val = prop.get(ptype)
        return (val.get("name") or "").strip() if isinstance(val, dict) else ""
    return ""


def _prop_multi_select(prop: dict[str, Any] | None) -> list[str]:
    if not prop or prop.get("type") != "multi_select":
        return []
    return [item.get("name", "").strip() for item in prop.get("multi_select", []) if item.get("name")]


def _prop_number(prop: dict[str, Any] | None) -> float | None:
    if not prop:
        return None
    ptype = prop.get("type")
    if ptype == "number":
        return prop.get("number")
    if ptype == "formula":
        formula = prop.get("formula") or {}
        val = formula.get("number") if formula.get("number") is not None else formula.get("string")
        try:
            return float(val) if val is not None and str(val).strip() != "" else None
        except (TypeError, ValueError):
            return None
    if ptype == "rich_text":
        txt = _prop_text(prop)
        try:
            return float(txt) if txt else None
        except ValueError:
            return None
    return None


def _prop_checkbox(prop: dict[str, Any] | None) -> bool:
    if not prop or prop.get("type") != "checkbox":
        return False
    return bool(prop.get("checkbox"))


def _prop_date(prop: dict[str, Any] | None) -> tuple[str | None, str | None]:
    if not prop or prop.get("type") != "date":
        return None, None
    date_obj = prop.get("date")
    if not isinstance(date_obj, dict):
        return None, None
    return date_obj.get("start"), date_obj.get("end")


def _prop_relations(prop: dict[str, Any] | None) -> list[str]:
    if not prop or prop.get("type") != "relation":
        return []
    return [item["id"] for item in prop.get("relation", []) if item.get("id")]


def _prop_first_file_url(prop: dict[str, Any] | None, page_obj: dict[str, Any] | None = None) -> str | None:
    if prop and prop.get("type") == "files":
        for f in prop.get("files", []):
            ftype = f.get("type")
            if ftype in {"external", "file"}:
                url = (f.get(ftype) or {}).get("url")
                if url:
                    return url
    if page_obj:
        cover = page_obj.get("cover")
        if isinstance(cover, dict):
            ctype = cover.get("type")
            if ctype in {"external", "file"}:
                return (cover.get(ctype) or {}).get("url")
    return None


def _rating_to_int(rating_str: str) -> int | None:
    count = rating_str.count("🌻")
    return count if count > 0 else None


def _discover_database_ids(token: str) -> dict[str, str]:
    raw_db_id = os.environ.get("NOTION_DATABASE_ID", "").strip()
    if SCHEMA_PATH.exists():
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        root_id = schema.get("root_database_id")
        databases = schema.get("databases", {})
        if root_id:
            result: dict[str, str] = {"libros": root_id}
            root_props = (databases.get(root_id) or {}).get("properties", {})
            for key, prop_name in [("series", "Saga"), ("generos", "Género"), ("autores", "Autor")]:
                rel_id = (root_props.get(prop_name) or {}).get("relation_database_id")
                if rel_id:
                    result[key] = rel_id
            return result

    if not raw_db_id:
        raise RuntimeError("Falta NOTION_DATABASE_ID en .env o variables de entorno y no existe schema.json.")
    root_id = extract_notion_id(raw_db_id)
    db_obj = _notion_request("GET", f"/databases/{root_id}", token)
    props = db_obj.get("properties", {})
    result = {"libros": root_id}
    for key, prop_name in [("series", "Saga"), ("generos", "Género"), ("autores", "Autor")]:
        rel_id = ((props.get(prop_name) or {}).get("relation") or {}).get("database_id")
        if rel_id:
            result[key] = rel_id
    return result


def _normalize_book(page: dict[str, Any]) -> dict[str, Any]:
    props = page.get("properties", {})
    date_start, date_end = _prop_date(props.get("Fecha Lectura"))
    finish_date = date_end or date_start
    pub_start, _ = _prop_date(props.get("Fecha de publicación"))
    rating_raw = _prop_status_or_select(props.get("Valoración"))

    return {
        "id": page["id"],
        "url": page.get("url"),
        "title": _prop_text(props.get("Título")) or "(Sin título)",
        "status": _prop_status_or_select(props.get("Estado")),
        "read_date": finish_date,
        "rating_raw": rating_raw,
        "rating": _rating_to_int(rating_raw),
        "favorite": _prop_checkbox(props.get("Favorito")),
        "english": _prop_checkbox(props.get("Inglés")),
        "total_pages": _prop_number(props.get("Paginas Totales")),
        "read_pages": _prop_number(props.get("Paginas Leídas")),
        "saga_number": _prop_number(props.get("Nº Saga")),
        "publisher": _prop_status_or_select(props.get("Editorial")),
        "tones": _prop_multi_select(props.get("Tono")),
        "paces": _prop_multi_select(props.get("Ritmo")),
        "narrators": _prop_multi_select(props.get("Narrador")),
        "colors": _prop_multi_select(props.get("Color")),
        "description": _prop_text(props.get("Descripción")),
        "published_date": pub_start,
        "cover_url": _prop_first_file_url(props.get("Portada"), page),
        "author_ids": _prop_relations(props.get("Autor")),
        "genre_ids": _prop_relations(props.get("Género")),
        "series_ids": _prop_relations(props.get("Saga")),
        "author_text_fallback": _prop_text(props.get("Texto Autor")),
        "series_text_fallback": _prop_text(props.get("Texto Saga")),
    }


def _normalize_author(page: dict[str, Any]) -> dict[str, Any]:
    props = page.get("properties", {})
    return {
        "id": page["id"],
        "name": _prop_text(props.get("Nombre")) or "(Autor desconocido)",
        "avatar_url": _prop_first_file_url(props.get("Perfil"), page),
    }


def _normalize_genre(page: dict[str, Any]) -> dict[str, Any]:
    props = page.get("properties", {})
    return {
        "id": page["id"],
        "name": _prop_text(props.get("Nombre")) or "(Sin género)",
    }


def _normalize_series(page: dict[str, Any]) -> dict[str, Any]:
    props = page.get("properties", {})
    return {
        "id": page["id"],
        "name": _prop_text(props.get("Nombre")) or "(Serie sin nombre)",
        "status": _prop_status_or_select(props.get("Estado")),
        "banner_url": _prop_first_file_url(props.get("Banner"), page),
    }


def sync_from_notion() -> dict[str, Any]:
    """Descarga en paralelo libros, autores, géneros y series de Notion y guarda caché JSON."""
    load_dotenv()
    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Falta NOTION_TOKEN en el archivo .env o en las variables de entorno.")

    db_ids = _discover_database_ids(token)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            key: pool.submit(query_all_pages, db_id, token)
            for key, db_id in db_ids.items()
            if db_id
        }
        results = {key: fut.result() for key, fut in futures.items()}

    books_raw = results.get("libros", [])
    authors_raw = results.get("autores", [])
    genres_raw = results.get("generos", [])
    series_raw = results.get("series", [])

    library = {
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "books": len(books_raw),
            "authors": len(authors_raw),
            "genres": len(genres_raw),
            "series": len(series_raw),
        },
        "books": [_normalize_book(p) for p in books_raw],
        "authors": {p["id"]: _normalize_author(p) for p in authors_raw},
        "genres": {p["id"]: _normalize_genre(p) for p in genres_raw},
        "series": {p["id"]: _normalize_series(p) for p in series_raw},
    }

    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(library, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass

    return library


DEFAULT_CACHE_TTL_SECONDS = 2400


def load_cached_library(max_age_seconds: int | None = DEFAULT_CACHE_TTL_SECONDS) -> dict[str, Any] | None:
    """Carga library.json si existe y no ha superado max_age_seconds (para no servir URLs S3 de Notion caducadas)."""
    if not CACHE_PATH.exists():
        return None
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if max_age_seconds is not None:
        synced_raw = data.get("synced_at")
        if not synced_raw:
            return None
        try:
            synced = datetime.fromisoformat(synced_raw)
            age = (datetime.now(timezone.utc) - synced).total_seconds()
            if age > max_age_seconds:
                return None
        except ValueError:
            return None
    return data


ALLOWED_STATUSES = {"Por terminar", "Por leer", "Leyendo", "Leído"}


def update_book_status(page_id: str, new_status: str) -> dict[str, Any]:
    """Actualiza el estado de un libro en Notion y refresca el caché local si existe."""
    if new_status not in ALLOWED_STATUSES:
        raise ValueError(f"Estado no válido: {new_status}")

    load_dotenv()
    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Falta NOTION_TOKEN para actualizar Notion.")

    _notion_request(
        "PATCH",
        f"/pages/{page_id}",
        token,
        {"properties": {"Estado": {"status": {"name": new_status}}}},
    )

    cached = load_cached_library()
    if cached and isinstance(cached.get("books"), list):
        for book in cached["books"]:
            if book.get("id") == page_id:
                book["status"] = new_status
                break
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            CACHE_PATH.write_text(json.dumps(cached, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    return {"id": page_id, "status": new_status}

