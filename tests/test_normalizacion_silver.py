"""Pruebas de la lectura de importes, fechas, texto e inmobiliarias en Silver.

Cada caso reproduce un error observado en las fuentes.
Ejecutar:  python -m unittest tests.test_normalizacion_silver -v
"""
import datetime
import unittest

import duckdb

from src.silver.normalizers.dates import sql_fecha
from src.silver.normalizers.numeric import sql_importe
from src.silver.normalizers.taxonomy import index_agencies, resolve_nea_agency
from src.silver.normalizers.text import register_html_decoder


class _ConsultaSQL(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = duckdb.connect()

    @classmethod
    def tearDownClass(cls):
        cls.con.close()

    def evaluar(self, expresion: str, valor):
        return self.con.execute(f"SELECT {expresion} FROM (SELECT ?::VARCHAR AS v)", [valor]).fetchone()[0]


class ImportesTests(_ConsultaSQL):
    def test_el_punto_de_miles_no_se_lee_como_decimal(self):
        for texto, esperado in (("370.000", 370000.0), ("9.500", 9500.0), ("1.250.000", 1250000.0)):
            self.assertEqual(self.evaluar(sql_importe("v"), texto), esperado, texto)

    def test_decimales_con_punto_y_formato_latino_se_conservan(self):
        casos = (("350000.0", 350000.0), ("1234.567", 1234.567), ("0.500", 0.5), ("999.9999999999999", 999.9999999999999),
                 ("200.588,93", 200588.93), ("999,99", 999.99), ("95", 95.0), ("0.0", 0.0))
        for texto, esperado in casos:
            self.assertAlmostEqual(self.evaluar(sql_importe("v"), texto), esperado, msg=texto)

    def test_faltantes_y_texto_no_numerico_quedan_nulos(self):
        for texto in (None, "", "consultar"):
            self.assertIsNone(self.evaluar(sql_importe("v"), texto), texto)


class FechasTests(_ConsultaSQL):
    def test_lee_los_formatos_de_las_fuentes(self):
        casos = (("2026-06-24", datetime.date(2026, 6, 24)), ("24/06/2026", datetime.date(2026, 6, 24)),
                 ("05-04-2026", datetime.date(2026, 4, 5)), ("9-abr-2026", datetime.date(2026, 4, 9)),
                 ("05-Ago-2025", datetime.date(2025, 8, 5)), ("19/set/2025", datetime.date(2025, 9, 19)),
                 ("2025-03-02 10:30:00", datetime.date(2025, 3, 2)))
        for texto, esperada in casos:
            self.assertEqual(self.evaluar(sql_fecha("v"), texto), esperada, texto)

    def test_vacios_e_ilegibles_quedan_nulos(self):
        for texto in (None, "", "sin dato", "31/02/2026"):
            self.assertIsNone(self.evaluar(sql_fecha("v"), texto), texto)


class DescripcionesTests(_ConsultaSQL):
    def test_decodifica_entidades_html(self):
        register_html_decoder(self.con)
        self.assertEqual(self.evaluar("decodificar_html(v)", "ba&ntilde;o&nbsp;y&nbsp;cocina &amp; patio"),
                         "baño y cocina & patio")
        self.assertIsNone(self.evaluar("decodificar_html(v)", None))
        self.assertEqual(self.evaluar("decodificar_html(v)", "spa &" + "amp;" * 17 + " gym&amp;nbsp;ya"), "spa & gym ya")


class InmobiliariasNeaTests(unittest.TestCase):
    CRM = index_agencies([("INM-1", "Bonpland Home"), ("INM-2", "Bonpland Propiedades"),
                          ("INM-3", "Nombre Repetido"), ("INM-4", "Nombre Repetido")])

    def test_reutiliza_el_id_del_crm_ignorando_mayusculas_y_espacios(self):
        self.assertEqual(resolve_nea_agency("  bonpland   HOME ", self.CRM), ("INM-1", "Bonpland Home"))

    def test_no_une_inmobiliarias_que_se_diferencian_por_una_palabra(self):
        self.assertNotEqual(resolve_nea_agency("Bonpland Home", self.CRM)[0],
                            resolve_nea_agency("Bonpland Propiedades", self.CRM)[0])
        self.assertNotEqual(resolve_nea_agency("Bonpland Home")[0], resolve_nea_agency("Bonpland Propiedades")[0])

    def test_nombre_desconocido_o_ambiguo_recibe_id_sintetico_estable(self):
        for nombre in ("Otra Agencia", "Nombre Repetido", None):
            primero = resolve_nea_agency(nombre, self.CRM)
            self.assertTrue(primero[0].startswith("INM-NEA-"), nombre)
            self.assertEqual(primero, resolve_nea_agency(nombre, self.CRM))


if __name__ == "__main__":
    unittest.main()
