"""Matriz de criterios para decidir qué acción corresponde a una inmobiliaria en un mes.

Los criterios están en `criterios.json` para que el área los pueda revisar y cambiar sin tocar el código. Son
provisorios: no hay una política de publicación real, así que no se usa RAG ni se inventa una política. El agente
no decide el nivel: lo calcula esta función y el agente lo cita.

| Nivel | Código | Acción |
|---|---|---|
| 0 | C0 · Sin acción | ninguna |
| 1 | C1 · Seguimiento | tarea (agrupada en el cierre de mes) |
| 2 | C2 · Revisión prioritaria | tarea |
| 3 | C3 · Alerta | alerta, con aprobación humana |
| 4 | C4 · Alerta por reincidencia | alerta prioritaria, con aprobación humana |
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

RUTA = Path(__file__).with_name("criterios.json")


@lru_cache(maxsize=1)
def cargar() -> Dict[str, Any]:
    return json.loads(RUTA.read_text(encoding="utf-8"))


def parametro(nombre: str) -> Any:
    return cargar()["parametros"][nombre]


def nivel(numero: int) -> Dict[str, Any]:
    return next(n for n in cargar()["niveles"] if n["nivel"] == numero)


def _meses_previos(anio_mes: str, cantidad: int) -> List[str]:
    anio, mes = int(anio_mes[:4]), int(anio_mes[5:7])
    salida = []
    for _ in range(cantidad):
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
        salida.append(f"{anio}-{mes:02d}")
    return salida


def historial(con, id_inmobiliaria: str, anio_mes: str) -> List[Dict[str, Any]]:
    """Riesgo de los últimos meses (ventana de seguimiento), del más viejo al mes pedido."""
    meses = list(reversed(_meses_previos(anio_mes, parametro("meses_ventana_seguimiento") - 1))) + [anio_mes]
    filas = dict(con.execute(
        "SELECT anio_mes, nivel_riesgo_sancion FROM fact_inmobiliaria_mes WHERE id_inmobiliaria = ? "
        "AND anio_mes IN (SELECT unnest(?)) ORDER BY anio_mes", [id_inmobiliaria, meses]).fetchall())
    return [{"anio_mes": m, "riesgo": filas.get(m, "SIN_DATOS")} for m in meses]


def clasificar(riesgo: str, proporcion_30d: float, hist: List[Dict[str, Any]], anio_mes: str) -> Dict[str, Any]:
    """Nivel de la matriz para una inmobiliaria en un mes, con la explicación en palabras."""
    con_riesgo = [h["anio_mes"] for h in hist if h["riesgo"] in ("MEDIO", "ALTO")]
    previos = set(_meses_previos(anio_mes, parametro("meses_previos_reincidencia")))
    reincidencia = sorted(m for m in con_riesgo if m in previos)
    umbral = parametro("proporcion_30d_fuerte")
    if riesgo == "ALTO" and proporcion_30d >= umbral:
        n = 4 if reincidencia else 3
        motivo = (f"riesgo ALTO con {proporcion_30d:.0%} de las republicaciones dentro de 30 días "
                  f"(umbral {umbral:.0%})")
        if reincidencia:
            motivo += f"; además tuvo riesgo MEDIO o ALTO en {', '.join(reincidencia)}"
    elif riesgo == "ALTO":
        n, motivo = 2, f"riesgo ALTO pero solo {proporcion_30d:.0%} de las republicaciones dentro de 30 días (umbral {umbral:.0%})"
    elif riesgo == "MEDIO" and len(con_riesgo) >= parametro("minimo_meses_con_riesgo_seguimiento"):
        n, motivo = 1, f"riesgo MEDIO o ALTO en {len(con_riesgo)} de los últimos {len(hist)} meses"
    else:
        n, motivo = 0, f"riesgo {riesgo}" + (" aislado" if riesgo == "MEDIO" else "")
    datos = nivel(n)
    return {"nivel": n, "codigo": datos["codigo"], "nombre": datos["nombre"], "accion": datos["accion"],
            "requiere_aprobacion": datos["requiere_aprobacion"], "motivo": motivo,
            "condicion": datos["condicion"], "meses_con_riesgo": con_riesgo}


def seguimiento_del_mes(con, anio_mes: str) -> List[Dict[str, Any]]:
    """Inmobiliarias en nivel C1 en el mes (riesgo MEDIO reiterado), ordenadas por cantidad de meses con riesgo."""
    ventana = parametro("meses_ventana_seguimiento")
    meses = _meses_previos(anio_mes, ventana - 1) + [anio_mes]
    filas = con.execute("""
        SELECT f.id_inmobiliaria, i.razon_social,
               count(*) FILTER (WHERE h.nivel_riesgo_sancion IN ('MEDIO', 'ALTO')) AS meses_con_riesgo
        FROM fact_inmobiliaria_mes f
        JOIN dim_inmobiliaria i USING (id_inmobiliaria)
        JOIN fact_inmobiliaria_mes h ON h.id_inmobiliaria = f.id_inmobiliaria AND h.anio_mes IN (SELECT unnest(?))
        WHERE f.anio_mes = ? AND f.nivel_riesgo_sancion = 'MEDIO'
        GROUP BY 1, 2
        HAVING meses_con_riesgo >= ?
        ORDER BY meses_con_riesgo DESC, f.id_inmobiliaria""",
                        [meses, anio_mes, parametro("minimo_meses_con_riesgo_seguimiento")]).fetchall()
    return [{"id_inmobiliaria": a, "razon_social": b, "meses_con_riesgo": int(c)} for a, b, c in filas]


def resumen_para_el_agente() -> str:
    """La matriz en texto corto, para las instrucciones del agente."""
    return "\n".join(f"- {n['codigo']} (nivel {n['nivel']}, {n['nombre']}): {n['condicion']} Acción: {n['accion']}."
                     for n in cargar()["niveles"])
