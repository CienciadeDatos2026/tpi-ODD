"""Descripción del esquema estrella que se le pasa al LLM como contexto.

Columnas y tipos se leen de la base (siempre coinciden con lo construido). El significado
de cada tabla y los valores posibles de las categorías se agregan a mano o con consultas
baratas sobre las dimensiones chicas.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import duckdb

from src.gold.star_schema import RELACIONES

DESCRIPCIONES: Dict[str, str] = {
    "dim_fecha": "Calendario diario. id_fecha = AAAAMMDD (entero). anio_mes con formato 'AAAA-MM'. "
                 "nombre_dia en español en minúsculas. dentro_del_corte = fecha dentro del período de los datos.",
    "dim_fuente": "Camino por el que ingresó el aviso (catálogo manual, feed de inmobiliarias grandes, red del NEA).",
    "dim_ubicacion": "Provincia × localidad × barrio. region agrupa en AMBA, NEA y Resto del país. "
                     "id_ubicacion 'SIN_DATO' = ubicación desconocida.",
    "dim_inmobiliaria": "Inmobiliaria cliente con su plan vigente (SCD tipo 1). id_inmobiliaria 'SIN_DATO' = aviso sin "
                        "inmobiliaria; en_padron_crm FALSE = aparece en los avisos pero no en el CRM.",
    "dim_aviso": "Un aviso publicado (1,2 millones de filas). Precios en USD normalizados. "
                 "Se une a dim_fuente, dim_inmobiliaria, dim_ubicacion y dim_fecha.",
    "fact_par_candidato": "Par de avisos que podrían ser la misma propiedad (3,9 millones de filas). "
                          "id_aviso_a e id_aviso_b apuntan a dim_aviso. id_fecha_alta_reciente = alta más reciente "
                          "del par. score_similitud_global entre 0 y 1 (más alto = más parecidos).",
    "fact_republicacion": "Baja seguida de una nueva alta del mismo aviso. dias_transcurridos entre baja y alta; "
                          "pct_variacion_precio en porcentaje.",
    "fact_contradiccion": "Aviso × atributo contradictorio entre los datos estructurados y el texto del aviso.",
    "fact_inmobiliaria_mes": "Resumen por inmobiliaria y mes: republicaciones, alertas e índice de calidad. "
                             "republico_mas_de_5_flag marca más de 5 republicaciones en el mes.",
}

ORDEN = ["dim_fecha", "dim_fuente", "dim_ubicacion", "dim_inmobiliaria", "dim_aviso",
         "fact_par_candidato", "fact_republicacion", "fact_contradiccion", "fact_inmobiliaria_mes"]

# (tabla, columna) cuyos valores distintos se listan. Solo tablas chicas: la consulta es barata.
CATEGORIAS: List[Tuple[str, str]] = [
    ("dim_fuente", "id_fuente"),
    ("dim_ubicacion", "region"),
    ("dim_inmobiliaria", "plan"),
    ("fact_contradiccion", "tipo_contradiccion"),
    ("fact_contradiccion", "nivel_severidad"),
    ("fact_inmobiliaria_mes", "nivel_riesgo_sancion"),
    ("fact_republicacion", "tipo_evidencia"),
]

# Valores fijos de columnas en tablas grandes (consultarlos en cada arranque sería caro).
CATEGORIAS_FIJAS: Dict[Tuple[str, str], List[str]] = {
    ("dim_aviso", "tipo_propiedad"): ["departamento", "casa", "ph", "terreno", "local_comercial", "cochera", "otro"],
    ("dim_aviso", "tipo_operacion"): ["venta", "alquiler", "alquiler_temporal"],
}


def _tablas(con: duckdb.DuckDBPyConnection) -> Dict[str, List[Tuple[str, str]]]:
    filas = con.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'main' ORDER BY table_name, ordinal_position"
    ).fetchall()
    tablas: Dict[str, List[Tuple[str, str]]] = {}
    for tabla, columna, tipo in filas:
        tablas.setdefault(tabla, []).append((columna, tipo))
    return tablas


def _valores(con: duckdb.DuckDBPyConnection, tablas: Dict[str, list]) -> Dict[Tuple[str, str], List[str]]:
    valores = dict(CATEGORIAS_FIJAS)
    for tabla, columna in CATEGORIAS:
        if tabla not in tablas or columna not in {c for c, _ in tablas[tabla]}:
            continue
        filas = con.execute(
            f"SELECT DISTINCT {columna} FROM {tabla} WHERE {columna} IS NOT NULL ORDER BY 1 LIMIT 30"
        ).fetchall()
        valores[(tabla, columna)] = [str(f[0]) for f in filas]
    return {k: v for k, v in valores.items() if k[0] in tablas}


def describir_esquema(con: duckdb.DuckDBPyConnection) -> str:
    """Texto compacto con tablas, columnas, valores posibles y relaciones (para el prompt)."""
    tablas = _tablas(con)
    valores = _valores(con, tablas)
    nombres = [t for t in ORDEN if t in tablas] + sorted(t for t in tablas if t not in ORDEN)

    partes: List[str] = []
    for tabla in nombres:
        partes.append(f"TABLA {tabla}: {DESCRIPCIONES.get(tabla, '')}".rstrip())
        partes.append("  columnas: " + ", ".join(f"{c} {t}" for c, t in tablas[tabla]))
        for (t, columna), vals in valores.items():
            if t == tabla:
                partes.append(f"  valores de {columna}: " + ", ".join(f"'{v}'" for v in vals))
    relaciones = [f"{h}.{fk} -> {d}.{pk}" for h, fk, d, pk in RELACIONES if h in tablas and d in tablas]
    if relaciones:
        partes.append("RELACIONES (JOIN):")
        partes.extend(f"  {r}" for r in relaciones)
    return "\n".join(partes)
