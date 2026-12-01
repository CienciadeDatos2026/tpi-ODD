"""Matriz de criterios para decidir qué acción corresponde a una inmobiliaria en un mes.

Los criterios están en `criterios.json` para que el área los pueda revisar y cambiar sin tocar el código. Son
provisorios: no hay una política de publicación real, así que no se usa RAG ni se inventa una política. El agente
no decide el nivel: lo calcula esta función y el agente lo cita.

La matriz tiene dos líneas que no se mezclan. La de **sanción** mira solo las republicaciones:

| Nivel | Código | Acción |
|---|---|---|
| 0 | C0 · Sin acción | ninguna |
| 1 | C1 · Seguimiento | tarea (agrupada en el cierre de mes) |
| 2 | C2 · Revisión prioritaria | tarea |
| 3 | C3 · Alerta | alerta, con aprobación humana |
| 4 | C4 · Alerta por reincidencia | alerta prioritaria, con aprobación humana |

La de **calidad de datos** mira solo las contradicciones y nunca genera una alerta:

| Nivel | Código | Acción |
|---|---|---|
| 0 | D0 · Sin acción | ninguna |
| 1 | D1 · Corrección | tarea de corrección |
| 2 | D2 · Corrección prioritaria | tarea de corrección prioritaria |

El riesgo que calcula Gold (`nivel_riesgo_sancion`) puede ser MEDIO por cualquiera de las dos cosas. Por eso la
línea de sanción no lo usa solo: mira además cuántas republicaciones hubo.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

RUTA = Path(__file__).with_name("criterios.json")

# Umbrales con los que Gold pone MEDIO (`src/gold/aggregator.py`). Acá solo sirven para explicar de dónde salió
# el riesgo; los umbrales de la matriz son los de `criterios.json`.
GOLD_REPUBLICACIONES_MEDIO = 2
GOLD_ALERTAS_MEDIO = 5


@lru_cache(maxsize=1)
def cargar() -> Dict[str, Any]:
    return json.loads(RUTA.read_text(encoding="utf-8"))


def parametro(nombre: str) -> Any:
    return cargar()["parametros"][nombre]


def nivel(numero: int) -> Dict[str, Any]:
    return next(n for n in cargar()["niveles"] if n["nivel"] == numero)


def nivel_calidad(numero: int) -> Dict[str, Any]:
    return next(n for n in cargar()["calidad_de_datos"]["niveles"] if n["nivel"] == numero)


def _meses_previos(anio_mes: str, cantidad: int) -> List[str]:
    anio, mes = int(anio_mes[:4]), int(anio_mes[5:7])
    salida = []
    for _ in range(cantidad):
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
        salida.append(f"{anio}-{mes:02d}")
    return salida


def _ventana(anio_mes: str) -> List[str]:
    """Los meses de la ventana de seguimiento, del más viejo al mes pedido."""
    return list(reversed(_meses_previos(anio_mes, parametro("meses_ventana_seguimiento") - 1))) + [anio_mes]


def riesgo_por(riesgo: str, republicaciones: int, alertas: int) -> str:
    """De dónde salió el riesgo de Gold: 'republicaciones', 'contradicciones', 'ambas' o '' (BAJO o sin datos).
    ALTO sale siempre de las republicaciones."""
    if riesgo == "ALTO":
        return "republicaciones"
    if riesgo != "MEDIO":
        return ""
    if republicaciones < GOLD_REPUBLICACIONES_MEDIO:
        return "contradicciones"
    return "ambas" if alertas >= GOLD_ALERTAS_MEDIO else "republicaciones"


def explicar_riesgo(riesgo: str, republicaciones: int, alertas: int) -> str:
    """El porqué del riesgo en palabras, separando republicaciones de contradicciones."""
    por = riesgo_por(riesgo, republicaciones, alertas)
    if not por:
        return f"riesgo {riesgo}: {republicaciones} republicaciones y {alertas} alertas de contradicción"
    if riesgo == "ALTO":
        return f"riesgo ALTO por republicaciones: {republicaciones} en el mes"
    if por == "contradicciones":
        return (f"riesgo MEDIO por contradicciones: {alertas} alertas (Gold marca MEDIO desde {GOLD_ALERTAS_MEDIO}); "
                f"no por republicaciones: {republicaciones} (desde {GOLD_REPUBLICACIONES_MEDIO})")
    if por == "republicaciones":
        return (f"riesgo MEDIO por republicaciones: {republicaciones} en el mes; las contradicciones no llegan: "
                f"{alertas} (desde {GOLD_ALERTAS_MEDIO})")
    return f"riesgo MEDIO por republicaciones ({republicaciones}) y también por contradicciones ({alertas} alertas)"


def historial(con, id_inmobiliaria: str, anio_mes: str) -> List[Dict[str, Any]]:
    """Riesgo de los últimos meses (ventana de seguimiento), del más viejo al mes pedido, con su origen."""
    meses = _ventana(anio_mes)
    filas = {f[0]: f[1:] for f in con.execute(
        "SELECT anio_mes, nivel_riesgo_sancion, republicaciones_mes, total_alertas_contradiccion "
        "FROM fact_inmobiliaria_mes WHERE id_inmobiliaria = ? AND anio_mes IN (SELECT unnest(?)) ORDER BY anio_mes",
        [id_inmobiliaria, meses]).fetchall()}
    salida = []
    for m in meses:
        riesgo, republicaciones, alertas = filas.get(m, ("SIN_DATOS", 0, 0))
        republicaciones, alertas = int(republicaciones or 0), int(alertas or 0)
        salida.append({"anio_mes": m, "riesgo": riesgo, "por": riesgo_por(riesgo, republicaciones, alertas),
                       "republicaciones": republicaciones, "alertas": alertas})
    return salida


def clasificar(riesgo: str, proporcion_30d: float, hist: List[Dict[str, Any]], anio_mes: str) -> Dict[str, Any]:
    """Nivel de la línea de sanción para una inmobiliaria en un mes, con la explicación en palabras. Solo cuentan
    las republicaciones: un mes MEDIO por contradicciones no suma ni para el seguimiento ni para la reincidencia."""
    minimo = parametro("minimo_republicaciones_seguimiento")
    con_riesgo = [h["anio_mes"] for h in hist if h["riesgo"] == "ALTO" or h.get("republicaciones", 0) >= minimo]
    previos = set(_meses_previos(anio_mes, parametro("meses_previos_reincidencia")))
    reincidencia = sorted(m for m in con_riesgo if m in previos)
    umbral = parametro("proporcion_30d_fuerte")
    if riesgo == "ALTO" and proporcion_30d >= umbral:
        n = 4 if reincidencia else 3
        motivo = (f"riesgo ALTO con {proporcion_30d:.0%} de las republicaciones dentro de 30 días "
                  f"(umbral {umbral:.0%})")
        if reincidencia:
            motivo += f"; además tuvo {minimo} o más republicaciones en {', '.join(reincidencia)}"
    elif riesgo == "ALTO":
        n, motivo = 2, f"riesgo ALTO pero solo {proporcion_30d:.0%} de las republicaciones dentro de 30 días (umbral {umbral:.0%})"
    elif riesgo == "MEDIO" and anio_mes not in con_riesgo:
        n, motivo = 0, (f"riesgo MEDIO sin {minimo} o más republicaciones en el mes: sale de las contradicciones, "
                        "que no cuentan para la sanción (ver calidad de datos)")
    elif riesgo == "MEDIO" and len(con_riesgo) >= parametro("minimo_meses_con_riesgo_seguimiento"):
        n, motivo = 1, (f"{minimo} o más republicaciones en {len(con_riesgo)} de los últimos {len(hist)} meses")
    else:
        n, motivo = 0, f"riesgo {riesgo}" + (" por republicaciones, aislado" if riesgo == "MEDIO" else "")
    datos = nivel(n)
    return {"nivel": n, "codigo": datos["codigo"], "nombre": datos["nombre"], "accion": datos["accion"],
            "requiere_aprobacion": datos["requiere_aprobacion"], "motivo": motivo,
            "condicion": datos["condicion"], "meses_con_riesgo": con_riesgo}


def clasificar_calidad(hist: List[Dict[str, Any]], anio_mes: str) -> Dict[str, Any]:
    """Nivel de la línea de calidad de datos: solo cuentan las alertas de contradicción. Nunca pide una alerta."""
    minimo = parametro("minimo_alertas_calidad")
    del_mes = next((h.get("alertas", 0) for h in hist if h["anio_mes"] == anio_mes), 0)
    meses = [h["anio_mes"] for h in hist if h.get("alertas", 0) >= minimo]
    if del_mes < minimo:
        n, motivo = 0, f"{del_mes} alertas de contradicción en el mes (mínimo {minimo})"
    else:
        n = 2 if len(meses) >= parametro("minimo_meses_calidad_prioritaria") else 1
        motivo = (f"{del_mes} alertas de contradicción en el mes y {minimo} o más en {len(meses)} de los últimos "
                  f"{len(hist)} meses")
    datos = nivel_calidad(n)
    return {"nivel": n, "codigo": datos["codigo"], "nombre": datos["nombre"], "accion": datos["accion"],
            "motivo": motivo, "condicion": datos["condicion"], "meses_con_alertas": meses}


def seguimiento_del_mes(con, anio_mes: str) -> List[Dict[str, Any]]:
    """Inmobiliarias en nivel C1 en el mes (republicaciones reiteradas), ordenadas por cantidad de meses."""
    minimo = parametro("minimo_republicaciones_seguimiento")
    filas = con.execute("""
        SELECT f.id_inmobiliaria, i.razon_social,
               count(*) FILTER (WHERE h.nivel_riesgo_sancion = 'ALTO' OR h.republicaciones_mes >= ?) AS meses_con_riesgo
        FROM fact_inmobiliaria_mes f
        JOIN dim_inmobiliaria i USING (id_inmobiliaria)
        JOIN fact_inmobiliaria_mes h ON h.id_inmobiliaria = f.id_inmobiliaria AND h.anio_mes IN (SELECT unnest(?))
        WHERE f.anio_mes = ? AND f.nivel_riesgo_sancion = 'MEDIO' AND f.republicaciones_mes >= ?
        GROUP BY 1, 2
        HAVING meses_con_riesgo >= ?
        ORDER BY meses_con_riesgo DESC, f.id_inmobiliaria""",
                        [minimo, _ventana(anio_mes), anio_mes, minimo,
                         parametro("minimo_meses_con_riesgo_seguimiento")]).fetchall()
    return [{"id_inmobiliaria": a, "razon_social": b, "meses_con_riesgo": int(c)} for a, b, c in filas]


def calidad_del_mes(con, anio_mes: str) -> List[Dict[str, Any]]:
    """Inmobiliarias en D1 o D2 en el mes: primero las prioritarias y, dentro de cada nivel, las de más alertas."""
    minimo = parametro("minimo_alertas_calidad")
    filas = con.execute("""
        SELECT f.id_inmobiliaria, i.razon_social, f.total_alertas_contradiccion AS alertas,
               count(*) FILTER (WHERE h.total_alertas_contradiccion >= ?) AS meses_con_alertas
        FROM fact_inmobiliaria_mes f
        JOIN dim_inmobiliaria i USING (id_inmobiliaria)
        JOIN fact_inmobiliaria_mes h ON h.id_inmobiliaria = f.id_inmobiliaria AND h.anio_mes IN (SELECT unnest(?))
        WHERE f.anio_mes = ? AND f.total_alertas_contradiccion >= ? AND f.id_inmobiliaria <> 'SIN_DATO'
        GROUP BY 1, 2, 3
        ORDER BY (meses_con_alertas >= ?) DESC, alertas DESC, f.id_inmobiliaria""",
                        [minimo, _ventana(anio_mes), anio_mes, minimo,
                         parametro("minimo_meses_calidad_prioritaria")]).fetchall()
    prioritaria = parametro("minimo_meses_calidad_prioritaria")
    return [{"id_inmobiliaria": a, "razon_social": b, "nivel": nivel_calidad(2 if int(d) >= prioritaria else 1)["codigo"],
             "alertas": int(c), "meses_con_alertas": int(d)} for a, b, c, d in filas]


def _en_texto(niveles: List[Dict[str, Any]]) -> str:
    return "\n".join(f"- {n['codigo']} (nivel {n['nivel']}, {n['nombre']}): {n['condicion']} Acción: {n['accion']}."
                     for n in niveles)


def resumen_para_el_agente() -> str:
    """La matriz en texto corto, para las instrucciones del agente."""
    return ("Línea de sanción (solo republicaciones):\n" + _en_texto(cargar()["niveles"])
            + "\nLínea de calidad de datos (solo contradicciones; nunca una alerta):\n"
            + _en_texto(cargar()["calidad_de_datos"]["niveles"]))
