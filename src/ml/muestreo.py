"""Muestra estratificada de pares candidatos para etiquetar a mano (entrega 2).

No hay una lista de duplicados correctos, así que el equipo arma una. Para que 400 pares
digan algo sobre 3,9 millones se muestrea por estratos y cada par guarda su peso de muestreo
(cuántos pares de la población representa). Así las métricas se pueden ponderar.

Reglas de la muestra:
- Ningún aviso aparece en dos pares: evita que una misma propiedad se etiquete varias veces.
- El puntaje de similitud NO se le muestra a quien etiqueta (anclaje); solo queda en la maestra.
- Una parte de los pares los etiquetan dos personas para medir el acuerdo entre ellas.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.utils.database import connect_analytics
from src.ml.rutas import carpeta_etiquetas  # noqa: F401  (se re-exporta)
from src.utils.paths import get_gold_dir

NOMBRES = ["Araujo", "Ferrazzano", "Kozak", "Leconte", "Rodriguez"]

# Cuántos pares se piden por estrato. nea y lote juntan todas las bandas de puntaje.
PLAN_ESTRATOS = {
    "misma_fuente_S1": 55, "misma_fuente_S2": 65, "misma_fuente_S3": 65, "misma_fuente_S4": 55,
    "cruce_S2": 35, "cruce_S3": 30, "cruce_S4": 25,
    "nea": 40,
    "lote": 30,
}

CAMPOS_AVISO = [
    "fuente_origen", "id_origen", "razon_social_inmobiliaria", "tipo_propiedad", "tipo_operacion",
    "precio_usd_normalizado", "superficie_total_m2", "superficie_cubierta_m2", "ambientes", "dormitorios",
    "provincia_norm", "localidad_norm", "barrio_norm", "direccion_limpia", "latitud", "longitud",
    "fecha_alta", "fecha_baja", "titulo_limpio", "descripcion_limpia",
]


def _vista_estratos(con, pares: Path) -> None:
    """Clasifica cada par en un estrato según su origen y su banda de puntaje."""
    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW clas AS
        SELECT *, CASE WHEN grupo IN ('nea', 'lote') THEN grupo ELSE grupo || '_' || banda END AS estrato
        FROM (
            SELECT id_par, surrogate_aviso_a AS a, surrogate_aviso_b AS b, score_similitud_global AS score,
                   CASE WHEN fuente_a = 'red_nea' AND fuente_b = 'red_nea' THEN 'nea'
                        WHEN es_cruce_interfuente THEN 'cruce'
                        WHEN es_terreno_lote_flag THEN 'lote'
                        ELSE 'misma_fuente' END AS grupo,
                   CASE WHEN score_similitud_global >= 0.999999 THEN 'S1'
                        WHEN score_similitud_global >= 0.9 THEN 'S2'
                        WHEN score_similitud_global >= 0.8 THEN 'S3'
                        ELSE 'S4' END AS banda
            FROM read_parquet('{pares.as_posix()}')
        )
    """)


def muestrear_pares(plan: dict[str, int] | None = None, semilla: int = 42, pares: Path | None = None) -> pd.DataFrame:
    """Devuelve los pares elegidos con su estrato y su peso de muestreo."""
    plan = plan or PLAN_ESTRATOS
    pares = pares or get_gold_dir() / "pares_candidatos.parquet"
    con = connect_analytics()
    _vista_estratos(con, pares)
    poblacion = dict(con.execute("SELECT estrato, count(*) FROM clas GROUP BY 1").fetchall())

    elegidos, usados = [], set()
    for estrato, n in plan.items():
        if n <= 0 or estrato not in poblacion:
            continue
        # Se piden más pares de los necesarios para poder saltear los que repiten un aviso.
        cand = con.execute(
            "SELECT id_par, a, b, score, grupo, banda, estrato FROM clas WHERE estrato = ? "
            "ORDER BY hash(id_par || ?) LIMIT ?", [estrato, str(semilla), n * 10]).df()
        tomados = []
        for fila in cand.itertuples(index=False):
            if fila.a in usados or fila.b in usados:
                continue
            usados.update((fila.a, fila.b))
            tomados.append(fila)
            if len(tomados) == n:
                break
        if tomados:
            df = pd.DataFrame(tomados)
            df["n_poblacion_estrato"] = poblacion[estrato]
            df["peso_muestreo"] = poblacion[estrato] / len(df)
            elegidos.append(df)
    con.close()
    if not elegidos:
        raise RuntimeError("No se pudo muestrear ningún par; revisar pares_candidatos.parquet")
    return pd.concat(elegidos, ignore_index=True).rename(columns={"a": "surrogate_aviso_a", "b": "surrogate_aviso_b",
                                                                  "score": "score_similitud_global"})


def agregar_detalle(muestra: pd.DataFrame, avisos: Path | None = None) -> pd.DataFrame:
    """Suma los datos legibles de cada aviso (precio, superficie, texto, etc.)."""
    avisos = avisos or get_gold_dir() / "avisos_unificados.parquet"
    con = connect_analytics()
    ids = pd.unique(pd.concat([muestra["surrogate_aviso_a"], muestra["surrogate_aviso_b"]]))
    con.register("ids_tmp", pd.DataFrame({"id": ids}))
    cols = ", ".join(CAMPOS_AVISO)
    det = con.execute(
        f"SELECT surrogate_aviso_id, {cols} FROM read_parquet('{avisos.as_posix()}') "
        "WHERE surrogate_aviso_id IN (SELECT id FROM ids_tmp)").df()
    con.close()
    out = muestra
    for lado in ("a", "b"):
        d = det.rename(columns={c: f"{lado.upper()}_{c}" for c in CAMPOS_AVISO})
        d = d.rename(columns={"surrogate_aviso_id": f"surrogate_aviso_{lado}"})
        out = out.merge(d, on=f"surrogate_aviso_{lado}", how="left", validate="m:1")
    return out


def asignar_etiquetadores(muestra: pd.DataFrame, n_dobles: int = 100, semilla: int = 42) -> pd.DataFrame:
    """Reparte los pares: algunos los ven dos personas (para medir acuerdo), el resto una sola.

    Cada integrante recibe la misma cantidad de pares (con 400 pares y 100 dobles, son 100 cada uno).
    """
    rng = np.random.RandomState(semilla)
    m = muestra.copy()
    n = len(m)
    n_dobles = min(n_dobles, n)

    # Dobles proporcionales al tamaño de cada estrato (método del resto mayor para sumar exacto).
    tam = m["estrato"].value_counts()
    cuota = tam * n_dobles / n
    base = np.floor(cuota).astype(int)
    faltan = n_dobles - int(base.sum())
    for est in (cuota - base).sort_values(ascending=False).index[:faltan]:
        base[est] += 1
    es_doble = np.zeros(n, dtype=bool)
    for est, k in base.items():
        idx = rng.permutation(np.flatnonzero(m["estrato"].to_numpy() == est))[:k]
        es_doble[idx] = True
    m["doble"] = es_doble

    k = len(NOMBRES)
    parejas = [(i, (i + 1) % k) for i in range(k)]  # cada persona queda en dos parejas
    etiquetadores, c_doble, c_simple = [""] * n, 0, 0
    for i in rng.permutation(n):
        if es_doble[i]:
            a, b = parejas[c_doble % k]
            c_doble += 1
            etiquetadores[i] = f"{NOMBRES[a]}|{NOMBRES[b]}"
        else:
            etiquetadores[i] = NOMBRES[c_simple % k]
            c_simple += 1
    m["etiquetadores"] = etiquetadores
    return m
