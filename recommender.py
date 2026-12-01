"""Motor de recomendación literaria y puente con Gemini Interactions API."""

from __future__ import annotations

import json
import os
import random
import urllib.error
import urllib.request
from collections import Counter
from typing import Any

from notion_sync import load_dotenv

GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_API_REVISION = "2026-05-20"
GEMINI_MODEL = "gemini-3.8-flash"

READ_KEYWORDS = ("leído", "terminado", "finished", "leídos")
READING_KEYWORDS = ("leyendo", "en curso", "reading")


def _safe_float(val: Any, default: float = 9999.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _classify_bucket(status: str) -> str:
    low = (status or "").strip().lower()
    if any(k in low for k in READ_KEYWORDS):
        return "read"
    if "por terminar" in low:
        return "unfinished"
    if any(k in low for k in READING_KEYWORDS):
        return "reading"
    return "pending"


def _resolve_names(ids: list[str], table: dict[str, dict[str, Any]], fallback_text: str = "") -> list[str]:
    names = [table[item_id]["name"] for item_id in ids if item_id in table and table[item_id].get("name")]
    if not names and fallback_text:
        names = [part.strip() for part in fallback_text.split(",") if part.strip()]
    return names


def enrich_book(book: dict[str, Any], library: dict[str, Any]) -> dict[str, Any]:
    """Devuelve una representación lista para UI/recomendación con nombres resueltos."""
    authors_map = library.get("authors", {})
    genres_map = library.get("genres", {})
    series_map = library.get("series", {})

    author_names = _resolve_names(
        book.get("author_ids", []),
        authors_map,
        book.get("author_text_fallback", ""),
    )
    genre_names = _resolve_names(book.get("genre_ids", []), genres_map)
    series_names = _resolve_names(
        book.get("series_ids", []),
        series_map,
        book.get("series_text_fallback", ""),
    )

    bucket = _classify_bucket(book.get("status", ""))
    total_pages = book.get("total_pages")
    read_pages = book.get("read_pages")
    progress_pct = None
    if total_pages and total_pages > 0 and read_pages is not None:
        progress_pct = max(0, min(100, round((read_pages / total_pages) * 100)))

    return {
        "id": book["id"],
        "url": book.get("url"),
        "title": book.get("title") or "(Sin título)",
        "status": book.get("status") or "",
        "bucket": bucket,
        "is_unfinished": bucket == "unfinished",
        "authors": author_names,
        "author_display": ", ".join(author_names) if author_names else "Autor desconocido",
        "author_ids": book.get("author_ids", []),
        "genres": genre_names,
        "genre_ids": book.get("genre_ids", []),
        "series": series_names[0] if series_names else "",
        "series_ids": book.get("series_ids", []),
        "saga_number": book.get("saga_number"),
        "colors": book.get("colors", []),
        "tones": book.get("tones", []),
        "paces": book.get("paces", []),
        "narrators": book.get("narrators", []),
        "description": book.get("description", ""),
        "english": bool(book.get("english", False)),
        "favorite": bool(book.get("favorite", False)),
        "rating": book.get("rating"),
        "read_date": book.get("read_date"),
        "total_pages": total_pages,
        "read_pages": read_pages,
        "progress_pct": progress_pct,
        "publisher": book.get("publisher") or "",
        "cover_url": book.get("cover_url"),
    }


def prepare_library_payload(library: dict[str, Any]) -> dict[str, Any]:
    """Construye la respuesta ligera para el frontend con libros enriquecidos y facetas."""
    enriched = [
        enrich_book(book, library)
        for book in library.get("books", [])
        if (book.get("title") or "").strip() not in {"", "(Sin título)", "Sin título"}
    ]

    read_books = sorted(
        [b for b in enriched if b["bucket"] == "read"],
        key=lambda b: (b.get("read_date") or "", b["title"].lower()),
        reverse=True,
    )
    candidates = [b for b in enriched if b["bucket"] in {"pending", "unfinished"}]
    reading_books = [b for b in enriched if b["bucket"] == "reading"]

    all_genres = sorted({g for b in candidates for g in b["genres"]})
    all_tones = sorted({t for b in candidates for t in b["tones"]})
    all_paces = sorted({p for b in candidates for p in b["paces"]})
    all_colors = sorted({c for b in candidates for c in b["colors"]})

    genre_counts = Counter(g for b in candidates for g in b["genres"])
    tone_counts = Counter(t for b in candidates for t in b["tones"])
    pace_counts = Counter(p for b in candidates for p in b["paces"])
    color_counts = Counter(c for b in candidates for c in b["colors"])

    # Sagas activas (al menos 1 leído y al menos 1 pendiente)
    series_buckets: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for b in enriched:
        sname = b.get("series")
        if not sname:
            continue
        entry = series_buckets.setdefault(sname, {"read": [], "pending": [], "all": []})
        entry["all"].append(b)
        if b["bucket"] == "read":
            entry["read"].append(b)
        elif b["bucket"] in {"pending", "unfinished"}:
            entry["pending"].append(b)

    active_series: list[dict[str, Any]] = []
    for sname, grp in series_buckets.items():
        if grp["read"] and grp["pending"]:
            ordered_pending = sorted(grp["pending"], key=lambda x: _safe_float(x.get("saga_number")))
            total_n = len(grp["all"])
            read_n = len(grp["read"])
            active_series.append({
                "name": sname,
                "read_count": read_n,
                "total_count": total_n,
                "pending_count": len(ordered_pending),
                "progress_pct": round((read_n / total_n) * 100) if total_n else 0,
                "next_book": ordered_pending[0],
            })
    active_series.sort(key=lambda s: (-s["progress_pct"], -s["read_count"], s["name"]))

    return {
        "synced_at": library.get("synced_at"),
        "stats": {
            "total": len(enriched),
            "read": len(read_books),
            "pending": sum(1 for b in candidates if not b["is_unfinished"]),
            "unfinished": sum(1 for b in candidates if b["is_unfinished"]),
            "reading": len(reading_books),
            "english_candidates": sum(1 for b in candidates if b["english"]),
            "with_description": sum(1 for b in candidates if len(b["description"]) >= 20),
        },
        "facets": {
            "genres": all_genres,
            "tones": all_tones,
            "paces": all_paces,
            "colors": all_colors,
        },
        "tbr_analytics": {
            "top_genres": [{"name": k, "count": v} for k, v in genre_counts.most_common(8)],
            "top_tones": [{"name": k, "count": v} for k, v in tone_counts.most_common(8)],
            "top_paces": [{"name": k, "count": v} for k, v in pace_counts.most_common(6)],
            "top_colors": [{"name": k, "count": v} for k, v in color_counts.most_common(8)],
            "active_series": active_series[:12],
        },
        "read_books": read_books,
        "candidates": candidates,
        "reading_books": reading_books,
    }


def _first_per_series(books: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_series: dict[str, tuple[float, dict[str, Any]]] = {}
    for book in books:
        series_name = book.get("series")
        num = book.get("saga_number")
        if series_name and num is not None:
            n = _safe_float(num)
            if series_name not in by_series or n < by_series[series_name][0]:
                by_series[series_name] = (n, book)
    return [pair[1] for pair in by_series.values()]


def _exclude_ids(books: list[dict[str, Any]], excluded_ids: set[str]) -> list[dict[str, Any]]:
    if not excluded_ids:
        return books
    filtered = [b for b in books if b["id"] not in excluded_ids]
    return filtered


def recommend_book(
    payload: dict[str, Any],
    mode: str,
    ref_book_id: str | None = None,
    excluded_ids: list[str] | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejecuta una recomendación determinista sobre la estantería enriquecida."""
    candidates = list(payload.get("candidates", []))
    read_books = payload.get("read_books", [])
    excluded = set(excluded_ids or [])

    ref = None
    if ref_book_id:
        for b in read_books + candidates + payload.get("reading_books", []):
            if b["id"] == ref_book_id:
                ref = b
                break
    if ref is None and read_books:
        ref = read_books[0]

    pool = _exclude_ids(candidates, excluded)
    match_badge = ""
    reason = ""
    alternatives: list[dict[str, Any]] = []

    if mode == "same_genre":
        if not ref or not ref["genre_ids"]:
            return {"ok": False, "message": "El libro de referencia no tiene géneros asignados."}
        g_ref = set(ref["genre_ids"])
        a_ref = set(ref["author_ids"])
        non_same_author = [b for b in pool if not set(b["author_ids"]).intersection(a_ref)]

        exact = [b for b in non_same_author if set(b["genre_ids"]) == g_ref]
        expanded = [b for b in non_same_author if g_ref.issubset(set(b["genre_ids"])) and set(b["genre_ids"]) != g_ref]
        concentrated = [
            b for b in non_same_author
            if b["genre_ids"] and set(b["genre_ids"]).issubset(g_ref) and set(b["genre_ids"]) != g_ref
        ]

        if exact:
            chosen = random.choice(exact)
            match_badge = "Match Exacto · 100% pureza"
            reason = f"Comparte exactamente los mismos géneros que {ref['title']}."
            alternatives = [b for b in exact if b["id"] != chosen["id"]][:2]
        elif expanded:
            chosen = random.choice(expanded)
            match_badge = "Match Expandido"
            reason = f"Incluye todos los géneros de {ref['title']} más algún matiz nuevo."
            alternatives = [b for b in expanded if b["id"] != chosen["id"]][:2]
        elif concentrated:
            chosen = random.choice(concentrated)
            match_badge = "Match Concentrado"
            reason = f"Destila la esencia principal de {ref['title']}."
            alternatives = [b for b in concentrated if b["id"] != chosen["id"]][:2]
        else:
            return {"ok": False, "message": "No quedan libros pendientes que encajen con estos géneros."}

    elif mode == "same_author":
        if not ref or not ref["author_ids"]:
            return {"ok": False, "message": "El libro seleccionado no tiene autor asignado."}
        a_ref = set(ref["author_ids"])
        matches = [b for b in pool if set(b["author_ids"]).intersection(a_ref)]
        if not matches:
            return {"ok": False, "message": "No te quedan libros pendientes de este autor."}
        chosen = random.choice(matches)
        match_badge = "Mismo Autor"
        reason = f"Para seguir disfrutando de la pluma de {ref['author_display']}."
        alternatives = [b for b in matches if b["id"] != chosen["id"]][:2]

    elif mode == "radical_change":
        if not ref:
            return {"ok": False, "message": "Elige un libro de referencia primero."}
        g_ref = set(ref["genre_ids"])
        matches = [b for b in pool if not any(g in g_ref for g in b["genre_ids"])]
        if not matches:
            return {"ok": False, "message": "¡No quedan géneros totalmente opuestos en tus pendientes!"}
        chosen = random.choice(matches)
        match_badge = "Cambio Radical"
        reason = f"Rompe por completo con el registro de {ref['title']}."
        alternatives = [b for b in matches if b["id"] != chosen["id"]][:2]

    elif mode == "english":
        matches = [b for b in pool if b.get("english")]
        if not matches:
            return {"ok": False, "message": "No tienes libros pendientes marcados en inglés."}
        chosen = random.choice(matches)
        match_badge = "Reto en Inglés"
        reason = "Directo de tu estantería de lectura en inglés."
        alternatives = [b for b in matches if b["id"] != chosen["id"]][:2]

    elif mode == "continue_saga":
        if not ref or not ref.get("series"):
            return {"ok": False, "message": "El libro seleccionado no pertenece a ninguna saga."}
        saga_name = ref["series"]
        matches = [b for b in pool if b.get("series") == saga_name and b.get("saga_number") is not None]
        if not matches:
            return {"ok": False, "message": f"¡Estás al día con {saga_name}!"}
        ordered = sorted(matches, key=lambda b: _safe_float(b.get("saga_number")))
        chosen = ordered[0]
        match_badge = f"Continuar Saga · {saga_name}"
        reason = f"Siguiente entrega pendiente en {saga_name}."
        alternatives = ordered[1:3]

    elif mode == "similar_saga":
        if not ref:
            return {"ok": False, "message": "Elige un libro de referencia primero."}
        g_ref = set(ref["genre_ids"])
        saga_cands = [
            b for b in pool
            if b.get("series")
            and b.get("series") != ref.get("series")
            and (not g_ref or len(g_ref.intersection(set(b["genre_ids"]))) >= 1)
        ]
        starters = _first_per_series(saga_cands)
        if not starters:
            return {"ok": False, "message": "No hay nuevas sagas de este género listas para empezar."}
        chosen = random.choice(starters)
        match_badge = "Nueva Saga Afín"
        reason = f"Primer libro pendiente de una saga que comparte terreno con {ref['title']}."
        alternatives = [b for b in starters if b["id"] != chosen["id"]][:2]

    elif mode == "by_color":
        if not ref or not ref.get("colors"):
            return {"ok": False, "message": "El libro seleccionado no tiene colores asignados en Notion."}
        c_ref = set(ref["colors"])
        matches = [b for b in pool if set(b.get("colors", [])).intersection(c_ref)]
        if not matches:
            return {"ok": False, "message": "No quedan libros pendientes con esta paleta cromática."}
        chosen = random.choice(matches)
        shared = ", ".join(sorted(c_ref.intersection(set(chosen.get("colors", [])))))
        match_badge = f"Paleta · {shared}"
        reason = f"Comparte estética cromática ({shared}) con {ref['title']}."
        alternatives = [b for b in matches if b["id"] != chosen["id"]][:2]

    elif mode == "cocktail":
        flt = filters or {}
        matches = list(pool)
        if flt.get("genre"):
            matches = [b for b in matches if flt["genre"] in b["genres"]]
        if flt.get("tone"):
            matches = [b for b in matches if flt["tone"] in b["tones"]]
        if flt.get("pace"):
            matches = [b for b in matches if flt["pace"] in b["paces"]]
        if flt.get("color"):
            matches = [b for b in matches if flt["color"] in b["colors"]]
        if flt.get("english_only"):
            matches = [b for b in matches if b["english"]]
        if flt.get("unfinished_only"):
            matches = [b for b in matches if b["is_unfinished"]]
        if flt.get("standalone_only"):
            matches = [b for b in matches if not b["series"]]
        if flt.get("max_pages"):
            max_p = _safe_float(flt["max_pages"], 99999.0)
            matches = [b for b in matches if b["total_pages"] is not None and b["total_pages"] <= max_p]

        if not matches:
            return {"ok": False, "message": "Ningún libro pendiente cumple todos esos filtros combinados."}
        chosen = random.choice(matches)
        match_badge = f"Cóctel Personalizado · {len(matches)} encajan"
        reason = "Elegido al azar entre los libros que cumplen tu combinación exacta."
        alternatives = [b for b in matches if b["id"] != chosen["id"]][:2]

    else:  # surprise
        if not pool:
            return {"ok": False, "message": "No quedan candidatos disponibles (prueba limpiar descartes)."}
        chosen = random.choice(pool)
        match_badge = "Destino Aleatorio"
        reason = "Una elección sin filtros directos desde tu estantería pendiente."
        alternatives = [b for b in pool if b["id"] != chosen["id"]][:2]

    return {
        "ok": True,
        "mode": mode,
        "match_badge": match_badge,
        "reason": reason,
        "book": chosen,
        "alternatives": alternatives,
    }


def _extract_interaction_text(data: dict[str, Any]) -> str:
    """Extrae el texto final de la respuesta del endpoint /v1beta/interactions."""
    steps = data.get("steps") or []
    for step in reversed(steps):
        if step.get("type") == "model_output":
            parts = [
                c.get("text", "")
                for c in (step.get("content") or [])
                if isinstance(c, dict) and c.get("text")
            ]
            if parts:
                return "".join(parts).strip()

    outputs = data.get("outputs") or []
    for out in reversed(outputs):
        if isinstance(out, dict) and out.get("text"):
            return str(out["text"]).strip()

    raise RuntimeError("Gemini no devolvió texto en la respuesta.")


def recommend_with_gemini(
    payload: dict[str, Any],
    mode: str,
    ref_book_id: str | None = None,
    mood_prompt: str = "",
    excluded_ids: list[str] | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Usa Gemini 3.8 Flash (Interactions API) para recomendar por atmósfera o mood libre."""
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "ok": False,
            "missing_key": True,
            "message": "Falta GEMINI_API_KEY en el .env o en las variables de entorno de Vercel para usar el Oráculo IA.",
        }

    candidates = _exclude_ids(list(payload.get("candidates", [])), set(excluded_ids or []))
    flt = filters or {}
    if flt.get("english_only"):
        candidates = [b for b in candidates if b.get("english")]
    if flt.get("unfinished_only"):
        candidates = [b for b in candidates if b.get("is_unfinished")]
    if flt.get("max_pages"):
        max_p = _safe_float(flt["max_pages"], 99999.0)
        candidates = [b for b in candidates if b.get("total_pages") is not None and b["total_pages"] <= max_p]

    read_books = payload.get("read_books", [])

    ref = None
    if ref_book_id:
        for b in read_books + payload.get("candidates", []):
            if b["id"] == ref_book_id:
                ref = b
                break

    if mode == "atmosphere":
        if not ref or len(ref.get("description", "")) < 20:
            return {
                "ok": False,
                "message": "El libro de referencia no tiene una descripción suficientemente detallada en Notion.",
            }
        a_ref = set(ref.get("author_ids", []))
        valid = [b for b in candidates if len(b.get("description", "")) >= 20 and not set(b["author_ids"]).intersection(a_ref)]
        if not valid:
            valid = [b for b in candidates if len(b.get("description", "")) >= 20]
        if not valid:
            return {"ok": False, "message": "No hay libros pendientes con descripción en Notion para analizar."}
    else:
        mood = mood_prompt.strip()
        if len(mood) < 3:
            return {"ok": False, "message": "Escribe qué tipo de lectura o atmósfera buscas."}
        valid = [b for b in candidates if len(b.get("description", "")) >= 15 or b.get("tones") or b.get("genres")]
        if not valid:
            return {"ok": False, "message": "No hay candidatos disponibles en este momento."}

    # Limitar a 80 candidatos si la estantería creciera mucho, priorizando variedad
    sample_pool = valid[:80] if len(valid) <= 80 else random.sample(valid, 80)

    lines = []
    for idx, c in enumerate(sample_pool):
        meta = []
        if c["genres"]:
            meta.append(f"Géneros: {', '.join(c['genres'])}")
        if c["tones"]:
            meta.append(f"Tono: {', '.join(c['tones'])}")
        if c["paces"]:
            meta.append(f"Ritmo: {', '.join(c['paces'])}")
        if c["total_pages"]:
            meta.append(f"{int(c['total_pages'])} págs")
        desc = (c.get("description") or "").replace("\n", " ").strip()[:420]
        meta_str = " | ".join(meta)
        lines.append(f"[{idx}] {c['title']} — {c['author_display']} ({meta_str})\nSinopsis: {desc or 'Sin sinopsis'}")

    candidates_block = "\n\n".join(lines)

    if mode == "atmosphere" and ref is not None:
        prompt = (
            "Eres un curador literario experto en atmósferas, tono emocional y estilo.\n"
            "Elige el mejor candidato (y hasta 2 menciones alternativas) que comparta la MISMA ATMÓSFERA, "
            "vibra o tensión emocional que el libro de referencia, aunque la trama sea diferente.\n\n"
            f"LIBRO DE REFERENCIA:\n- Título: {ref['title']}\n- Autor: {ref['author_display']}\n"
            f"- Tonos: {', '.join(ref['tones']) or 'N/D'}\n"
            f"- Sinopsis: {ref['description']}\n\n"
            f"CANDIDATOS:\n{candidates_block}\n\n"
            "Devuelve un JSON con el índice ganador, su explicación en español (cercana y evocadora, 2-3 frases) "
            "y hasta 2 índices alternativos con una razón breve."
        )
    else:
        prompt = (
            "Eres un curador literario experto. El lector te pide una recomendación para su próxima lectura "
            "con esta petición exacta:\n"
            f"\"{mood_prompt.strip()}\"\n\n"
            f"CANDIDATOS DE SU ESTANTERÍA PENDIENTE:\n{candidates_block}\n\n"
            "Elige el libro que mejor encaje con lo que pide (y hasta 2 alternativas). "
            "Responde en español con una explicación cercana y evocadora de 2-3 frases."
        )

    schema = {
        "type": "object",
        "properties": {
            "winner_index": {"type": "integer"},
            "explanation": {"type": "string"},
            "vibe_tags": {"type": "array", "items": {"type": "string"}},
            "runner_ups": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "integer"},
                        "reason": {"type": "string"},
                    },
                    "required": ["index", "reason"],
                },
            },
        },
        "required": ["winner_index", "explanation", "vibe_tags", "runner_ups"],
    }

    body = {
        "model": GEMINI_MODEL,
        "input": prompt,
        "store": False,
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": schema,
        },
    }

    req = urllib.request.Request(
        url=GEMINI_INTERACTIONS_URL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Api-Revision": GEMINI_API_REVISION,
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=28) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        return {"ok": False, "message": f"Error HTTP de Gemini ({exc.code}): {err_text[:280]}"}
    except Exception as exc:
        return {"ok": False, "message": f"No se pudo conectar con Gemini: {exc}"}

    try:
        parsed = json.loads(_extract_interaction_text(raw))
        idx = int(parsed["winner_index"])
        if not (0 <= idx < len(sample_pool)):
            return {"ok": False, "message": "Gemini devolvió un índice fuera de rango. Inténtalo de nuevo."}
        winner = sample_pool[idx]
        alts = []
        for item in parsed.get("runner_ups") or []:
            r_idx = int(item.get("index", -1))
            if 0 <= r_idx < len(sample_pool) and r_idx != idx:
                alt_book = dict(sample_pool[r_idx])
                alt_book["ai_reason"] = item.get("reason", "")
                alts.append(alt_book)
        return {
            "ok": True,
            "mode": mode,
            "match_badge": "Oráculo Gemini · Atmósfera" if mode == "atmosphere" else "Oráculo Gemini · Mood",
            "reason": parsed.get("explanation", ""),
            "vibe_tags": parsed.get("vibe_tags") or [],
            "book": winner,
            "alternatives": alts[:2],
        }
    except Exception as exc:
        return {"ok": False, "message": f"Respuesta inesperada de Gemini: {exc}"}
