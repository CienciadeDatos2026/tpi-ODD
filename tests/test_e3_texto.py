"""Pruebas de la entrega 3: enmascarado de datos personales y variables de texto.

Todos los datos de contacto de estas pruebas son inventados.
Ejecutar:  python -m unittest tests.test_e3_texto -v
"""
import tempfile
import unittest
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from src.ml.features import GRUPOS_TEXTO
from src.ml.modelado import umbral_elegido_aparte
from src.nlp.embeddings import MAX_TRAMOS, PALABRAS_POR_TRAMO, tramos, variables_de_embeddings
from src.nlp.privacidad import enmascarar
from src.nlp.variables import comparar, construir_features_texto, pistas


class EnmascaradoTests(unittest.TestCase):
    def assertOculta(self, texto: str, secreto: str, marca: str):
        salida = enmascarar(texto)
        self.assertNotIn(secreto, salida, salida)
        self.assertIn(f"[{marca}]", salida, salida)

    def test_mails_y_enlaces(self):
        self.assertOculta("Escribir a ana.prueba@ejemplo.com.ar hoy", "ana.prueba", "email")
        self.assertOculta("mail: ventas @ ejemplo.com", "ventas @", "email")
        self.assertOculta("visite www.inmobiliariaficticia.com.ar", "ficticia", "url")

    def test_telefonos_en_varios_formatos(self):
        for texto, secreto in (("Tel: 4555-0100", "0100"), ("whatsapp +54 9 11 5555-0100", "5555"),
                               ("llamar al (0379) 154-000111", "000111"), ("consultas 1155550100", "1155550100"),
                               ("contactoagente999-155000111---", "155000111"), ("cel. 15 5555 0100", "0100")):
            self.assertOculta(texto, secreto, "telefono")

    def test_documentos_y_matriculas(self):
        self.assertOculta("CUIT: 20-11111111-2", "11111111", "documento")
        self.assertOculta("CUCICBA 1234", "1234", "matricula")
        self.assertOculta("martillera mat. n° 5678", "5678", "matricula")

    def test_nombres_anunciados(self):
        self.assertOculta("Corredor responsable: Juan Inventado - CPI 111", "inventado", "nombre")
        self.assertOculta("Contacto: Maria Ficticia", "ficticia", "nombre")
        self.assertOculta("comunicarse con el sr. Pedro Falso", "falso", "nombre")
        self.assertOculta("999martillero responsable jose supuesto mat. 12", "supuesto", "nombre")

    def test_no_borra_lo_que_sirve_para_comparar(self):
        texto = ("Lote 578 manzana 21, 1.200 m2, valor U$S 150000, $ 12000000, año 2019-2020, ref#123456, "
                 "código 87654321, mls id # 420001001-12, av. San Martín 1450, piso 3, contacto directo con la naturaleza")
        salida = enmascarar(texto)
        for dato in ("578", "1.200 m2", "150000", "12000000", "2019-2020", "123456", "87654321", "420001001-12",
                     "san martin 1450", "piso 3", "contacto directo con la naturaleza"):
            self.assertIn(dato, salida, salida)

    def test_faltante_queda_vacio(self):
        self.assertEqual(enmascarar(None), "")
        self.assertEqual(enmascarar(np.nan), "")


class PistasTests(unittest.TestCase):
    def test_extrae_piso_lote_y_codigo(self):
        p = pistas("departamento 3 ambientes, 5° piso, contrafrente, sin cochera, 45,5 m2, cod: 30844")
        self.assertEqual(p["piso"], {"5"})
        self.assertEqual(p["ambientes"], {"3"})
        self.assertEqual(p["orientacion"], {"contrafrente"})
        self.assertEqual(p["cochera"], {"no"})
        self.assertEqual(p["codigo"], {"30844"})
        self.assertEqual(p["superficies"], {46})
        self.assertEqual(pistas("lote n° 839 manzana 34")["lote"], {"839"})
        self.assertEqual(pistas("segundo piso")["piso"], {"2"})

    def test_medidas_no_son_numero_de_lote(self):
        self.assertEqual(pistas("lote 300 m2 de 10x30")["lote"], set())
        self.assertEqual(pistas("casa de 2 pisos")["piso"], set())

    def test_comparar_distingue_distinto_de_no_informado(self):
        v = comparar("lote 578 en venta, piso 2", "lote 839 en venta")
        self.assertEqual(v["txt_lote_difiere"], 1.0)
        self.assertTrue(np.isnan(v["txt_piso_difiere"]))     # B no dice el piso
        self.assertEqual(v["txt_n_difieren"], 1.0)
        iguales = comparar("unidad 4, 2 amb", "unidad 4, 2 amb")
        self.assertEqual(iguales["txt_n_difieren"], 0.0)
        self.assertEqual(iguales["txt_n_coinciden"], 2.0)


class VariablesTests(unittest.TestCase):
    def test_variables_desde_un_gold_sintetico(self):
        with tempfile.TemporaryDirectory() as carpeta:
            gold = Path(carpeta)
            con = duckdb.connect()
            # Los avisos g, h e i no están en ningún par: son la muestra con la que se ajusta TF-IDF.
            avisos = pd.DataFrame({
                "surrogate_aviso_id": ["a", "b", "c", "d", "e", "f", "g", "h", "i"],
                "titulo_limpio": ["casa en ayacucho", "casa en ayacucho", None, "depto centro", "depto centro",
                                  "casa quinta", "casa quinta", "lote en barrio norte", "local sobre avenida"],
                "descripcion_limpia": ["luminosa casa sobre ayacucho. tel 4555-0100",
                                       "luminosa casa sobre ayacucho. tel 4555-0999", None,
                                       "departamento centrico con balcon", "departamento centrico con balcon",
                                       "casa quinta con parque", "casa quinta con parque",
                                       "lote amplio en barrio norte", "local comercial sobre avenida"],
                "fecha_alta": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-02-01", "2026-01-01", "2026-02-01",
                                              "2026-01-15", "2026-06-01", "2026-01-01", "2026-01-01"])})
            pares = pd.DataFrame({"id_par": ["p1", "p2", "p3", "p4"], "surrogate_aviso_a": ["a", "a", "d", "f"],
                                  "surrogate_aviso_b": ["b", "c", "e", "d"]})
            for nombre, df in (("avisos_unificados", avisos), ("pares_candidatos", pares)):
                con.register("df_tmp", df)
                con.execute(f"COPY df_tmp TO '{(gold / f'{nombre}.parquet').as_posix()}' (FORMAT PARQUET)")
                con.unregister("df_tmp")
            con.close()
            v = construir_features_texto(["p2", "p1", "p3", "p4"], gold=gold, min_df=1)
        self.assertEqual(list(v.index), ["p2", "p1", "p3", "p4"])
        self.assertEqual(list(v.columns), [c for g, cols in GRUPOS_TEXTO.items() if g != "texto_embeddings"
                                           for c in cols["num"]])
        # Solo cambia el teléfono: una vez oculto, las descripciones son idénticas.
        self.assertEqual(v.loc["p1", "desc_identica"], 1.0)
        self.assertTrue(np.isnan(v.loc["p2", "sim_desc_tfidf"]))   # un aviso sin descripción: sin dato, no 0
        self.assertEqual(v.loc["p3", "desc_repeticiones_max"], 2.0)
        # "casa quinta con parque" vuelve a aparecer en junio, después de la fecha del par p4 (15/01): no cuenta.
        self.assertEqual(v.loc["p4", "desc_repeticiones_max"], 1.0)


class EmbeddingsTests(unittest.TestCase):
    """Con un codificador de mentira: no descarga ni carga ningún modelo."""

    def setUp(self):
        self.recibidos = []

        def codificar(textos):
            self.recibidos.extend(textos)
            return np.array([[t.count("casa"), t.count("lote"), 0.001] for t in textos], dtype=float)

        self.codificar = codificar

    def test_parte_los_textos_largos_en_tramos(self):
        largo = " ".join(["casa"] * (PALABRAS_POR_TRAMO * (MAX_TRAMOS + 2)))
        self.assertEqual(len(tramos(largo)), MAX_TRAMOS)
        self.assertEqual(max(len(t.split()) for t in tramos(largo)), PALABRAS_POR_TRAMO)
        self.assertEqual(tramos("   "), [])

    def test_parecido_por_par_y_faltantes(self):
        textos = pd.DataFrame({"descripcion_a": ["casa amplia", "casa amplia", ""],
                               "descripcion_b": ["casa amplia", "lote baldio", "lote baldio"],
                               "titulo_a": ["casa", "casa", "casa"], "titulo_b": ["casa", "", "lote"]},
                              index=["p1", "p2", "p3"])
        v = variables_de_embeddings(textos, self.codificar)
        self.assertEqual(list(v.index), ["p1", "p2", "p3"])
        self.assertEqual(list(v.columns), GRUPOS_TEXTO["texto_embeddings"]["num"])
        self.assertAlmostEqual(v.loc["p1", "sim_desc_emb"], 1.0)
        self.assertLess(v.loc["p2", "sim_desc_emb"], 0.1)
        self.assertTrue(np.isnan(v.loc["p3", "sim_desc_emb"]))
        self.assertTrue(np.isnan(v.loc["p2", "sim_titulo_emb"]))
        self.assertNotIn("", self.recibidos)


class UmbralAparteTests(unittest.TestCase):
    def setUp(self):
        self.y = np.array([1] * 40 + [0] * 40)
        self.w = np.ones(80)
        self.grupos = np.arange(80)

    def test_predicciones_que_separan_bien(self):
        p = np.where(self.y == 1, 0.9, 0.1)
        r = umbral_elegido_aparte(self.y, p, self.w, self.grupos, repeticiones=3)
        self.assertEqual(r["duplicados_encontrados"], 40)
        self.assertEqual(r["falsos_positivos"], 0)
        self.assertEqual(r["precision"], 1.0)

    def test_sin_umbral_que_alcance_la_precision_no_marca_nada(self):
        r = umbral_elegido_aparte(self.y, np.full(80, 0.5), self.w, self.grupos, repeticiones=3)
        self.assertEqual(r["duplicados_encontrados"], 0)
        self.assertEqual(r["falsos_positivos"], 0)
        self.assertTrue(np.isnan(r["precision"]))


if __name__ == "__main__":
    unittest.main()
