"""Experimentos de la entrega 2 y bitácora.

Cada experimento cambia UNA cosa respecto de otro (`referencia`) y se mide contra la línea base (E00).
Si se agregan experimentos, se suman a `EXPERIMENTOS`; la bitácora conserva las explicaciones escritas
a mano (columna `explicacion`) aunque se vuelva a ejecutar todo.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src.ml.modelado import Experimento, evaluar_experimento, metricas, veredicto

BASE = ["base_gold"]
PARES = BASE + ["pares_nuevas"]
PARES_FALT = PARES + ["faltantes"]
CON_INM = PARES_FALT + ["agregados_inmobiliaria"]
CON_ZONA = PARES_FALT + ["agregados_zona"]
TODOS = ["base_gold", "pares_nuevas", "faltantes", "agregados_inmobiliaria", "agregados_zona"]

EXPERIMENTOS = [
    Experimento("E01", "Un modelo que aprende el peso de cada columna del par supera a la fórmula fija del puntaje.",
                "logistica", BASE, cambio="Pasar de la regla del puntaje a una regresión logística con las 8 columnas de Gold",
                referencia="E00"),
    Experimento("E02", "Que un dato falte es información: marcar los faltantes ayuda al modelo.",
                "logistica", BASE, cambio="Agregar un indicador por cada columna con faltantes",
                referencia="E01", indicadores_faltantes=True),
    Experimento("E03", "Distancias y recuentos tienen colas larguísimas: con logaritmo, unos pocos casos no mandan.",
                "logistica", BASE, cambio="Transformar con logaritmo las columnas de cola larga",
                referencia="E01", log=True),
    Experimento("E04", "Recortar el 5 % superior de las columnas continuas vuelve más estable la regresión.",
                "logistica", BASE, cambio="Recortar valores extremos (winsorizar el 5 % superior)",
                referencia="E01", winsor=True),
    Experimento("E05", "Dormitorios, fechas, tipo de propiedad y el par de fuentes aportan señal que el puntaje no usa.",
                "logistica", PARES, cambio="Sumar variables nuevas del par", referencia="E01"),
    Experimento("E06", "La cantidad de datos faltantes en ambos avisos ayuda a saber cuánto confiar en el parecido.",
                "logistica", PARES_FALT, cambio="Sumar recuentos de datos faltantes", referencia="E05"),
    Experimento("E07", "Las inmobiliarias grandes o que ya republicaron tienen más duplicados propios.",
                "logistica", CON_INM, cambio="Sumar agregados por inmobiliaria (volumen y republicaciones previas)",
                referencia="E06"),
    Experimento("E08", "Un aviso con muchos candidatos en una zona densa suele ser un proyecto con unidades iguales, no un duplicado.",
                "logistica", CON_ZONA, cambio="Sumar agregados por zona (densidad y cantidad de candidatos)",
                referencia="E06"),
    Experimento("E09", "Todas las variables juntas, con faltantes marcados y logaritmo, son la mejor versión lineal.",
                "logistica", TODOS, cambio="Todos los grupos de variables + indicadores + logaritmo",
                referencia="E01", indicadores_faltantes=True, log=True),
    Experimento("E10", "Los árboles con boosting captan combinaciones (p. ej. precio distinto con mismo texto) que la regresión no ve.",
                "boosting", BASE, cambio="Cambiar de familia de modelo con las mismas variables que E01",
                referencia="E01", imputar=False),
    Experimento("E11", "Con todas las variables, boosting supera al mejor modelo lineal.",
                "boosting", TODOS, cambio="Boosting con todos los grupos de variables",
                referencia="E10", imputar=False),
]

COLUMNAS_BITACORA = ["id", "fecha_ejecucion", "hipotesis", "cambio", "modelo", "grupos", "opciones", "referencia",
                     "n", "positivos", "n_variables", "umbral", "AP_media", "AP_desvio", "AP_pond_media",
                     "recall@P90_media", "recall@P90_desvio", "recall@P95_media", "recall@P95_desvio",
                     "recall@P90_pond_media", "recall@P95_pond_media", "precision_media", "recall_media",
                     "precision_pond_media", "delta_AP_vs_linea_base", "delta_AP_vs_referencia",
                     "veredicto_vs_referencia", "explicacion"]


def _opciones(e: Experimento) -> str:
    activas = [n for n, v in (("indicadores_faltantes", e.indicadores_faltantes), ("log", e.log),
                              ("winsor", e.winsor), ("imputar_mediana", e.imputar)) if v]
    return "+".join(activas) if activas else "ninguna"


def fila_linea_base(score, y, w, umbral: float = 0.9) -> dict:
    m = metricas(y, score, w, umbral=umbral)
    fila = {f"{k}_media": v for k, v in m.items() if k not in ("n", "positivos", "prevalencia", "prevalencia_pond")}
    fila |= {"n": m["n"], "positivos": m["positivos"], "AP_desvio": np.nan, "recall@P90_desvio": np.nan,
             "recall@P95_desvio": np.nan, "n_variables": 0, "umbral": umbral}
    return fila | {
        "id": "E00", "modelo": "regla", "grupos": "score_similitud_global", "opciones": f"puntaje >= {umbral}",
        "hipotesis": "Con la fórmula fija de similitud de la entrega 1 alcanza para decidir quién es duplicado.",
        "cambio": "Línea base: sin aprender nada, solo un umbral sobre el puntaje", "referencia": "",
    }


def correr_experimentos(feat: pd.DataFrame, y, w, grupos, score, ruta_bitacora: Path,
                        experimentos: list[Experimento] | None = None, repeticiones: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Corre línea base + experimentos, escribe la bitácora y devuelve (bitácora, predicciones fuera de muestra)."""
    experimentos = experimentos or EXPERIMENTOS
    previas = {}
    if ruta_bitacora.exists():
        antes = pd.read_csv(ruta_bitacora)
        previas = antes.dropna(subset=["explicacion"]).set_index("id")["explicacion"].to_dict()

    filas = [fila_linea_base(score, y, w)]
    oof = {"E00": pd.Series(np.asarray(score, float), index=feat.index, name="E00")}
    for exp in experimentos:
        res, p = evaluar_experimento(exp, feat, y, w, grupos, repeticiones=repeticiones)
        filas.append(res | {"id": exp.id, "modelo": exp.modelo, "grupos": "+".join(exp.grupos),
                            "opciones": _opciones(exp), "hipotesis": exp.hipotesis, "cambio": exp.cambio,
                            "referencia": exp.referencia, "umbral": 0.5})
        oof[exp.id] = p
    df = pd.DataFrame(filas).set_index("id")
    ap_base = df.loc["E00", "AP_media"]
    df["delta_AP_vs_linea_base"] = df["AP_media"] - ap_base
    df["delta_AP_vs_referencia"] = [
        df.loc[i, "AP_media"] - df.loc[r, "AP_media"] if r in df.index else np.nan
        for i, r in zip(df.index, df["referencia"])]
    df["veredicto_vs_referencia"] = [veredicto(d) if r else "" for d, r in zip(df["delta_AP_vs_referencia"], df["referencia"])]
    df["fecha_ejecucion"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    df["explicacion"] = [previas.get(i, "") for i in df.index]
    df = df.reset_index()
    df = df.reindex(columns=COLUMNAS_BITACORA)
    ruta_bitacora.parent.mkdir(parents=True, exist_ok=True)
    df.round(4).to_csv(ruta_bitacora, index=False, encoding="utf-8")
    return df, pd.DataFrame(oof)


def guardar_explicacion(ruta_bitacora: Path, id_experimento: str, texto: str) -> None:
    """Escribe a mano, en la bitácora, por qué dio lo que dio un experimento (ej. el resultado negativo)."""
    df = pd.read_csv(ruta_bitacora, dtype={"explicacion": str})
    if id_experimento not in set(df["id"]):
        raise KeyError(f"No existe el experimento {id_experimento}")
    df.loc[df["id"] == id_experimento, "explicacion"] = texto
    df.to_csv(ruta_bitacora, index=False, encoding="utf-8")
