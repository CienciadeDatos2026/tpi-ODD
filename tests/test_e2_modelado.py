"""Pruebas de variables, métricas, grupos de validación y modelos de la entrega 2 (con datos sintéticos).

Ejecutar:  python -m unittest tests.test_e2_modelado -v
"""
import tempfile
import unittest
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from src.ml.features import GRUPOS_FEATURES, columnas_de, construir_features
from src.ml.modelado import (Experimento, evaluar_experimento, grupos_de_pares, metricas, tabla_umbrales, veredicto)


def gold_sintetico(carpeta: Path, baja_a: str | None, baja_b: str | None) -> None:
    """Gold mínimo con un par: A se publica el 01/01 y B el 01/03 (la fecha del par)."""
    def valor(fecha: str | None) -> str:
        return f"DATE '{fecha}'" if fecha else "CAST(NULL AS DATE)"

    con = duckdb.connect()
    avisos = " UNION ALL ".join(
        f"""SELECT '{aviso}' AS surrogate_aviso_id, 'I1' AS id_inmobiliaria, 'departamento' AS tipo_propiedad,
            'venta' AS tipo_operacion, 100000.0 AS precio_usd_normalizado, 50.0 AS superficie_total_m2,
            45.0 AS superficie_cubierta_m2, 2 AS ambientes, 1 AS dormitorios, -34.6 AS latitud,
            'Palermo' AS barrio_norm, 'bloque' AS id_bloque_espacial, 'grupo' AS id_grupo_propiedad,
            DATE '{alta}' AS fecha_alta, {valor(baja)} AS fecha_baja"""
        for aviso, alta, baja in (("a", "2026-01-01", baja_a), ("b", "2026-03-01", baja_b)))
    tablas = {
        "avisos_unificados": avisos,
        "pares_candidatos": """SELECT 'p' AS id_par, 'a' AS surrogate_aviso_a, 'b' AS surrogate_aviso_b,
            'catalogo' AS fuente_a, 'catalogo' AS fuente_b, FALSE AS es_cruce_interfuente,
            TRUE AS misma_inmobiliaria_flag, 0.0 AS distancia_metros, 0.0 AS ratio_dif_precio,
            0.0 AS ratio_dif_superficie, 0 AS dif_ambientes, 1.0 AS similitud_titulo_jaccard,
            FALSE AS es_terreno_lote_flag""",
        "eventos_republicacion": """SELECT 'r' AS id_republicacion, 'I1' AS id_inmobiliaria,
            DATE '2026-02-01' AS fecha_alta_nuevo""",
    }
    for nombre, consulta in tablas.items():
        con.execute(f"COPY ({consulta}) TO '{(carpeta / f'{nombre}.parquet').as_posix()}' (FORMAT PARQUET)")
    con.close()


def pares_sinteticos(n: int = 120, semilla: int = 0) -> tuple[pd.DataFrame, np.ndarray]:
    """Pares donde las columnas básicas separan bien las clases, con algunos faltantes."""
    rng = np.random.RandomState(semilla)
    y = (rng.rand(n) < 0.4).astype(int)
    num, cat = columnas_de(list(GRUPOS_FEATURES))
    feat = pd.DataFrame(index=[f"p{i}" for i in range(n)])
    for c in num:
        feat[c] = rng.rand(n)
    feat["ratio_dif_precio"] = np.where(y == 1, rng.rand(n) * 0.1, 0.3 + rng.rand(n) * 0.5)
    feat["distancia_metros"] = np.where(y == 1, rng.rand(n) * 20, 50 + rng.rand(n) * 300)
    feat.loc[feat.index[::7], "ratio_dif_superficie"] = np.nan
    feat["par_fuentes"] = rng.choice(["catalogo+catalogo", "catalogo+feed", "feed+feed"], n)
    feat["tipo_propiedad"] = rng.choice(["departamento", "casa", "terreno"], n)
    feat["surrogate_aviso_a"] = [f"a{i}" for i in range(n)]
    feat["surrogate_aviso_b"] = [f"b{i}" for i in range(n)]
    feat["grupo_a"] = [f"g{i}" for i in range(n)]
    feat["grupo_b"] = [f"g{i}" for i in range(n)]
    return feat, y


class ModeladoTests(unittest.TestCase):
    def test_las_variables_no_cambian_con_bajas_posteriores_a_la_fecha_del_par(self):
        resultados = []
        for baja_a, baja_b in ((None, None), ("2026-03-15", "2026-06-01")):
            with tempfile.TemporaryDirectory() as carpeta:
                gold_sintetico(Path(carpeta), baja_a, baja_b)
                resultados.append(construir_features(["p"], gold=Path(carpeta)))
        pd.testing.assert_frame_equal(resultados[0], resultados[1])

    def test_grupos_unen_pares_con_el_mismo_grupo_de_propiedad(self):
        feat, _ = pares_sinteticos(10)
        feat.loc["p0", "grupo_a"] = "comun"
        feat.loc["p5", "grupo_b"] = "comun"
        g = grupos_de_pares(feat)
        self.assertEqual(g[0], g[5])           # comparten grupo de propiedad: van juntos
        self.assertEqual(len(set(g)), 9)       # el resto queda separado

    def test_metricas_perfectas_y_ponderadas(self):
        y = np.array([1, 1, 0, 0])
        p = np.array([0.9, 0.8, 0.2, 0.1])
        m = metricas(y, p, w=np.array([1.0, 1.0, 100.0, 100.0]), umbral=0.5)
        self.assertEqual(m["precision"], 1.0)
        self.assertEqual(m["recall"], 1.0)
        self.assertAlmostEqual(m["AP"], 1.0)
        self.assertAlmostEqual(m["prevalencia_pond"], 2 / 202)

    def test_metricas_con_falso_positivo_pesado(self):
        y = np.array([1, 0, 0, 1])
        p = np.array([0.9, 0.9, 0.1, 0.4])
        m = metricas(y, p, w=np.array([1.0, 9.0, 1.0, 1.0]), umbral=0.5)
        self.assertAlmostEqual(m["precision"], 0.5)
        self.assertAlmostEqual(m["precision_pond"], 0.1)   # 1 / (1 + 9)
        self.assertAlmostEqual(m["recall"], 0.5)

    def test_metricas_sin_positivos_no_revienta(self):
        m = metricas(np.zeros(5), np.linspace(0, 1, 5))
        self.assertTrue(np.isnan(m["AP"]))

    def test_veredicto_usa_tolerancia(self):
        self.assertEqual(veredicto(0.05), "mejora")
        self.assertEqual(veredicto(0.01), "sin_cambio_apreciable")
        self.assertEqual(veredicto(-0.05), "empeora")

    def test_tabla_umbrales_cuenta_falsos_positivos(self):
        t = tabla_umbrales(np.array([1, 0, 1, 0]), np.array([0.9, 0.8, 0.3, 0.1]), np.ones(4), umbrales=[0.5])
        self.assertEqual(int(t.loc[0, "pares_sobre_umbral"]), 2)
        self.assertEqual(int(t.loc[0, "falsos_positivos"]), 1)

    def test_ambas_familias_aprenden_y_no_hay_predicciones_sin_hacer(self):
        feat, y = pares_sinteticos()
        w = np.ones(len(y))
        g = grupos_de_pares(feat)
        for modelo, imputar in (("logistica", True), ("boosting", False)):
            exp = Experimento("T", "prueba", modelo, ["base_gold", "pares_nuevas"], imputar=imputar,
                              indicadores_faltantes=(modelo == "logistica"), log=(modelo == "logistica"),
                              winsor=(modelo == "logistica"))
            res, oof = evaluar_experimento(exp, feat, y, w, g, repeticiones=2)
            self.assertGreater(res["AP_media"], 0.9, modelo)
            self.assertFalse(oof.isna().any())
            self.assertTrue(((oof >= 0) & (oof <= 1)).all())


if __name__ == "__main__":
    unittest.main()
