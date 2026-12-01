"""Pruebas unitarias del motor de recomendación y utilidades."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from recommender import _extract_interaction_text, prepare_library_payload, recommend_book


def _sample_library() -> dict:
    return {
        "synced_at": "2026-12-01T12:00:00+00:00",
        "books": [
            {
                "id": "b-ref",
                "title": "El Imperio Final",
                "status": "Leído",
                "read_date": "2026-10-01",
                "author_ids": ["a1"],
                "genre_ids": ["g1", "g2"],
                "series_ids": ["s1"],
                "saga_number": 1,
                "colors": ["Negro", "Rojo"],
                "tones": ["Épico", "Oscuro"],
                "paces": ["Adictivo"],
                "description": "Un mundo cubierto de ceniza y niebla con magia alomántica.",
                "english": False,
                "total_pages": 670,
            },
            {
                "id": "b-saga-2",
                "title": "El Pozo de la Ascensión",
                "status": "Por leer",
                "author_ids": ["a1"],
                "genre_ids": ["g1", "g2"],
                "series_ids": ["s1"],
                "saga_number": 2,
                "colors": ["Gris"],
                "tones": ["Tenso"],
                "paces": ["Fluido"],
                "description": "Segunda parte de Nacidos de la Bruma.",
                "english": False,
                "total_pages": 780,
            },
            {
                "id": "b-exact-genre",
                "title": "La Quinta Estación",
                "status": "Por leer",
                "author_ids": ["a2"],
                "genre_ids": ["g1", "g2"],
                "series_ids": ["s2"],
                "saga_number": 1,
                "colors": ["Negro"],
                "tones": ["Oscuro"],
                "paces": ["Denso"],
                "description": "Fantasía postapocalíptica galardonada con el Hugo.",
                "english": False,
                "total_pages": 450,
            },
            {
                "id": "b-radical-en",
                "title": "Legends & Lattes",
                "status": "Por terminar",
                "author_ids": ["a3"],
                "genre_ids": ["g3"],
                "series_ids": [],
                "saga_number": None,
                "colors": ["Marrón"],
                "tones": ["Cozy"],
                "paces": ["Fluido"],
                "description": "An orc retires to open a cozy coffee shop.",
                "english": True,
                "total_pages": 310,
                "read_pages": 155,
            },
            {
                "id": "b-saga2-book2",
                "title": "El Portal de los Obeliscos",
                "status": "Por leer",
                "author_ids": ["a2"],
                "genre_ids": ["g1"],
                "series_ids": ["s2"],
                "saga_number": 2,
                "colors": ["Azul"],
                "tones": ["Oscuro"],
                "paces": ["Denso"],
                "description": "Segundo libro de la Tierra Fragmentada.",
                "english": False,
                "total_pages": 430,
            },
        ],
        "authors": {
            "a1": {"id": "a1", "name": "Brandon Sanderson"},
            "a2": {"id": "a2", "name": "N. K. Jemisin"},
            "a3": {"id": "a3", "name": "Travis Baldree"},
        },
        "genres": {
            "g1": {"id": "g1", "name": "Fantasía"},
            "g2": {"id": "g2", "name": "Distopía"},
            "g3": {"id": "g3", "name": "Cozy"},
        },
        "series": {
            "s1": {"id": "s1", "name": "Nacidos de la Bruma"},
            "s2": {"id": "s2", "name": "La Tierra Fragmentada"},
        },
    }


class RecommenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = prepare_library_payload(_sample_library())

    def test_stats_and_unfinished_progress(self) -> None:
        self.assertEqual(self.payload["stats"]["read"], 1)
        self.assertEqual(self.payload["stats"]["unfinished"], 1)
        self.assertEqual(self.payload["stats"]["pending"], 3)
        cozy = next(b for b in self.payload["candidates"] if b["id"] == "b-radical-en")
        self.assertEqual(cozy["progress_pct"], 50)

    def test_same_genre_exact_excludes_same_author(self) -> None:
        res = recommend_book(self.payload, mode="same_genre", ref_book_id="b-ref")
        self.assertTrue(res["ok"])
        self.assertEqual(res["book"]["id"], "b-exact-genre")

    def test_continue_saga_picks_lowest_pending_number(self) -> None:
        res = recommend_book(self.payload, mode="continue_saga", ref_book_id="b-ref")
        self.assertTrue(res["ok"])
        self.assertEqual(res["book"]["id"], "b-saga-2")

    def test_similar_saga_picks_first_book_of_other_series(self) -> None:
        res = recommend_book(self.payload, mode="similar_saga", ref_book_id="b-ref")
        self.assertTrue(res["ok"])
        self.assertEqual(res["book"]["id"], "b-exact-genre")

    def test_radical_change_and_english(self) -> None:
        res_rad = recommend_book(self.payload, mode="radical_change", ref_book_id="b-ref")
        self.assertTrue(res_rad["ok"])
        self.assertEqual(res_rad["book"]["id"], "b-radical-en")

        res_en = recommend_book(self.payload, mode="english")
        self.assertTrue(res_en["ok"])
        self.assertEqual(res_en["book"]["id"], "b-radical-en")

    def test_by_color_and_exclusions(self) -> None:
        res = recommend_book(
            self.payload,
            mode="by_color",
            ref_book_id="b-ref",
            excluded_ids=["b-exact-genre"],
        )
        self.assertFalse(res["ok"])

    def test_cocktail_filters(self) -> None:
        res = recommend_book(
            self.payload,
            mode="cocktail",
            filters={"english_only": True, "unfinished_only": True, "standalone_only": True, "max_pages": 350},
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["book"]["id"], "b-radical-en")

    def test_extract_interaction_text(self) -> None:
        sample = {
            "steps": [
                {"type": "thought", "summary": "..."},
                {"type": "model_output", "content": [{"type": "text", "text": '{"winner_index": 0}'}]},
            ]
        }
        self.assertEqual(_extract_interaction_text(sample), '{"winner_index": 0}')


if __name__ == "__main__":
    unittest.main()
