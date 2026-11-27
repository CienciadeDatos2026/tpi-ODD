"""Pruebas de las alertas de contradicción y del agrupamiento de avisos en Gold.

Ejecutar:  python -m unittest tests.test_contradicciones_y_grupos -v
"""
from pathlib import Path
import tempfile
import unittest

import duckdb

from src.gold.blocking import build_avisos_unificados
from src.gold.contradictions import build_flags_contradiccion

# (id, operacion, ambientes, dormitorios, precio_usd, titulo)
AVISOS_TEXTO = [
    ("amb", "venta", 2, None, 100000.0, "hermoso departamento de 3 ambientes en palermo"),
    ("dorm", "venta", None, 1, 100000.0, "casa con 3 dormitorios y patio"),
    ("precio", "venta", None, None, None, "lote en venta usd 45.000 financiado"),
    ("oper", "venta", None, None, 100000.0, "cabaña ideal alquiler temporal en la costa"),
    ("ok", "venta", 3, 2, 100000.0, "departamento de 3 ambientes y 2 dormitorios"),
]

# (id, tipo_propiedad, superficie, ambientes)
AVISOS_GRUPO = [
    ("completo1", "departamento", 50.0, 2),
    ("completo2", "departamento", 50.0, 2),
    ("sin_nada1", "departamento", None, None),
    ("sin_nada2", "departamento", None, None),
    ("sin_amb1", "departamento", 50.0, None),
    ("sin_amb2", "departamento", 50.0, None),
    ("otro1", "otro", 50.0, 2),
    ("otro2", "otro", 50.0, 2),
]


class ContradiccionesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.gold = Path(cls.tmp.name)
        cls.con = duckdb.connect()
        cls.con.execute(
            "CREATE TABLE u(surrogate_aviso_id VARCHAR, tipo_operacion VARCHAR, ambientes BIGINT, dormitorios BIGINT, "
            "precio_usd_normalizado DOUBLE, titulo_limpio VARCHAR, id_origen VARCHAR, fuente_origen VARCHAR, "
            "id_inmobiliaria VARCHAR, superficie_total_m2 DOUBLE, superficie_cubierta_m2 DOUBLE)"
        )
        cls.con.executemany(
            "INSERT INTO u VALUES (?, ?, ?, ?, ?, ?, 'x', 'catalogo', 'INM-1', NULL, NULL)", AVISOS_TEXTO
        )
        cls.con.execute(f"COPY u TO '{(cls.gold / 'avisos_unificados.parquet').as_posix()}' (FORMAT PARQUET)")
        build_flags_contradiccion(cls.con, cls.gold)
        cls.flags = {
            r[0]: (r[1], r[2]) for r in cls.con.execute(
                f"SELECT surrogate_aviso_id, tipo_contradiccion, fragmento_evidencia "
                f"FROM read_parquet('{(cls.gold / 'flags_contradiccion.parquet').as_posix()}')"
            ).fetchall()
        }

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def test_cada_alerta_cita_el_texto_que_la_provoca(self):
        esperado = {"amb": "3 ambientes", "dorm": "3 dormitorios", "precio": "usd 45.000", "oper": "alquiler temporal"}
        for aviso, texto in esperado.items():
            self.assertIn(texto, self.flags[aviso][1], aviso)

    def test_detecta_precio_escrito_en_el_texto_cuando_falta_en_la_ficha(self):
        self.assertEqual(self.flags["precio"][0], "PRECIO_TEXTUAL_FALTANTE")

    def test_aviso_coherente_no_genera_alerta(self):
        self.assertNotIn("ok", self.flags)


class GruposDePropiedadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.con = duckdb.connect()
        cls.con.execute(
            "CREATE TABLE a(surrogate_aviso_id VARCHAR, tipo_propiedad VARCHAR, superficie_total_m2 DOUBLE, "
            "ambientes BIGINT)"
        )
        cls.con.executemany("INSERT INTO a VALUES (?, ?, ?, ?)", AVISOS_GRUPO)
        cls.con.execute(f"""
            COPY (
                SELECT *, surrogate_aviso_id AS id_origen, 'catalogo' AS fuente_origen, 'INM-1' AS id_inmobiliaria,
                    NULL::VARCHAR AS nombre_inmobiliaria, 'venta' AS tipo_operacion, 1000.0 AS precio_usd_normalizado,
                    NULL::DOUBLE AS superficie_cubierta_m2, NULL::BIGINT AS dormitorios,
                    -34.6 AS latitud, -58.4 AS longitud, 'Capital Federal' AS provincia_norm,
                    'Palermo' AS localidad_norm, 'Palermo' AS barrio_norm, NULL::VARCHAR AS direccion_limpia,
                    'aviso' AS titulo_limpio, 'texto' AS descripcion_limpia, DATE '2026-01-01' AS fecha_alta,
                    NULL::DATE AS fecha_baja, TRUE AS es_activo
                FROM a
            ) TO '{(root / 'silver_avisos.parquet').as_posix()}' (FORMAT PARQUET)""")
        cls.con.execute(f"""
            COPY (SELECT 'INM-1' AS id_inmobiliaria, 'Uno' AS razon_social, 'Base' AS plan)
            TO '{(root / 'silver_inmobiliarias.parquet').as_posix()}' (FORMAT PARQUET)""")
        build_avisos_unificados(cls.con, root, root)
        cls.grupos = dict(cls.con.execute(
            "SELECT surrogate_aviso_id, id_grupo_propiedad FROM t_avisos_unificados").fetchall())

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def test_avisos_con_datos_iguales_comparten_grupo(self):
        self.assertEqual(self.grupos["completo1"], self.grupos["completo2"])

    def test_datos_faltantes_o_tipo_otro_no_agrupan(self):
        for a, b in (("sin_nada1", "sin_nada2"), ("sin_amb1", "sin_amb2"), ("otro1", "otro2")):
            self.assertNotEqual(self.grupos[a], self.grupos[b], a)


if __name__ == "__main__":
    unittest.main()
