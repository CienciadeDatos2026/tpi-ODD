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

    def __init__(self, nombre, respuestas=None, agotado=False, saturado_veces=0):
        self.nombre, self.modelo = nombre, f"{nombre}-test"
        self.respuestas = list(respuestas or [])
        self.agotado = agotado                # falla permanente (cupo diario)
        self.saturado_veces = saturado_veces  # cantidad de fallas pasajeras (503) antes de responder
        self.mensajes = []

    def generar(self, sistema, mensaje):
        self.mensajes.append(mensaje)
        if self.agotado:
            raise ProveedorNoDisponible("429 cupo diario agotado", permanente=True)
        if self.saturado_veces > 0:
            self.saturado_veces -= 1
            raise ProveedorNoDisponible("503 saturado", espera=1.0)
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

    def cliente(self, *proveedores, usar_cache=True, reintentos=3):
        self.esperas = []
        return ClienteLLM(proveedores, ruta_cache=self.cache, usar_cache=usar_cache, avisar=False,
                          reintentos=reintentos, dormir=self.esperas.append)

    def test_reintenta_error_pasajero_sin_cambiar_de_proveedor(self):
        gemini = Falso("gemini", ["ok"], saturado_veces=2)
        groq = Falso("groq", ["no debería usarse"])
        r = self.cliente(gemini, groq, usar_cache=False).generar("s", "m")
        self.assertEqual(r.proveedor, "gemini")
        self.assertEqual(len(self.esperas), 2)
        self.assertEqual(groq.mensajes, [])

    def test_error_pasajero_persistente_usa_respaldo_solo_para_ese_pedido(self):
        gemini = Falso("gemini", ["segundo pedido"], saturado_veces=3)
        groq = Falso("groq", ["primer pedido"])
        cliente = self.cliente(gemini, groq, usar_cache=False, reintentos=2)
        self.assertEqual(cliente.generar("s", "m1").proveedor, "groq")
        self.assertEqual(cliente.generar("s", "m2").proveedor, "gemini", "Gemini vuelve a probarse en el pedido siguiente")

    def test_lee_la_espera_sugerida(self):
        from src.e4.llm import _es_cupo_diario, _espera_sugerida
        self.assertAlmostEqual(_espera_sugerida("Please try again in 1.98s. Need more"), 1.98)
        self.assertAlmostEqual(_espera_sugerida("try again in 450ms"), 0.45)
        self.assertAlmostEqual(_espera_sugerida("{'retryDelay': '27s'}"), 27.0)
        self.assertTrue(_es_cupo_diario("tokens per day (TPD): Limit 200000"))
        self.assertFalse(_es_cupo_diario("tokens per minute (TPM): Limit 8000"))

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


class TestComparacion(unittest.TestCase):
    def test_columnas_y_filas_en_otro_orden(self):
        from src.e4.evaluar import comparar_resultados
        ref = [("AMBA", 10), ("NEA", 2)]
        self.assertEqual(comparar_resultados(ref, [(2, "NEA"), (10, "AMBA")]), (True, True))

    def test_columnas_de_mas_es_flexible(self):
        from src.e4.evaluar import comparar_resultados
        self.assertEqual(comparar_resultados([("NEA", 2)], [("x1", "NEA", 2)]), (True, False))

    def test_redondeo_y_tipos(self):
        from src.e4.evaluar import comparar_resultados
        self.assertEqual(comparar_resultados([(1.74361,)], [(1.74,)]), (True, True))
        self.assertEqual(comparar_resultados([(4273,)], [(4273.0,)]), (True, True))

    def test_orden_importa_solo_si_se_pide(self):
        from src.e4.evaluar import comparar_resultados
        ref, pred = [("a", 3), ("b", 2)], [("b", 2), ("a", 3)]
        self.assertTrue(comparar_resultados(ref, pred)[0])
        self.assertFalse(comparar_resultados(ref, pred, ordenado=True)[0])

    def test_ranking_acepta_empates_en_cualquier_orden(self):
        from src.e4.evaluar import comparar_resultados
        ref = [("a", 12), ("b", 11), ("c", 11)]
        self.assertTrue(comparar_resultados(ref, [("a", 12), ("c", 11), ("b", 11)], ordenado=True)[0])
        self.assertFalse(comparar_resultados(ref, [("b", 11), ("a", 12), ("c", 11)], ordenado=True)[0])

    def test_distinto_resultado(self):
        from src.e4.evaluar import comparar_resultados
        self.assertFalse(comparar_resultados([("NEA", 2)], [("NEA", 3)])[0])
        self.assertFalse(comparar_resultados([("NEA", 2)], [("NEA", 2), ("AMBA", 1)])[0])
        self.assertFalse(comparar_resultados([("NEA", 2)], [(2,)])[0])

    def test_conjunto_de_preguntas_bien_formado(self):
        from src.e4.evaluar import cargar_preguntas
        from src.e4.text_to_sql import EJEMPLOS
        preguntas = cargar_preguntas()
        self.assertGreaterEqual(len(preguntas), 15)
        self.assertEqual(len({p["id"] for p in preguntas}), len(preguntas))
        ejemplos = {p for p, _ in EJEMPLOS}
        self.assertFalse(ejemplos & {p["pregunta"] for p in preguntas}, "las preguntas de evaluación no pueden ser ejemplos del prompt")


class TestContrato(unittest.TestCase):
    def test_lee_glosario_convenciones_y_diccionario(self):
        from src.e4.contrato import leer_contrato
        c = leer_contrato()
        terminos = {t for t, _, _ in c.glosario}
        self.assertIn("`SIN_DATO`", terminos)
        self.assertIn("Republicación", terminos)
        self.assertTrue(any("Este mes" in x for x in c.convenciones))
        self.assertIn("razon_social", c.tablas["dim_inmobiliaria"].columnas)
        self.assertTrue(c.tablas["fact_par_candidato"].descripcion)

    def test_el_prompt_incluye_el_contrato(self):
        texto = describir_esquema(base_chica())
        self.assertIn("Código de la fuente", texto)  # significado de dim_fuente.id_fuente, tomado del contrato
        self.assertIn("GLOSARIO DEL NEGOCIO", texto)
        self.assertIn("CONVENCIONES", texto)


class TestSubconjunto(unittest.TestCase):
    def test_listado_parcial(self):
        from src.e4.evaluar import es_subconjunto
        ref = [("A",), ("B",), ("C",)]
        self.assertTrue(es_subconjunto(ref, [("A", 1), ("C", 2)]))
        self.assertFalse(es_subconjunto(ref, [("A",), ("Z",)]))
        self.assertFalse(es_subconjunto(ref, []))
        self.assertTrue(es_subconjunto([], []))
