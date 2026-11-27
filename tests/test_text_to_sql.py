"""Pruebas del Text-to-SQL de la E4 con proveedores falsos (no usan red ni gastan cupo)."""

import tempfile
import unittest
from pathlib import Path

import duckdb

from src.e4.esquema import describir_esquema
from src.e4.llm import ClienteLLM, ProveedorNoDisponible
from src.e4.text_to_sql import SQLNoPermitido, TextToSQL, extraer_sql, validar_sql


class Falso:
    """Proveedor que devuelve respuestas fijas en orden y registra los mensajes recibidos."""

    def __init__(self, nombre, respuestas=None, agotado=False):
        self.nombre, self.modelo = nombre, f"{nombre}-test"
        self.respuestas = list(respuestas or [])
        self.agotado = agotado
        self.mensajes = []

    def generar(self, sistema, mensaje):
        self.mensajes.append(mensaje)
        if self.agotado:
            raise ProveedorNoDisponible("429 cupo agotado")
        return self.respuestas.pop(0)


def base_chica():
    con = duckdb.connect()
    con.execute("CREATE TABLE dim_fuente (id_fuente VARCHAR, nombre_fuente VARCHAR)")
    con.execute("INSERT INTO dim_fuente VALUES ('catalogo', 'Catálogo'), ('feed', 'Feed'), ('red_nea', 'Red NEA')")
    return con


class TestTextToSQL(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache.json"

    def tearDown(self):
        self.tmp.cleanup()

    def cliente(self, *proveedores, usar_cache=True):
        return ClienteLLM(proveedores, ruta_cache=self.cache, usar_cache=usar_cache, avisar=False)

    def test_respaldo_cuando_gemini_agota_cupo(self):
        gemini = Falso("gemini", agotado=True)
        groq = Falso("groq", ["uno", "dos"])
        cliente = self.cliente(gemini, groq, usar_cache=False)
        self.assertEqual(cliente.generar("s", "m1").proveedor, "groq")
        cliente.generar("s", "m2")
        self.assertEqual(len(gemini.mensajes), 1, "no se vuelve a probar un proveedor agotado en la sesión")

    def test_sin_proveedores_disponibles(self):
        cliente = self.cliente(Falso("gemini", agotado=True), Falso("groq", agotado=True), usar_cache=False)
        with self.assertRaises(ProveedorNoDisponible):
            cliente.generar("s", "m")

    def test_cache_no_gasta_cupo(self):
        gemini = Falso("gemini", ["respuesta"])
        self.cliente(gemini).generar("s", "m")
        segunda = self.cliente(gemini).generar("s", "m")  # nueva sesión, misma caché en disco
        self.assertTrue(segunda.desde_cache)
        self.assertEqual(segunda.texto, "respuesta")
        self.assertEqual(len(gemini.mensajes), 1)

    def test_extraer_sql(self):
        self.assertEqual(extraer_sql("Acá va:\n```sql\nSELECT 1;\n```"), "SELECT 1")
        self.assertEqual(extraer_sql("SELECT 2"), "SELECT 2")
        self.assertIsNone(extraer_sql("NO_RESPONDIBLE"))

    def test_validar_sql(self):
        con = base_chica()
        validar_sql(con, "WITH x AS (SELECT 1 AS a) SELECT a FROM x")
        for malo in ["DROP TABLE dim_fuente", "SELECT 1; SELECT 2", "SELECT * FROM read_csv('secreto.csv')",
                     "SELECT * FROM 'datos.parquet'", "ATTACH 'otra.db'", "PRAGMA database_list", ""]:
            with self.subTest(sql=malo), self.assertRaises(SQLNoPermitido):
                validar_sql(con, malo)

    def test_corrige_con_el_error(self):
        llm = Falso("gemini", ["```sql\nSELECT nombre FROM dim_fuente\n```",
                               "```sql\nSELECT COUNT(*) AS n FROM dim_fuente\n```"])
        r = TextToSQL(cliente=self.cliente(llm), con=base_chica()).preguntar("¿Cuántas fuentes hay?")
        self.assertTrue(r.ok)
        self.assertEqual(r.filas, [(3,)])
        self.assertEqual(len(r.intentos), 2)
        self.assertIn("nombre", llm.mensajes[1], "el segundo pedido incluye el error del primero")

    def test_bloquea_escritura_aunque_el_llm_insista(self):
        llm = Falso("gemini", ["DELETE FROM dim_fuente"] * 3)
        con = base_chica()
        r = TextToSQL(cliente=self.cliente(llm), con=con, max_intentos=3).preguntar("borrá todo")
        self.assertFalse(r.ok)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM dim_fuente").fetchone()[0], 3)

    def test_no_respondible(self):
        r = TextToSQL(cliente=self.cliente(Falso("gemini", ["NO_RESPONDIBLE"])), con=base_chica()).preguntar("¿clima?")
        self.assertFalse(r.respondible)

    def test_esquema_incluye_valores(self):
        texto = describir_esquema(base_chica())
        self.assertIn("TABLA dim_fuente", texto)
        self.assertIn("'red_nea'", texto)


if __name__ == "__main__":
    unittest.main()
