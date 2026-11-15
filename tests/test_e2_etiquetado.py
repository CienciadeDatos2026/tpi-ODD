"""Pruebas del flujo de etiquetado a mano: planillas, lectura de respuestas y acuerdo entre personas.

Ejecutar:  python -m unittest tests.test_e2_etiquetado -v
"""
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from src.ml.etiquetado import CAMPOS_VISTA, consolidar, escribir_planillas, kappa_cohen, leer_respuestas
from src.ml.muestreo import NOMBRES, asignar_etiquetadores


def maestra_de_prueba(n: int = 40) -> pd.DataFrame:
    filas = []
    for i in range(n):
        f = {"id_par": f"p{i:03d}", "estrato": "e1" if i % 2 else "e2", "peso_muestreo": 10.0,
             "surrogate_aviso_a": f"a{i}", "surrogate_aviso_b": f"b{i}", "score_similitud_global": 0.9}
        for _, ca, cb in CAMPOS_VISTA:
            f[ca], f[cb] = "x", "x"
        filas.append(f)
    return pd.DataFrame(filas)


class EtiquetadoTests(unittest.TestCase):
    def test_reparto_parejo_y_dobles(self):
        m = asignar_etiquetadores(maestra_de_prueba(40), n_dobles=10)
        self.assertEqual(int(m["doble"].sum()), 10)
        cuentas = {n: int(m["etiquetadores"].str.split("|").apply(lambda l: n in l).sum()) for n in NOMBRES}
        self.assertEqual(set(cuentas.values()), {10}, cuentas)  # 30 simples + 10 dobles*2 = 50 -> 10 c/u
        dobles = m[m["doble"]]["etiquetadores"]
        self.assertTrue((dobles.str.split("|").apply(lambda l: len(set(l)) == 2)).all())

    def test_planillas_sin_puntaje_y_roundtrip(self):
        m = asignar_etiquetadores(maestra_de_prueba(40), n_dobles=10)
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            escribir_planillas(m, carpeta)
            wb = load_workbook(carpeta / "pares_Kozak.xlsx")
            cabecera = [c.value for c in wb["pares"][1]]
            self.assertFalse(any("score" in str(c).lower() or "estrato" in str(c).lower() for c in cabecera))
            self.assertIn("LEEME", wb.sheetnames)
            # Todos responden 'misma' salvo que Leconte contradice en los dobles.
            for nombre in NOMBRES:
                wb = load_workbook(carpeta / f"pares_{nombre}.xlsx")
                ws = wb["pares"]
                for fila in range(2, ws.max_row + 1):
                    ws.cell(row=fila, column=2).value = "distinta" if nombre == "Leconte" else "misma"
                wb.save(carpeta / f"pares_{nombre}.xlsx")
            resp = leer_respuestas(carpeta)
            self.assertEqual(len(resp), 50)  # 30 simples + 10 dobles x 2 personas
            r = consolidar(m, resp)
            solo_dobles_con_leconte = m["doble"] & m["etiquetadores"].str.contains("Leconte")
            self.assertEqual(r["resumen"]["pares_en_conflicto"], int(solo_dobles_con_leconte.sum()))
            self.assertEqual(r["resumen"]["pares_con_etiqueta_final"] + r["resumen"]["pares_en_conflicto"], 40)
            # Se resuelven los conflictos y desaparecen.
            res = r["conflictos"].assign(etiqueta_final="misma")
            r2 = consolidar(m, resp, res)
            self.assertEqual(r2["resumen"]["pares_en_conflicto"], 0)
            self.assertEqual(r2["resumen"]["pares_con_etiqueta_final"], 40)

    def test_etiqueta_invalida_falla(self):
        m = asignar_etiquetadores(maestra_de_prueba(10), n_dobles=0)
        with tempfile.TemporaryDirectory() as tmp:
            escribir_planillas(m, Path(tmp))
            wb = load_workbook(Path(tmp) / "pares_Araujo.xlsx")
            wb["pares"].cell(row=2, column=2).value = "quizas"
            wb.save(Path(tmp) / "pares_Araujo.xlsx")
            with self.assertRaises(ValueError):
                leer_respuestas(Path(tmp))

    def test_kappa(self):
        a = pd.Series(["misma", "misma", "distinta", "distinta"])
        self.assertAlmostEqual(kappa_cohen(a, a), 1.0)
        self.assertAlmostEqual(kappa_cohen(a, pd.Series(["misma", "distinta", "misma", "distinta"])), 0.0)


if __name__ == "__main__":
    unittest.main()
