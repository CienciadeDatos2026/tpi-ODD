"""Contexto que recibe el LLM: esquema estrella + contrato de datos.

- Significados (tablas, columnas, glosario y convenciones): del contrato de datos de E1
  (`docs/contrato_datos_gold.md`, sección 5), leído con `src.e4.contrato`.
- Columnas, tipos y valores de ejemplo: de la base, así siempre coinciden con lo construido.
- Relaciones: de `RELACIONES` del esquema estrella.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import duckdb

from src.e4.contrato import Contrato, leer_contrato
from src.gold.star_schema import RELACIONES

ORDEN = ["dim_fecha", "dim_fuente", "dim_ubicacion", "dim_inmobiliaria", "dim_aviso",
         "fact_par_candidato", "fact_republicacion", "fact_contradiccion", "fact_inmobiliaria_mes"]

# Columnas categóricas cuyos valores distintos se muestran como ejemplo (consultas baratas: pocas filas o una columna).
CATEGORIAS: List[Tuple[str, str]] = [
    ("dim_fuente", "id_fuente"),
    ("dim_ubicacion", "region"),
    ("dim_inmobiliaria", "plan"),
    ("dim_aviso", "tipo_propiedad"),
    ("dim_aviso", "tipo_operacion"),
    ("dim_aviso", "zona_decision"),
    ("fact_contradiccion", "tipo_contradiccion"),
    ("fact_contradiccion", "nivel_severidad"),
    ("fact_inmobiliaria_mes", "nivel_riesgo_sancion"),
    ("fact_republicacion", "motivo_baja_declarado"),
]


def tablas_de_la_base(con: duckdb.DuckDBPyConnection) -> Dict[str, List[Tuple[str, str]]]:
    filas = con.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'main' ORDER BY table_name, ordinal_position"
    ).fetchall()
    tablas: Dict[str, List[Tuple[str, str]]] = {}
    for tabla, columna, tipo in filas:
        tablas.setdefault(tabla, []).append((columna, tipo))
    return tablas


def _valores(con: duckdb.DuckDBPyConnection, tablas: Dict[str, list]) -> Dict[Tuple[str, str], List[str]]:
    valores: Dict[Tuple[str, str], List[str]] = {}
    for tabla, columna in CATEGORIAS:
        if tabla not in tablas or columna not in {c for c, _ in tablas[tabla]}:
            continue
        filas = con.execute(
            f"SELECT DISTINCT {columna} FROM {tabla} WHERE {columna} IS NOT NULL ORDER BY 1 LIMIT 30"
        ).fetchall()
        valores[(tabla, columna)] = [str(f[0]) for f in filas]
    return valores


def describir_esquema(con: duckdb.DuckDBPyConnection, contrato: Optional[Contrato] = None) -> str:
    """Texto para el prompt: tablas y columnas con su significado, valores, relaciones, glosario y convenciones."""
    contrato = contrato if contrato is not None else leer_contrato()
    tablas = tablas_de_la_base(con)
    valores = _valores(con, tablas)
    nombres = [t for t in ORDEN if t in tablas] + sorted(t for t in tablas if t not in ORDEN)

    partes: List[str] = []
    for tabla in nombres:
        info = contrato.tablas.get(tabla)
        partes.append(f"TABLA {tabla}: {info.descripcion if info else ''}".rstrip())
        for columna, tipo in tablas[tabla]:
            significado = info.columnas.get(columna, "") if info else ""
            linea = f"  - {columna} {tipo}" + (f": {significado}" if significado else "")
            if (tabla, columna) in valores:
                linea += " Valores: " + ", ".join(f"'{v}'" for v in valores[(tabla, columna)])
            partes.append(linea)

    relaciones = [f"{h}.{fk} -> {d}.{pk}" for h, fk, d, pk in RELACIONES if h in tablas and d in tablas]
    if relaciones:
        partes.append("RELACIONES (JOIN):")
        partes.extend(f"  {r}" for r in relaciones)
    if contrato.glosario:
        partes.append("GLOSARIO DEL NEGOCIO:")
        partes.extend(f"  - {t}: {d} [{c}]" for t, d, c in contrato.glosario)
    if contrato.convenciones:
        partes.append("CONVENCIONES:")
        partes.extend(f"  - {c}" for c in contrato.convenciones)
    return "\n".join(partes)
