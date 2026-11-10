"""Pruebas de la reconstrucción de republicaciones desde el historial (Silver + Gold).

Usan un mini-historial armado a mano, con un caso por cada error que tenía la versión anterior.
Ejecutar:  python -m unittest tests.test_republicaciones -v
"""
from pathlib import Path
import hashlib
import tempfile
import unittest

import duckdb

from src.gold.republications import build_eventos_republicacion
from src.silver.historial import build_silver_historial

# (id_evento, id_aviso, fecha, tipo_evento, precio_nuevo, motivo_baja)
EVENTOS = [
    # FI-1: baja y vuelve a subir 9 días después -> 1 republicación dentro de 30 días.
    ("E01", "FI-1", "2026-01-01", "alta", "100000", None),
    ("E02", "FI-1", "2026-02-01", "baja", None, "retirada por la inmobiliaria"),
    ("E03", "FI-1", "2026-02-10", "alta", "100000", None),
    # FD-3: vuelve a subir 54 días después -> republicación fuera de la ventana de 30 días.
    ("E04", "FD-3", "2025-12-01", "alta", "80000", None),
    ("E05", "FD-3", "2026-01-10", "baja", None, "retirada por el dueño"),
    ("E06", "FD-3", "2026-03-05", "alta", "80000", None),
    # FI-2: alta duplicada el mismo día (precios en distinta escala) y luego baja -> sin republicación.
    ("E07", "FI-2", "2026-01-01", "alta", "95", None),
    ("E08", "FI-2", "2026-01-01", "alta", "95000", None),
    ("E09", "FI-2", "2026-03-01", "baja", None, "vendida"),
    # FI-4: alta y baja el mismo día -> no es republicación.
    ("E10", "FI-4", "2026-01-05", "alta", "50000", None),
    ("E11", "FI-4", "2026-01-05", "baja", None, "alquilada"),
    # Catálogo: ciclo normal sin republicación.
    ("E12", "1001", "2026-01-02", "alta", "70000", None),
    ("E13", "1001", "2026-04-02", "baja", None, "vendida"),
    # Dos avisos DISTINTOS de la misma inmobiliaria: baja de uno y alta del otro dos días después.
    # La versión anterior lo contaba como republicación; ahora no debe contarse.
    ("E14", "FD-5", "2026-01-01", "alta", "60000", None),
    ("E15", "FD-5", "2026-01-10", "baja", None, "retirada por la inmobiliaria"),
    ("E16", "FD-6", "2026-01-12", "alta", "60000", None),
]


def _surrogate(fuente: str, id_origen: str) -> str:
    return hashlib.sha256(f"{fuente}:{id_origen}".encode("utf-8")).hexdigest()


class RepublicacionesDesdeHistorialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.bronze, cls.silver, cls.gold = root / "bronze", root / "silver", root / "gold"
        for d in (cls.bronze, cls.silver, cls.gold):
            d.mkdir()
        cls.con = duckdb.connect()
        cls.con.execute(
            "CREATE TABLE h(id_evento VARCHAR, id_aviso VARCHAR, fecha VARCHAR, tipo_evento VARCHAR, "
            "precio_anterior VARCHAR, precio_nuevo VARCHAR, moneda VARCHAR, motivo_baja VARCHAR)"
        )
        cls.con.executemany(
            "INSERT INTO h VALUES (?, ?, ?, ?, NULL, ?, 'USD', ?)",
            [(e, a, f, t, p, m) for e, a, f, t, p, m in EVENTOS],
        )
        cls.con.execute(f"COPY h TO '{(cls.bronze / 'bronze_historial_publicacion.parquet').as_posix()}' (FORMAT PARQUET)")
        cls.stats_silver = build_silver_historial(cls.con, cls.bronze, cls.silver)

        avisos = [("feed", "FI-1"), ("feed", "FD-3"), ("feed", "FI-2"), ("feed", "FI-4"),
                  ("catalogo", "1001"), ("feed", "FD-5"), ("feed", "FD-6")]
        cls.con.execute(
            "CREATE TABLE u(surrogate_aviso_id VARCHAR, id_origen VARCHAR, fuente_origen VARCHAR, "
            "id_inmobiliaria VARCHAR, razon_social_inmobiliaria VARCHAR)"
        )
        cls.con.executemany(
            "INSERT INTO u VALUES (?, ?, ?, 'INM-1', 'Inmobiliaria Uno')",
            [(_surrogate(f, i), i, f) for f, i in avisos],
        )
        cls.con.execute(f"COPY u TO '{(cls.gold / 'avisos_unificados.parquet').as_posix()}' (FORMAT PARQUET)")
        cls.n_eventos = build_eventos_republicacion(cls.con, cls.silver, cls.gold)
        cls.rows = {
            r[0]: r for r in cls.con.execute(
                f"SELECT id_aviso_origen, dias_transcurridos, dentro_ventana_30d, motivo_baja_declarado, "
                f"tipo_evidencia FROM read_parquet('{(cls.gold / 'eventos_republicacion.parquet').as_posix()}')"
            ).fetchall()
        }

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def test_solo_hay_republicacion_cuando_el_mismo_aviso_vuelve_a_subir(self):
        self.assertEqual(self.n_eventos, 2)
        self.assertEqual(set(self.rows), {"FI-1", "FD-3"})

    def test_avisos_distintos_de_la_misma_inmobiliaria_no_cuentan(self):
        self.assertNotIn("FD-5", self.rows)
        self.assertNotIn("FD-6", self.rows)

    def test_alta_y_baja_el_mismo_dia_no_es_republicacion(self):
        self.assertNotIn("FI-4", self.rows)

    def test_dias_ventana_y_motivo_reales(self):
        self.assertEqual(self.rows["FI-1"][1:], (9, True, "retirada por la inmobiliaria", "historial_mismo_codigo"))
        self.assertEqual(self.rows["FD-3"][1:], (54, False, "retirada por el dueño", "historial_mismo_codigo"))

    def test_silver_enlaza_los_codigos_FI_con_el_aviso_del_feed(self):
        enlazados = self.con.execute(
            f"SELECT COUNT(*) FROM read_parquet('{(self.silver / 'silver_historial_eventos.parquet').as_posix()}') "
            f"WHERE id_aviso_origen = 'FI-1' AND surrogate_aviso_id = '{_surrogate('feed', 'FI-1')}'"
        ).fetchone()[0]
        self.assertEqual(enlazados, 3)

    def test_silver_descarta_altas_duplicadas_y_marca_conflicto_de_precio(self):
        self.assertEqual(self.stats_silver["duplicados_descartados"], 1)
        self.assertEqual(self.stats_silver["duplicados_con_precio_conflictivo"], 1)
        altas = self.con.execute(
            f"SELECT COUNT(*) FROM read_parquet('{(self.silver / 'silver_historial_eventos.parquet').as_posix()}') "
            f"WHERE id_aviso_origen = 'FI-2' AND tipo_evento = 'alta'"
        ).fetchone()[0]
        self.assertEqual(altas, 1)


if __name__ == "__main__":
    unittest.main()
