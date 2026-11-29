"""Herramientas del agente. Cada una es código determinista: el modelo de lenguaje solo decide cuál usar.

| Herramienta | Tipo | Qué usa |
|---|---|---|
| consultar_datos | lectura | Text-to-SQL de E4 sobre el modelo estrella |
| inmobiliarias_en_riesgo | lectura | Consulta fija a fact_inmobiliaria_mes |
| evidencia_inmobiliaria | lectura | Consultas fijas: republicaciones, ventana de 30 días, contradicciones |
| comparar_avisos | lectura | Modelo T08 de E3 |
| revisar_avisos_nuevos | lectura | Prefiltro por puntaje de Gold y modelo T08 de E3 |
| crear_tarea_revision | acción sin consecuencias | Registro de acciones: queda ejecutada |
| proponer_alerta_sancion | acción con consecuencias | Registro de acciones: queda pendiente de aprobación humana |

Las herramientas devuelven resúmenes cortos (no tablas enteras) para gastar pocos tokens.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import duckdb

from src.e5 import acciones

# Criterio provisorio de evidencia para proponer una alerta (documentado en la guía de E5).
PROPORCION_30D_FUERTE = 0.8
PARES_A_PUNTUAR = 100      # prefiltro de avisos nuevos: los pares de mayor puntaje de Gold de ese día
PARES_EN_TAREA = 20        # pares que se copian al detalle de una tarea


@dataclass
class Contexto:
    """Lo que las herramientas necesitan: la base, el asistente de E4 y desde qué disparador se llamaron."""
    con: duckdb.DuckDBPyConnection
    consultar: Optional[Callable[[str], Dict[str, Any]]] = None   # Text-to-SQL; se inyecta para poder probar
    puntuar: Optional[Callable[[List[str]], Any]] = None         # modelo T08; ídem
    disparador: str = ""
    motor: str = "agente"                                         # quién decide: queda registrado en cada acción
    ruta_acciones: Any = None
    acciones_creadas: List[Dict[str, str]] = field(default_factory=list)


# ------------------------------------------------------------------ utilidades
def _filas(con, sql: str, params: list | None = None) -> List[Dict[str, Any]]:
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, f)) for f in cur.fetchall()]


def _resolver_inmobiliaria(con, inmobiliaria: str) -> Dict[str, Any]:
    """Acepta el código (INM-01347) o parte de la razón social. Devuelve una o pide precisar."""
    texto = (inmobiliaria or "").strip()
    exacta = _filas(con, "SELECT id_inmobiliaria, razon_social, plan FROM dim_inmobiliaria "
                         "WHERE upper(id_inmobiliaria) = upper(?)", [texto])
    if exacta:
        return {"ok": True, **exacta[0]}
    parecidas = _filas(con, "SELECT id_inmobiliaria, razon_social, plan FROM dim_inmobiliaria "
                            "WHERE id_inmobiliaria <> 'SIN_DATO' AND strip_accents(razon_social) ILIKE "
                            "'%' || strip_accents(?) || '%' ORDER BY razon_social, id_inmobiliaria LIMIT 6", [texto])
    if len(parecidas) == 1:
        return {"ok": True, **parecidas[0]}
    if not parecidas:
        return {"ok": False, "error": f"No hay ninguna inmobiliaria que coincida con '{texto}'."}
    return {"ok": False, "error": "Hay varias inmobiliarias con ese nombre; indicá el código.",
            "candidatas": parecidas}


def _resolver_aviso(con, aviso: str) -> Optional[str]:
    fila = con.execute("SELECT id_aviso FROM dim_aviso WHERE id_origen = ? OR id_aviso = ?",
                       [aviso.strip(), aviso.strip()]).fetchone()
    return fila[0] if fila else None


# ------------------------------------------------------------------ herramientas de lectura
def consultar_datos(ctx: Contexto, pregunta: str) -> Dict[str, Any]:
    if ctx.consultar is None:
        return {"error": "El asistente Text-to-SQL no está disponible."}
    return ctx.consultar(pregunta)


def inmobiliarias_en_riesgo(ctx: Contexto, anio_mes: str) -> Dict[str, Any]:
    altas = _filas(ctx.con, """
        SELECT f.id_inmobiliaria, i.razon_social, f.republicaciones_mes, f.republicaciones_30d,
               f.total_alertas_contradiccion AS contradicciones
        FROM fact_inmobiliaria_mes f JOIN dim_inmobiliaria i USING (id_inmobiliaria)
        WHERE f.anio_mes = ? AND f.nivel_riesgo_sancion = 'ALTO'
        ORDER BY f.republicaciones_mes DESC, f.id_inmobiliaria""", [anio_mes])
    medio = ctx.con.execute("SELECT count(*) FROM fact_inmobiliaria_mes WHERE anio_mes = ? "
                            "AND nivel_riesgo_sancion = 'MEDIO'", [anio_mes]).fetchone()[0]
    hay_datos = ctx.con.execute("SELECT count(*) FROM fact_inmobiliaria_mes WHERE anio_mes = ?",
                                [anio_mes]).fetchone()[0]
    return {"anio_mes": anio_mes, "hay_datos_del_mes": bool(hay_datos), "riesgo_alto": altas,
            "cantidad_riesgo_medio": int(medio),
            "nota": "Riesgo ALTO = más de 5 republicaciones en el mes. Es una alerta, no prueba una infracción."}


def _evidencia(con, id_inmobiliaria: str, anio_mes: str) -> Dict[str, Any]:
    mes = _filas(con, """
        SELECT republicaciones_mes, republicaciones_30d, total_alertas_contradiccion AS contradicciones,
               nivel_riesgo_sancion AS riesgo, total_altas_mes
        FROM fact_inmobiliaria_mes WHERE id_inmobiliaria = ? AND anio_mes = ?""", [id_inmobiliaria, anio_mes])
    if not mes:
        return {"hay_datos": False, "riesgo": "SIN_DATOS", "fuerza_evidencia": "nula"}
    m = mes[0]
    repub = _filas(con, """
        SELECT a.id_origen AS aviso, fb.fecha AS baja, fa.fecha AS nueva_alta, r.dias_transcurridos AS dias,
               r.dentro_ventana_30d AS dentro_30d
        FROM fact_republicacion r
        JOIN dim_fecha fa ON fa.id_fecha = r.id_fecha_alta
        LEFT JOIN dim_fecha fb ON fb.id_fecha = r.id_fecha_baja
        JOIN dim_aviso a ON a.id_aviso = r.id_aviso
        WHERE r.id_inmobiliaria = ? AND fa.anio_mes = ?
        ORDER BY fa.fecha, a.id_origen LIMIT 10""", [id_inmobiliaria, anio_mes])  # desempate fijo: misma salida siempre
    for r in repub:
        r["baja"], r["nueva_alta"] = str(r["baja"]), str(r["nueva_alta"])
    severidad = dict(con.execute("""
        SELECT c.nivel_severidad, count(*) FROM fact_contradiccion c JOIN dim_fecha d ON d.id_fecha = c.id_fecha_alta_aviso
        WHERE c.id_inmobiliaria = ? AND d.anio_mes = ? GROUP BY 1 ORDER BY 1""", [id_inmobiliaria, anio_mes]).fetchall())
    total = m["republicaciones_mes"] or 0
    proporcion = (m["republicaciones_30d"] or 0) / total if total else 0.0
    if total == 0:
        fuerza = "nula"
    elif m["riesgo"] == "ALTO" and proporcion >= PROPORCION_30D_FUERTE:
        fuerza = "fuerte"
    else:
        fuerza = "debil"
    return {"hay_datos": True, "riesgo": m["riesgo"], "republicaciones_mes": total,
            "republicaciones_30d": m["republicaciones_30d"], "proporcion_30d": round(proporcion, 2),
            "contradicciones_por_severidad": {k: int(v) for k, v in severidad.items()},
            "altas_del_mes": m["total_altas_mes"], "republicaciones": repub, "fuerza_evidencia": fuerza}


def evidencia_inmobiliaria(ctx: Contexto, inmobiliaria: str, anio_mes: str) -> Dict[str, Any]:
    inm = _resolver_inmobiliaria(ctx.con, inmobiliaria)
    if not inm["ok"]:
        return inm
    ev = _evidencia(ctx.con, inm["id_inmobiliaria"], anio_mes)
    return {"id_inmobiliaria": inm["id_inmobiliaria"], "razon_social": inm["razon_social"], "plan": inm["plan"],
            "anio_mes": anio_mes, **ev,
            "criterio": (f"Evidencia fuerte: riesgo ALTO y al menos {PROPORCION_30D_FUERTE:.0%} de las republicaciones "
                         "del mes dentro de los 30 días. Si no, débil. Criterio provisorio del equipo.")}


def comparar_avisos(ctx: Contexto, aviso_a: str, aviso_b: str) -> Dict[str, Any]:
    ids = [_resolver_aviso(ctx.con, x) for x in (aviso_a, aviso_b)]
    if None in ids:
        faltan = [x for x, i in zip((aviso_a, aviso_b), ids) if i is None]
        return {"error": f"No existe el aviso {', '.join(faltan)}."}
    par = _filas(ctx.con, """
        SELECT id_par, distancia_metros, ratio_dif_precio, ratio_dif_superficie, dif_ambientes,
               score_similitud_global, es_cruce_interfuente
        FROM fact_par_candidato
        WHERE (id_aviso_a = ? AND id_aviso_b = ?) OR (id_aviso_a = ? AND id_aviso_b = ?)""",
                 [ids[0], ids[1], ids[1], ids[0]])
    if not par:
        return {"son_par_candidato": False,
                "conclusion": "No son un par candidato: no comparten zona y características básicas, así que el "
                              "pipeline no los compara. Se consideran propiedades distintas."}
    p = par[0]
    prob = float(ctx.puntuar([p["id_par"]]).iloc[0])
    from src.e5.modelo_pares import zona  # import diferido: carga sklearn solo si hace falta
    return {"son_par_candidato": True, "probabilidad_misma_propiedad": prob, "zona": zona(prob),
            "distancia_metros": p["distancia_metros"], "dif_precio_relativa": p["ratio_dif_precio"],
            "dif_superficie_relativa": p["ratio_dif_superficie"], "dif_ambientes": p["dif_ambientes"],
            "puntaje_gold": p["score_similitud_global"], "entre_fuentes_distintas": p["es_cruce_interfuente"],
            "nota": "Modelo T08 de E3. Zonas: >= 0,73 revisar primero; 0,50 a 0,73 revisar después; < 0,50 no unificar. "
                    "Nunca se unifica sin revisión humana."}


def revisar_avisos_nuevos(ctx: Contexto, fecha: str, ejemplos: int = 5) -> Dict[str, Any]:
    id_fecha = int(fecha.replace("-", ""))
    filas = _filas(ctx.con, f"""
        SELECT p.id_par, a.id_origen AS aviso_a, b.id_origen AS aviso_b
        FROM fact_par_candidato p
        JOIN dim_aviso a ON a.id_aviso = p.id_aviso_a JOIN dim_aviso b ON b.id_aviso = p.id_aviso_b
        WHERE p.id_fecha_alta_reciente = ?
        ORDER BY p.score_similitud_global DESC, p.id_par LIMIT {PARES_A_PUNTUAR}""", [id_fecha])
    total = ctx.con.execute("SELECT count(*) FROM fact_par_candidato WHERE id_fecha_alta_reciente = ?",
                            [id_fecha]).fetchone()[0]
    if not filas:
        return {"fecha": fecha, "pares_candidatos_del_dia": 0, "pares_puntuados": 0, "revisar_primero": 0,
                "revisar_despues": 0, "ejemplos_revisar_primero": []}
    prob = ctx.puntuar([f["id_par"] for f in filas])
    for f in filas:
        f["probabilidad"] = float(prob.loc[f["id_par"]])
    primero = sorted((f for f in filas if f["probabilidad"] >= 0.73), key=lambda f: -f["probabilidad"])
    despues = [f for f in filas if 0.5 <= f["probabilidad"] < 0.73]
    return {"fecha": fecha, "pares_candidatos_del_dia": int(total), "pares_puntuados": len(filas),
            "revisar_primero": len(primero), "revisar_despues": len(despues),
            "ejemplos_revisar_primero": [{k: f[k] for k in ("aviso_a", "aviso_b", "probabilidad")}
                                         for f in primero[:ejemplos]],
            "nota": f"Se puntúan los {PARES_A_PUNTUAR} pares de mayor puntaje de Gold del día con el modelo T08."}


# ------------------------------------------------------------------ acciones
def crear_tarea_revision(ctx: Contexto, titulo: str, detalle: str, inmobiliaria: str = "",
                         anio_mes: str = "", fecha_avisos: str = "") -> Dict[str, Any]:
    evidencia = None
    id_inm = ""
    if inmobiliaria:
        inm = _resolver_inmobiliaria(ctx.con, inmobiliaria)
        id_inm = inm.get("id_inmobiliaria", "")
    previa = acciones.tarea_vigente(id_inm, anio_mes, fecha_avisos, ctx.ruta_acciones)  # límite: sin repetidas
    if previa:
        return {"ok": False, "rechazada_por_regla": True, "error": f"Ya existe la tarea {previa['id']} para eso."}
    # La evidencia la calcula el código, no el modelo, para que la tarea se pueda verificar.
    if fecha_avisos:
        res = revisar_avisos_nuevos(ctx, fecha_avisos, ejemplos=PARES_EN_TAREA)
        evidencia = {"fecha": fecha_avisos, "revisar_primero": res["revisar_primero"],
                     "pares": res["ejemplos_revisar_primero"][:PARES_EN_TAREA]}
    elif id_inm and anio_mes:
        evidencia = _evidencia(ctx.con, id_inm, anio_mes)
    fila = acciones.registrar("tarea_revision", titulo, detalle, id_inmobiliaria=id_inm, anio_mes=anio_mes,
                              evidencia=evidencia, disparador=ctx.disparador, creada_por=ctx.motor,
                              ruta=ctx.ruta_acciones)
    ctx.acciones_creadas.append(fila)
    return {"ok": True, "id_accion": fila["id"], "estado": fila["estado"]}


def proponer_alerta_sancion(ctx: Contexto, inmobiliaria: str, anio_mes: str, motivo: str) -> Dict[str, Any]:
    """Límite de acción: el código, no el modelo, verifica que la evidencia alcance."""
    inm = _resolver_inmobiliaria(ctx.con, inmobiliaria)
    if not inm["ok"]:
        return inm
    ev = _evidencia(ctx.con, inm["id_inmobiliaria"], anio_mes)
    if ev["fuerza_evidencia"] != "fuerte":
        return {"ok": False, "rechazada_por_regla": True,
                "error": (f"No corresponde proponer una alerta: riesgo {ev['riesgo']}, evidencia "
                          f"{ev['fuerza_evidencia']}. Si hace falta, crear una tarea de revisión.")}
    previa = acciones.alerta_vigente(inm["id_inmobiliaria"], anio_mes, ctx.ruta_acciones)
    if previa:
        return {"ok": False, "rechazada_por_regla": True,
                "error": f"Ya existe la alerta {previa['id']} ({previa['estado']}) para ese mes."}
    titulo = f"Posible sanción a {inm['razon_social']} ({inm['id_inmobiliaria']}) por republicaciones de {anio_mes}"
    fila = acciones.registrar("alerta_sancion", titulo, motivo, id_inmobiliaria=inm["id_inmobiliaria"],
                              anio_mes=anio_mes, evidencia={k: ev[k] for k in ev if k != "hay_datos"},
                              disparador=ctx.disparador, creada_por=ctx.motor, ruta=ctx.ruta_acciones)
    ctx.acciones_creadas.append(fila)
    return {"ok": True, "id_accion": fila["id"], "estado": fila["estado"],
            "nota": "Queda pendiente: una persona del área tiene que aprobarla o rechazarla."}


# ------------------------------------------------------------------ catálogo para el modelo de lenguaje
def _f(nombre: str, descripcion: str, props: Dict[str, Any], requeridos: List[str]) -> Dict[str, Any]:
    return {"type": "function", "function": {"name": nombre, "description": descripcion, "parameters": {
        "type": "object", "properties": props, "required": requeridos}}}


_MES = {"type": "string", "description": "Mes en formato AAAA-MM, por ejemplo 2026-04."}
_INM = {"type": "string", "description": "Código (INM-01347) o razón social de la inmobiliaria."}

DEFINICIONES = [
    _f("consultar_datos", "Responde una pregunta de datos sobre avisos, inmobiliarias, republicaciones, "
       "contradicciones o pares candidatos, escribiendo SQL sobre el modelo estrella (asistente de E4). "
       "Usar para preguntas de la gerencia y conteos o listados.",
       {"pregunta": {"type": "string", "description": "La pregunta en castellano, completa."}}, ["pregunta"]),
    _f("inmobiliarias_en_riesgo", "Lista las inmobiliarias con riesgo de sanción ALTO en un mes.",
       {"anio_mes": _MES}, ["anio_mes"]),
    _f("evidencia_inmobiliaria", "Junta la evidencia de una inmobiliaria en un mes: republicaciones, cuántas "
       "dentro de los 30 días, contradicciones y si la evidencia es fuerte o débil.",
       {"inmobiliaria": _INM, "anio_mes": _MES}, ["inmobiliaria", "anio_mes"]),
    _f("comparar_avisos", "Estima con el modelo de E3 la probabilidad de que dos avisos sean la misma propiedad.",
       {"aviso_a": {"type": "string", "description": "Código del aviso, por ejemplo FI-0037552."},
        "aviso_b": {"type": "string", "description": "Código del otro aviso."}}, ["aviso_a", "aviso_b"]),
    _f("revisar_avisos_nuevos", "Para los avisos publicados en una fecha, puntúa sus pares candidatos con el "
       "modelo de E3 y cuenta cuántos conviene revisar.",
       {"fecha": {"type": "string", "description": "Fecha AAAA-MM-DD."}}, ["fecha"]),
    _f("crear_tarea_revision", "Crea una tarea de revisión para el equipo (sin consecuencias externas). Para "
       "avisos nuevos, indicar fecha_avisos y la tarea incluye los pares a revisar.",
       {"titulo": {"type": "string"}, "detalle": {"type": "string"}, "inmobiliaria": _INM, "anio_mes": _MES,
        "fecha_avisos": {"type": "string", "description": "AAAA-MM-DD, solo para tareas de avisos nuevos."}},
       ["titulo", "detalle"]),
    _f("proponer_alerta_sancion", "Propone una alerta de posible sanción a una inmobiliaria. Tiene consecuencias: "
       "queda pendiente de aprobación humana. Solo se acepta con evidencia fuerte.",
       {"inmobiliaria": _INM, "anio_mes": _MES, "motivo": {"type": "string"}},
       ["inmobiliaria", "anio_mes", "motivo"]),
]

FUNCIONES: Dict[str, Callable[..., Dict[str, Any]]] = {
    "consultar_datos": consultar_datos, "inmobiliarias_en_riesgo": inmobiliarias_en_riesgo,
    "evidencia_inmobiliaria": evidencia_inmobiliaria, "comparar_avisos": comparar_avisos,
    "revisar_avisos_nuevos": revisar_avisos_nuevos, "crear_tarea_revision": crear_tarea_revision,
    "proponer_alerta_sancion": proponer_alerta_sancion,
}
ACCIONES = {"crear_tarea_revision", "proponer_alerta_sancion"}


def ejecutar(ctx: Contexto, nombre: str, argumentos: Dict[str, Any]) -> Dict[str, Any]:
    """Ejecuta una herramienta. Los errores vuelven como texto para que el agente pueda reaccionar."""
    if nombre not in FUNCIONES:
        return {"error": f"Herramienta desconocida: {nombre}"}
    try:
        return FUNCIONES[nombre](ctx, **argumentos)
    except TypeError as e:
        return {"error": f"Argumentos inválidos para {nombre}: {e}"}
    except Exception as e:  # noqa: BLE001 - el agente recibe el error y decide
        return {"error": f"{type(e).__name__}: {e}"}


def a_texto(resultado: Dict[str, Any]) -> str:
    return json.dumps(resultado, ensure_ascii=False, default=str)
