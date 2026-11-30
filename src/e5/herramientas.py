"""Herramientas del agente. Cada una es código determinista: el modelo de lenguaje solo decide cuál usar.

| Herramienta | Tipo | Qué usa |
|---|---|---|
| consultar_datos | lectura | Text-to-SQL de E4 sobre el modelo estrella |
| inmobiliarias_en_riesgo | lectura | Consulta fija a fact_inmobiliaria_mes |
| evidencia_inmobiliaria | lectura | Consultas fijas: republicaciones, ventana de 30 días, contradicciones |
| comparar_avisos | lectura | Modelo T08 de E3 |
| ingresar_avisos_nuevos | automática y reversible | Ingresa un lote: el código retiene los posibles duplicados (modelo T08) |
| consultar_revision_duplicados | lectura | Cola de revisión: cómo quedó un lote o por qué se retuvo un aviso |
| crear_tarea_revision | acción sin consecuencias | Registro de acciones: queda ejecutada |
| proponer_alerta_sancion | acción con consecuencias | Registro de acciones: queda pendiente de aprobación humana |

Las herramientas devuelven resúmenes cortos (no tablas enteras) para gastar pocos tokens.
Decidir si dos avisos son el mismo inmueble no es una herramienta: lo hace una persona (`duplicados.decidir`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import duckdb

from src.e5 import acciones, criterios, duplicados

# Umbral de evidencia fuerte: sale de la matriz de criterios (criterios.json), provisoria y editable por el área.
PROPORCION_30D_FUERTE = criterios.parametro("proporcion_30d_fuerte")
SEGUIMIENTO_EN_TAREA = 40  # inmobiliarias en seguimiento (C1) que se copian a la tarea del cierre
PARES_EN_TAREA = 20        # avisos retenidos que se copian al detalle de una tarea


@dataclass
class Contexto:
    """Lo que las herramientas necesitan: la base, el asistente de E4 y desde qué disparador se llamaron."""
    con: duckdb.DuckDBPyConnection
    consultar: Optional[Callable[[str], Dict[str, Any]]] = None   # Text-to-SQL; se inyecta para poder probar
    puntuar: Optional[Callable[[List[str]], Any]] = None         # modelo T08; ídem
    disparador: str = ""
    motor: str = "agente"                                         # quién decide: queda registrado en cada acción
    ruta_acciones: Any = None
    carpeta_duplicados: Any = None                                # lotes, cola y decisiones de duplicados
    csv: str = ""                                                 # avisos que se están cargando desde la página
    gold: Any = None                                              # carpeta Gold, si no es la del proyecto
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
    for a in altas:  # nivel de la matriz de cada una, calculado por código
        c = _evidencia(ctx.con, a["id_inmobiliaria"], anio_mes)["criterio"]
        a["nivel"], a["criterio"] = c["nivel"], f"{c['codigo']} · {c['nombre']}"
    seguimiento = criterios.seguimiento_del_mes(ctx.con, anio_mes)
    return {"anio_mes": anio_mes, "hay_datos_del_mes": bool(hay_datos), "riesgo_alto": altas,
            "cantidad_riesgo_medio": int(medio),
            "seguimiento_C1": {"cantidad": len(seguimiento), "primeras": seguimiento[:5]},
            "nota": "Riesgo ALTO = más de 5 republicaciones en el mes. Es una alerta, no prueba una infracción. "
                    "Seguimiento C1 = riesgo MEDIO reiterado: va en una sola tarea agrupada."}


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
    hist = criterios.historial(con, id_inmobiliaria, anio_mes)
    criterio = criterios.clasificar(m["riesgo"], proporcion, hist, anio_mes)
    fuerza = "fuerte" if criterio["nivel"] >= 3 else ("nula" if total == 0 else "debil")
    return {"hay_datos": True, "riesgo": m["riesgo"], "republicaciones_mes": total,
            "republicaciones_30d": m["republicaciones_30d"], "proporcion_30d": round(proporcion, 2),
            "contradicciones_por_severidad": {k: int(v) for k, v in severidad.items()},
            "altas_del_mes": m["total_altas_mes"], "republicaciones": repub, "fuerza_evidencia": fuerza,
            "historial_riesgo": hist, "criterio": criterio}


def evidencia_inmobiliaria(ctx: Contexto, inmobiliaria: str, anio_mes: str) -> Dict[str, Any]:
    inm = _resolver_inmobiliaria(ctx.con, inmobiliaria)
    if not inm["ok"]:
        return inm
    ev = _evidencia(ctx.con, inm["id_inmobiliaria"], anio_mes)
    return {"id_inmobiliaria": inm["id_inmobiliaria"], "razon_social": inm["razon_social"], "plan": inm["plan"],
            "anio_mes": anio_mes, **ev,
            "nota": "El nivel sale de la matriz de criterios del equipo (provisoria, no es la política de Properati)."}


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


def ingresar_avisos_nuevos(ctx: Contexto, fecha: str, ejemplos: int = 5) -> Dict[str, Any]:
    """Simula la llegada del lote de una fecha. El código decide, con los umbrales de E3, qué avisos se retienen."""
    if ctx.puntuar is None:
        return {"error": "El modelo de duplicados no está disponible."}
    r = duplicados.ingresar_lote(ctx.con, ctx.puntuar, fecha, ctx.carpeta_duplicados, ejemplos=ejemplos)
    return {**r, "nota": (f"Se puntuaron con el modelo T08 los {duplicados.PARES_A_PUNTUAR} pares de mayor puntaje de "
                          "Gold del día. Retenido (>= 0,73): no se publica hasta que una persona decida en Revisar "
                          "duplicados. Entre 0,50 y 0,73: se publica y el par queda en revisión. Nada se borra.")}


def ingresar_csv(ctx: Contexto) -> Dict[str, Any]:
    """Ingresa los avisos del CSV cargado en la página (`ctx.csv`). El agente no tiene esta herramienta."""
    if ctx.puntuar is None:
        return {"error": "El modelo de duplicados no está disponible."}
    from src.e5 import carga_csv  # import diferido: solo hace falta al cargar un archivo
    try:
        return carga_csv.ingresar(ctx.con, ctx.puntuar, ctx.csv, ctx.carpeta_duplicados, ctx.gold)
    except ValueError as e:  # problemas del archivo: se muestran tal cual a quien lo cargó
        return {"error": str(e)}


def consultar_revision_duplicados(ctx: Contexto, fecha: str = "", aviso: str = "") -> Dict[str, Any]:
    """Cómo quedó un lote (o todos) o por qué se retuvo un aviso, cruzado con la matriz de su inmobiliaria."""
    carpeta = ctx.carpeta_duplicados
    if aviso:
        c = duplicados.cola(carpeta)
        c = c[(c["aviso_nuevo"] == aviso.strip()) | (c["aviso_catalogo"] == aviso.strip())]
        if not len(c):
            return {"error": f"El aviso {aviso} no está en la revisión de duplicados (no se retuvo ni quedó en cola)."}
        est = duplicados.estado_avisos(carpeta)
        nuevo = c.iloc[0]["aviso_nuevo"]
        c = c[c["aviso_nuevo"] == nuevo]
        e = est[est["aviso_nuevo"] == nuevo].iloc[0].to_dict()
        pares = []
        for r in c.itertuples():
            par = _filas(ctx.con, """SELECT distancia_metros, ratio_dif_precio AS dif_precio_relativa,
                                            ratio_dif_superficie AS dif_superficie_relativa, dif_ambientes
                                     FROM fact_par_candidato WHERE id_par = ?""", [r.id_par])
            pares.append({"aviso_catalogo": r.aviso_catalogo, "probabilidad": r.probabilidad, "zona": r.zona,
                          "decision": duplicados.DECISIONES.get(r.decision, "pendiente"), **(par[0] if par else {})})
        out = {"aviso_nuevo": nuevo, "lote": e["fecha_lote"], "estado": e["estado"], "detalle": e["detalle"],
               "pares": pares}
        if e["id_inmobiliaria"] and e["id_inmobiliaria"] != "SIN_DATO":
            mes = e["fecha_lote"][:7]
            inm = _filas(ctx.con, "SELECT razon_social FROM dim_inmobiliaria WHERE id_inmobiliaria = ?",
                         [e["id_inmobiliaria"]])
            criterio = _evidencia(ctx.con, e["id_inmobiliaria"], mes).get("criterio") or {}
            out["inmobiliaria"] = {"id_inmobiliaria": e["id_inmobiliaria"],
                                   "razon_social": inm[0]["razon_social"] if inm else "", "anio_mes": mes,
                                   "criterio": criterio.get("codigo", "sin datos del mes"),
                                   "motivo": criterio.get("motivo", "")}
        out["nota"] = "La decisión (mismo inmueble, distintos o no sé) la toma una persona en Revisar duplicados."
        return out

    ing = duplicados.ingresos(carpeta)
    if fecha:
        ing = ing[ing["fecha_lote"] == fecha]
    if not len(ing):
        return {"error": (f"El lote del {fecha} todavía no se ingresó." if fecha
                          else "Todavía no se ingresó ningún lote de avisos nuevos.")}
    est = duplicados.estado_avisos(carpeta, fecha=fecha)
    retenidos = est[est["estado"] == "retenido"]
    por_inm = []
    for id_inm, g in retenidos.groupby("id_inmobiliaria"):
        if not id_inm or id_inm == "SIN_DATO":
            continue
        mes = g.iloc[0]["fecha_lote"][:7]
        criterio = _evidencia(ctx.con, id_inm, mes).get("criterio") or {}
        por_inm.append({"id_inmobiliaria": id_inm, "retenidos": len(g), "anio_mes": mes,
                        "criterio": criterio.get("codigo", "sin datos"), "nivel": criterio.get("nivel", 0)})
    por_inm.sort(key=lambda x: (-x["nivel"], -x["retenidos"], x["id_inmobiliaria"]))
    return {"lotes": ing["fecha_lote"].tolist(),
            "avisos_ingresados": int(ing["avisos_del_lote"].astype(int).sum()),
            "estados": {k: int(v) for k, v in est["estado"].value_counts().sort_index().items()},
            "retenidos_por_inmobiliaria": por_inm[:10],
            "inmobiliarias_con_retenidos": len(por_inm),
            "retenidos_de_inmobiliarias_en_C3_o_C4": [x for x in por_inm if x["nivel"] >= 3],
            "nota": ("Estados: retenido (espera revisión humana), duplicado (una persona confirmó que es el mismo "
                     "inmueble; no se publica, no se borra), publicado. El nivel C0 a C4 es el de la inmobiliaria "
                     "en el mes del lote.")}


# ------------------------------------------------------------------ acciones
def crear_tarea_revision(ctx: Contexto, titulo: str, detalle: str, inmobiliaria: str = "",
                         anio_mes: str = "", fecha_avisos: str = "", seguimiento_mes: str = "") -> Dict[str, Any]:
    evidencia = None
    id_inm = ""
    if inmobiliaria:
        inm = _resolver_inmobiliaria(ctx.con, inmobiliaria)
        if not inm["ok"]:
            return inm
        id_inm = inm["id_inmobiliaria"]
    previa = acciones.tarea_vigente(id_inm, anio_mes, fecha_avisos, ctx.ruta_acciones,
                                    seguimiento_mes=seguimiento_mes)  # límite: sin repetidas
    if previa:
        return {"ok": False, "rechazada_por_regla": True, "error": f"Ya existe la tarea {previa['id']} para eso."}
    # La evidencia la calcula el código, no el modelo, para que la tarea se pueda verificar.
    if seguimiento_mes:
        lista = criterios.seguimiento_del_mes(ctx.con, seguimiento_mes)
        if not lista:
            return {"ok": False, "rechazada_por_regla": True,
                    "error": f"No hay inmobiliarias en seguimiento (C1) en {seguimiento_mes}."}
        evidencia = {"seguimiento_mes": seguimiento_mes, "criterio": "C1 · Seguimiento", "cantidad": len(lista),
                     "inmobiliarias": lista[:SEGUIMIENTO_EN_TAREA]}
        anio_mes = anio_mes or seguimiento_mes
    elif fecha_avisos:
        res = ingresar_avisos_nuevos(ctx, fecha_avisos, ejemplos=PARES_EN_TAREA)
        if res.get("error"):
            return res
        if not res["retenidos"]:
            return {"ok": False, "rechazada_por_regla": True,
                    "error": f"El lote del {fecha_avisos} no tiene avisos retenidos: no hace falta una tarea."}
        evidencia = {"fecha": fecha_avisos, "retenidos": res["retenidos"],
                     "publicados_con_revision": res["publicados_con_revision"],
                     "avisos": res["ejemplos_retenidos"][:PARES_EN_TAREA]}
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
    criterio = ev.get("criterio") or {"nivel": 0, "codigo": "C0", "nombre": "Sin acción", "motivo": "no hay datos del mes"}
    if criterio["nivel"] < 3:
        return {"ok": False, "rechazada_por_regla": True,
                "error": (f"No corresponde proponer una alerta: queda en {criterio['codigo']} ({criterio['nombre']}) "
                          f"porque {criterio['motivo']}. La alerta exige C3 o C4.")}
    previa = acciones.alerta_vigente(inm["id_inmobiliaria"], anio_mes, ctx.ruta_acciones)
    if previa:
        return {"ok": False, "rechazada_por_regla": True,
                "error": f"Ya existe la alerta {previa['id']} ({previa['estado']}) para ese mes."}
    titulo = (f"Posible sanción a {inm['razon_social']} ({inm['id_inmobiliaria']}) por republicaciones de {anio_mes}"
              f" · {criterio['codigo']} {criterio['nombre']}")
    fila = acciones.registrar("alerta_sancion", titulo, motivo, id_inmobiliaria=inm["id_inmobiliaria"],
                              anio_mes=anio_mes, evidencia={k: ev[k] for k in ev if k != "hay_datos"},
                              disparador=ctx.disparador, creada_por=ctx.motor, ruta=ctx.ruta_acciones)
    ctx.acciones_creadas.append(fila)
    return {"ok": True, "id_accion": fila["id"], "estado": fila["estado"], "criterio": criterio["codigo"],
            "nota": "Queda pendiente: una persona del área tiene que aprobarla o rechazarla. Si la aprueba, se notifica "
                    "a la inmobiliaria y se abre el plazo de descargo."}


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
    _f("inmobiliarias_en_riesgo", "Lista las inmobiliarias con riesgo de sanción ALTO en un mes, con su nivel de la "
       "matriz, y cuántas quedan en seguimiento (C1, riesgo MEDIO reiterado).",
       {"anio_mes": _MES}, ["anio_mes"]),
    _f("evidencia_inmobiliaria", "Junta la evidencia de una inmobiliaria en un mes (republicaciones, cuántas dentro "
       "de los 30 días, contradicciones, riesgo de los meses anteriores) y su nivel en la matriz de criterios: "
       "C0 sin acción, C1 seguimiento, C2 revisión prioritaria, C3 alerta, C4 alerta por reincidencia.",
       {"inmobiliaria": _INM, "anio_mes": _MES}, ["inmobiliaria", "anio_mes"]),
    _f("comparar_avisos", "Estima con el modelo de E3 la probabilidad de que dos avisos sean la misma propiedad.",
       {"aviso_a": {"type": "string", "description": "Código del aviso, por ejemplo FI-0037552."},
        "aviso_b": {"type": "string", "description": "Código del otro aviso."}}, ["aviso_a", "aviso_b"]),
    _f("ingresar_avisos_nuevos", "Ingresa el lote de avisos nuevos de una fecha. El código los compara con el "
       "catálogo con el modelo de E3 y retiene los posibles duplicados hasta que una persona decida. Si el lote ya "
       "se ingresó, devuelve cómo quedó.",
       {"fecha": {"type": "string", "description": "Fecha AAAA-MM-DD."}}, ["fecha"]),
    _f("consultar_revision_duplicados", "Cómo quedó la revisión de duplicados: sin argumentos, todos los lotes; con "
       "fecha, un lote (cuántos retenidos, duplicados confirmados y publicados, y de qué inmobiliarias, con su nivel "
       "de la matriz); con aviso, por qué se retuvo ese aviso, con qué aviso del catálogo se parece y la decisión.",
       {"fecha": {"type": "string", "description": "Fecha del lote AAAA-MM-DD (opcional)."},
        "aviso": {"type": "string", "description": "Código del aviso (opcional)."}}, []),
    _f("crear_tarea_revision", "Crea una tarea de revisión para el equipo (sin consecuencias externas): para una "
       "inmobiliaria en C2, para avisos puntuales (indicarlos en el detalle), para los avisos retenidos de un lote "
       "(fecha_avisos) o la tarea agrupada de seguimiento C1 de un mes (seguimiento_mes).",
       {"titulo": {"type": "string"}, "detalle": {"type": "string"}, "inmobiliaria": _INM, "anio_mes": _MES,
        "fecha_avisos": {"type": "string", "description": "AAAA-MM-DD, solo para tareas de avisos nuevos."},
        "seguimiento_mes": {"type": "string",
                            "description": "AAAA-MM, solo para la tarea agrupada de seguimiento C1."}},
       ["titulo", "detalle"]),
    _f("proponer_alerta_sancion", "Propone una alerta de posible sanción a una inmobiliaria. Tiene consecuencias: "
       "queda pendiente de aprobación humana. Solo se acepta si la inmobiliaria está en C3 o C4.",
       {"inmobiliaria": _INM, "anio_mes": _MES, "motivo": {"type": "string"}},
       ["inmobiliaria", "anio_mes", "motivo"]),
]

FUNCIONES: Dict[str, Callable[..., Dict[str, Any]]] = {
    "consultar_datos": consultar_datos, "inmobiliarias_en_riesgo": inmobiliarias_en_riesgo,
    "evidencia_inmobiliaria": evidencia_inmobiliaria, "comparar_avisos": comparar_avisos,
    "ingresar_avisos_nuevos": ingresar_avisos_nuevos, "consultar_revision_duplicados": consultar_revision_duplicados,
    "crear_tarea_revision": crear_tarea_revision,
    "proponer_alerta_sancion": proponer_alerta_sancion,
}
# Lo que hace la página cuando alguien carga un archivo. El agente no la tiene: ni la ve ni puede ejecutarla.
SOLO_REGLAS: Dict[str, Callable[..., Dict[str, Any]]] = {"ingresar_csv": ingresar_csv}
ACCIONES = {"crear_tarea_revision", "proponer_alerta_sancion"}


def ejecutar(ctx: Contexto, nombre: str, argumentos: Dict[str, Any]) -> Dict[str, Any]:
    """Ejecuta una herramienta. Los errores vuelven como texto para que el agente pueda reaccionar."""
    funcion = FUNCIONES.get(nombre) or (SOLO_REGLAS.get(nombre) if ctx.motor == "reglas" else None)
    if funcion is None:
        return {"error": f"Herramienta desconocida: {nombre}"}
    try:
        return funcion(ctx, **argumentos)
    except TypeError as e:
        return {"error": f"Argumentos inválidos para {nombre}: {e}"}
    except Exception as e:  # noqa: BLE001 - el agente recibe el error y decide
        return {"error": f"{type(e).__name__}: {e}"}


def a_texto(resultado: Dict[str, Any]) -> str:
    return json.dumps(resultado, ensure_ascii=False, default=str)
