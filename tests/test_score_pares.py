"""Pruebas del score de pares candidatos: un dato faltante no puede contar como coincidencia.

Ejecutar:  python -m unittest tests.test_score_pares -v
"""
from pathlib import Path
import tempfile
import unittest

import duckdb

from src.gold.blocking import build_pares_candidatos

TITULO = "Departamento luminoso de dos ambientes en venta"
OTRO_TITULO = "Casa quinta con pileta y parrilla amplia"

# (id, bloque, id_inmobiliaria, precio_usd, superficie, ambientes, lat, lon, titulo)
AVISOS = [
    # A: no hay nada comparable salvo títulos distintos. La versión anterior igual los emparejaba (score ~0.78).
    ("a1", "A", "I1", None, None, None, None, None, TITULO),
    ("a2", "A", "I2", None, None, None, None, None, OTRO_TITULO),
    # B: los cinco campos coinciden.
    ("b1", "B", "I1", 100000.0, 50.0, 2, -34.6, -58.4, TITULO),
    ("b2", "B", "I2", 100000.0, 50.0, 2, -34.6, -58.4, TITULO),
    # C: faltan superficie y ambientes, pero precio, ubicación y título coinciden (peso 0.55).
    ("c1", "C", "I1", 90000.0, None, None, -34.6, -58.4, TITULO),
    ("c2", "C", "I2", 90000.0, None, None, -34.6, -58.4, TITULO),
    # E: solo coinciden precio y título (peso 0.40, insuficiente).
    ("e1", "E", "I1", 80000.0, None, None, None, None, TITULO),
    ("e2", "E", "I2", 80000.0, None, None, None, None, TITULO),
]


class ScoreParesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.gold = Path(cls.tmp.name)
        cls.con = duckdb.connect()
        cls.con.execute(
            "CREATE TABLE u(surrogate_aviso_id VARCHAR, fuente_origen VARCHAR, id_inmobiliaria VARCHAR, "
            "tipo_propiedad VARCHAR, precio_usd_normalizado DOUBLE, superficie_total_m2 DOUBLE, ambientes BIGINT, "
            "direccion_limpia VARCHAR, titulo_limpio VARCHAR, latitud DOUBLE, longitud DOUBLE, "
            "id_bloque_espacial VARCHAR, fecha_alta DATE, fecha_baja DATE)"
        )
        cls.con.executemany(
            "INSERT INTO u VALUES (?, 'catalogo', ?, 'departamento', ?, ?, ?, NULL, ?, ?, ?, ?, DATE '2026-01-01', NULL)",
            [(i, inm, p, s, a, t, la, lo, b) for i, b, inm, p, s, a, la, lo, t in AVISOS],
        )
        cls.con.execute(f"COPY u TO '{(cls.gold / 'avisos_unificados.parquet').as_posix()}' (FORMAT PARQUET)")
        cls.n = build_pares_candidatos(cls.con, cls.gold)
        cols = ["surrogate_aviso_a", "score_similitud_global", "peso_evidencia", "n_campos_comparables",
                "ratio_dif_superficie", "dif_ambientes", "zona_decision"]
        cls.pares = {
            r[0]: dict(zip(cols, r)) for r in cls.con.execute(
                f"SELECT {', '.join(cols)} FROM read_parquet('{(cls.gold / 'pares_candidatos.parquet').as_posix()}')"
            ).fetchall()
        }

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def test_pares_sin_datos_comparables_no_se_emparejan(self):
        self.assertNotIn("a1", self.pares)

    def test_evidencia_insuficiente_no_alcanza_aunque_coincidan_precio_y_titulo(self):
        self.assertNotIn("e1", self.pares)

    def test_pares_completos_puntuan_alto_con_toda_la_evidencia(self):
        b = self.pares["b1"]
        self.assertEqual((b["score_similitud_global"], b["peso_evidencia"], b["n_campos_comparables"]), (1.0, 1.0, 5))

    def test_faltantes_quedan_en_null_y_el_score_usa_solo_lo_comparable(self):
        c = self.pares["c1"]
        self.assertIsNone(c["ratio_dif_superficie"])
        self.assertIsNone(c["dif_ambientes"])
        self.assertEqual(c["n_campos_comparables"], 3)
        self.assertAlmostEqual(c["peso_evidencia"], 0.55)
        self.assertEqual(c["score_similitud_global"], 1.0)

    def test_solo_quedan_los_pares_esperados_y_ninguno_se_unifica_solo(self):
        self.assertEqual(self.n, 2)
        self.assertEqual({p["zona_decision"] for p in self.pares.values()}, {"revision_humana"})


if __name__ == "__main__":
    unittest.main()
