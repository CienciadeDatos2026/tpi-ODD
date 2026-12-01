"""Página del agente de catálogo (E5).

Correr desde la raíz del repo:
    streamlit run src/e5/app.py

Se elige qué hacer (una pregunta, el cierre de un mes o el ingreso de un lote de avisos), se ve paso a paso qué
herramienta se usó y por qué, las alertas se aprueban o rechazan en Pendientes y los avisos retenidos por posible
duplicado los decide una persona en Revisar duplicados.
La apariencia está en `estilo.py` y en `.streamlit/config.toml`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import streamlit as st  # noqa: E402

from src.e5 import estilo as E  # noqa: E402

st.set_page_config(page_title="Agente de catálogo · Properati", page_icon=":material/apartment:", layout="wide")
# Al entrar, pantalla de carga mientras se arma la página: los import de abajo y las primeras consultas tardan.
# El lugar se reserva en todas las ejecuciones para que el resto de la página no cambie de posición.
carga_inicial = st.empty()
if "pagina_lista" not in st.session_state:
    E.pantalla_de_carga(carga_inicial)

import pandas as pd  # noqa: E402

from src.e5 import acciones, carga_csv, criterios, duplicados, motivos, trazas  # noqa: E402
from src.e5.agente import Disparador, Paso, armar_agente  # noqa: E402
from src.e5.enrutador import EnrutadorAutomatico, elegir  # noqa: E402
from src.e5.herramientas import PROPORCION_30D_FUERTE  # noqa: E402
from src.e5.modelo_pares import (UMBRAL_REVISAR_DESPUES, UMBRAL_REVISAR_PRIMERO, entrenar,  # noqa: E402
                                 ruta_modelo)

E.aplicar()

ESTADOS = {"pendiente_aprobacion": "Pendiente", "aprobada": "Aprobada", "rechazada": "Rechazada",
           "ejecutada": "Ejecutada", "hecha": "Hecha"}
TIPOS = {"alerta_sancion": "Alerta de posible sanción", "tarea_revision": "Tarea de revisión",
         "tarea_correccion": "Tarea de corrección", "notificacion_descargo": "Notificación y plazo de descargo"}
TIPO_DE = {"crear_tarea_revision": "tarea_revision", "crear_tarea_correccion": "tarea_correccion",
           "proponer_alerta_sancion": "alerta_sancion"}   # qué tipo de acción registra cada herramienta
# Pedidos donde el agente aporta de verdad: interpretar, encadenar pasos, respetar una negación, explicar o
# pedir que se precise. Las consultas simples y los eventos los resuelven las reglas fijas.
EJEMPLOS = {  # etiqueta corta -> pedido completo
    "Revisar y decidir": "Revisá si corresponde alertar a Godoy & Peralta por las republicaciones de marzo de 2026.",
    "Buscar reincidentes": "De las inmobiliarias con riesgo alto en 2026, ¿alguna es reincidente? Si lo es, "
                           "proponé la alerta.",
    "Solo informar": "No propongas nada todavía: decime cómo está Estudio Gutiérrez - Ferreyra en abril de 2026 y "
                     "qué nivel de la matriz le tocaría.",
    "Explicar una decisión": "¿Por qué no corresponde alertar a Inmobiliaria Las Toninas por abril de 2026?",
    "Nombre ambiguo": "Revisá a Ferreyra por abril de 2026.",
    "Comparar y actuar": "¿Los avisos 419433 y 419434 son la misma propiedad? Si lo son, creá una tarea para "
                         "revisarlos.",
    "Resumir un lote": "¿Cómo quedaron los avisos cargados por CSV? ¿Alguno de los retenidos es de una "
                       "inmobiliaria en C3 o C4?",
    "Explicar un retenido": "¿Por qué quedó retenido el aviso NUEVO-101? ¿Su inmobiliaria tiene antecedentes?",
    "Por qué está en seguimiento": "¿Por qué Grupo Peralta está en seguimiento si casi no republica?",
    "Pedir correcciones": "¿Qué inmobiliaria tuvo más contradicciones en julio de 2026? Creá la tarea de corrección "
                          "que corresponda.",
    "Ver contradicciones": "Mostrame avisos de Grupo Peralta con contradicción de ambientes y qué dice el título.",
}
MODOS = {"pregunta": ":material/chat_bubble: Pregunta", "cierre_mes": ":material/calendar_month: Cierre de mes",
         "avisos_csv": ":material/inbox: Ingreso de avisos"}
CARGAS = {"archivo": ":material/upload_file: Subir un archivo", "texto": ":material/content_paste: Pegar el texto"}
NOMBRES_SISTEMA = {"agente": "Agente (decide un modelo de lenguaje)", "reglas": "Reglas fijas (decide el código)",
                   "automatico": "Automático"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio"]
ICONOS = {"consultar_datos": ":material/search:", "inmobiliarias_en_riesgo": ":material/monitoring:",
          "evidencia_inmobiliaria": ":material/receipt_long:", "comparar_avisos": ":material/compare_arrows:",
          "ingresar_avisos_nuevos": ":material/inbox:", "consultar_revision_duplicados": ":material/content_copy:",
          "ingresar_csv": ":material/upload_file:", "crear_tarea_revision": ":material/task_alt:",
          "crear_tarea_correccion": ":material/edit_note:",
          "proponer_alerta_sancion": ":material/flag:"}
NOMBRES = {"consultar_datos": "Consultar datos (Text-to-SQL de E4)", "inmobiliarias_en_riesgo": "Inmobiliarias en riesgo",
           "evidencia_inmobiliaria": "Evidencia de la inmobiliaria", "comparar_avisos": "Comparar avisos (modelo de E3)",
           "ingresar_avisos_nuevos": "Ingresar avisos nuevos (modelo de E3)",
           "ingresar_csv": "Cargar avisos del CSV (modelo de E3)",
           "consultar_revision_duplicados": "Consultar la revisión de duplicados", "crear_tarea_revision": "Crear tarea de revisión",
           "crear_tarea_correccion": "Crear tarea de corrección (calidad de datos)",
           "proponer_alerta_sancion": "Proponer alerta de sanción"}
INGRESOS = ("ingresar_avisos_nuevos", "ingresar_csv")
DESTACADOS = ("consultar_datos", "comparar_avisos") + INGRESOS
ADELANTO = 20  # pares siguientes cuyas fichas se traen de antemano en Revisar duplicados
ESTADOS_AVISO = {"retenido": "Retenido", "duplicado": "Duplicado confirmado", "publicado": "Publicado"}
TONO_AVISO = {"retenido": "pendiente_aprobacion", "duplicado": "rechazada", "publicado": "ejecutada"}  # su resultado también se muestra debajo de la respuesta


@st.cache_resource(show_spinner="Cargando la base, el modelo de E3 y el asistente de E4…")
def agente():
    return armar_agente()


# ------------------------------------------------------------------ cómo se muestra cada paso
def tabla(filas, columnas=None) -> None:
    st.dataframe(pd.DataFrame(filas, columns=columnas), hide_index=True, width="stretch")


def estado_visible(tipo: str, estado: str) -> tuple:
    """(clase de la insignia, texto). Una tarea "ejecutada" solo está anotada: en la página es una tarea abierta."""
    if tipo in acciones.TAREAS and estado == "ejecutada":
        return "abierta", "Abierta"
    return estado, ESTADOS.get(estado, estado)


def mostrar_criterio(c: dict) -> None:
    """Un nivel de la matriz que aplicó el código, con su motivo."""
    if not c:
        return
    codigo = str(c.get("codigo", ""))
    tono = "oscura" if codigo.startswith("C") and c.get("nivel", 0) >= 3 else ""
    if codigo.startswith("D") and c.get("nivel", 0) >= 1:
        tono = "pendiente_aprobacion"
    linea = "Calidad de datos" if codigo.startswith("D") else "Sanción"
    E.pintar(E.insignia(f"{codigo} · {c['nombre']}", tono)
             + f'<div class="meta" style="margin-top:6px">{linea}: {E.esc(c.get("motivo", ""))}</div>')


def mostrar_historial(historial) -> None:
    """Riesgo de los meses anteriores y de dónde salió. Las acciones viejas guardadas no traen el origen."""
    if not historial:
        return
    partes = [f"{h['anio_mes']} {h['riesgo']}" + (f" (por {h['por']})" if h.get("por") else "") for h in historial]
    st.caption("Riesgo de los últimos meses: " + " · ".join(partes))


def mostrar_evidencia(r: dict) -> None:
    mostrar_criterio(r.get("criterio"))
    mostrar_criterio(r.get("criterio_calidad"))
    if r.get("motivo_del_riesgo"):
        st.markdown(f"**Por qué:** {r['motivo_del_riesgo']}.")
    mostrar_historial(r.get("historial_riesgo"))
    proporcion = r.get("proporcion_30d") or 0
    items = [("Republicaciones del mes", r.get("republicaciones_mes")),
             ("Dentro de 30 días", r.get("republicaciones_30d"))]
    if r.get("alertas_contradiccion") is not None:
        items.append(("Contradicciones", r["alertas_contradiccion"]))
    elif r.get("contradicciones_por_severidad") is not None:
        items.append(("Contradicciones", sum(r["contradicciones_por_severidad"].values())))
    items.append(("Evidencia de republicación", str(r.get("fuerza_evidencia", "")).replace("debil", "débil")))
    E.pintar(E.datos(items))
    E.pintar(E.medidor(proporcion, "de las republicaciones del mes, dentro de los 30 días",
                       [(PROPORCION_30D_FUERTE, f"menos de {PROPORCION_30D_FUERTE:.0%}", "coral"),
                        (1.0, f"{PROPORCION_30D_FUERTE:.0%} o más", "verde")]))
    if r.get("contradicciones_por_tipo"):
        tasa = r.get("alertas_por_cada_100_altas")
        st.caption("Contradicciones del mes por tipo (alertas sin validar)"
                   + (f" · {tasa} cada 100 avisos dados de alta" if tasa is not None else ""))
        tabla([[t, n] for t, n in r["contradicciones_por_tipo"].items()], ["Tipo", "Alertas"])


def mostrar_comparacion(r: dict) -> None:
    if "probabilidad_misma_propiedad" not in r:
        st.markdown(r.get("conclusion", ""))
        return
    E.pintar(E.medidor(r["probabilidad_misma_propiedad"],
                       f"probabilidad de que sean la misma propiedad · zona: {r['zona'].replace('_', ' ')}",
                       [(UMBRAL_REVISAR_DESPUES, "no unificar", "coral"),
                        (UMBRAL_REVISAR_PRIMERO, "revisar después", "ambar"),
                        (1.0, "revisar primero", "verde")]))
    st.caption("Nunca se unifica sin revisión humana.")


def mostrar_resultado_herramienta(paso: Paso) -> None:
    r = paso.resultado or {}
    if r.get("error"):
        st.warning(r["error"])
        if r.get("candidatas"):
            tabla(r["candidatas"])
    elif paso.herramienta == "consultar_datos" and r.get("columnas"):
        st.code(r.get("sql", ""), language="sql", wrap_lines=True)
        st.caption(f"{r.get('n_filas')} filas." + (" Se muestran las primeras 10." if r.get("truncado") else ""))
    elif paso.herramienta == "comparar_avisos" and "son_par_candidato" in r:
        mostrar_comparacion(r)
    elif paso.herramienta == "inmobiliarias_en_riesgo" and r.get("riesgo_alto") is not None:
        if r["riesgo_alto"]:
            tabla(r["riesgo_alto"])
        else:
            st.caption(f"Ninguna inmobiliaria con riesgo ALTO en {r.get('anio_mes')}.")
        seguimiento = (r.get("seguimiento_C1") or {}).get("cantidad", 0)
        if seguimiento:
            st.caption(f"En seguimiento (C1, republicaciones reiteradas): {seguimiento} inmobiliarias.")
        calidad = r.get("calidad_de_datos") or {}
        if calidad.get("cantidad"):
            st.caption(f"Calidad de datos, por contradicciones: {calidad['D2']} inmobiliarias en D2 y "
                       f"{calidad['D1']} en D1. No es sanción.")
    elif paso.herramienta == "evidencia_inmobiliaria" and r.get("hay_datos"):
        st.markdown(f"**{r.get('razon_social', '')}** · {r.get('anio_mes', '')}")
        mostrar_evidencia(r)
        if r.get("republicaciones"):
            tabla(r["republicaciones"])
    elif paso.herramienta in INGRESOS and "avisos_del_lote" in r:
        mostrar_lote(r)
    elif paso.herramienta == "consultar_revision_duplicados" and ("estados" in r or "pares" in r):
        if "pares" in r:
            E.pintar(E.insignia(ESTADOS_AVISO.get(r["estado"], r["estado"]), TONO_AVISO.get(r["estado"], ""))
                     + f'Aviso {E.esc(r["aviso_nuevo"])} · lote {E.esc(r["lote"])} · {E.esc(r["detalle"])}')
            tabla(r["pares"])
            if r.get("inmobiliaria"):
                i = r["inmobiliaria"]
                st.caption(f"{i['razon_social']} ({i['id_inmobiliaria']}) en {i['anio_mes']}: {i['criterio']}. {i['motivo']}")
        else:
            E.pintar(E.datos([("Lotes", ", ".join(r["lotes"])), ("Avisos ingresados", r["avisos_ingresados"])]
                             + [(ESTADOS_AVISO.get(k, k), v) for k, v in r["estados"].items()]))
            if r.get("retenidos_por_inmobiliaria"):
                tabla(r["retenidos_por_inmobiliaria"])
    elif "id_accion" in r:
        clase, texto = estado_visible(TIPO_DE.get(paso.herramienta, "alerta_sancion"), r["estado"])
        E.pintar(E.insignia(texto, clase) + f"Acción #{E.esc(r['id_accion'])}")
    else:
        st.json(r, expanded=False)


def mostrar_lote(r: dict) -> None:
    E.pintar(E.datos([("Avisos del lote", r["avisos_del_lote"]), ("Retenidos", r["retenidos"]),
                      ("Publicados con un par en revisión", r["publicados_con_revision"]),
                      ("Publicados", r["publicados"])]))
    if r.get("detalle"):   # carga por CSV: qué pasó con cada aviso
        tabla([[d["aviso_nuevo"], d["resultado"],
                "—" if d["probabilidad"] is None else f"{d['probabilidad']:.0%}", d["parecido_a"] or "—"]
               for d in r["detalle"]], ["Aviso nuevo", "Resultado", "Probabilidad más alta", "Se parece a"])
    elif r.get("ejemplos_retenidos"):
        tabla(r["ejemplos_retenidos"])
    st.caption(("El lote ya se había ingresado: se muestra cómo quedó. " if r.get("ya_ingresado") else "")
               + "Los retenidos no se publican hasta que una persona decida en la pestaña Revisar duplicados. "
               "Nada se borra.")


def mostrar_destacado(paso: Paso) -> None:
    r = paso.resultado or {}
    if paso.herramienta == "consultar_datos" and r.get("columnas"):
        tabla(r["filas"], r["columnas"])
        if r.get("truncado"):
            st.caption(f"Se muestran las primeras 10 de {r.get('n_filas')} filas.")
    elif paso.herramienta == "comparar_avisos" and "probabilidad_misma_propiedad" in r:
        mostrar_comparacion(r)
    elif paso.herramienta in INGRESOS and "avisos_del_lote" in r:
        mostrar_lote(r)


def mostrar_paso(paso: Paso) -> None:
    if paso.tipo == "verificacion":
        st.warning(paso.descripcion + ". Se le pide al modelo que la haga o corrija el texto.",
                   icon=":material/fact_check:")
        return
    if paso.tipo == "decision":
        origen = "caché" if paso.desde_cache else f"{paso.segundos} s"
        E.pintar(E.insignia("Modelo", "oscura") + f"<b>{E.esc(paso.descripcion)}</b> "
                 f'<span class="meta">· {E.esc(paso.proveedor)} · {paso.tokens} tokens · {origen}</span>')
    else:
        with st.container(border=True):
            st.markdown(f"{ICONOS.get(paso.herramienta, ':material/build:')} "
                        f"**{NOMBRES.get(paso.herramienta, paso.herramienta)}**")
            if paso.argumentos:
                st.caption("Con: " + ", ".join(f"{k} = {v}" for k, v in paso.argumentos.items()))
            mostrar_resultado_herramienta(paso)


def mostrar_acciones(lista) -> None:
    for a in lista:
        clase, texto = estado_visible(a["tipo"], a["estado"])
        E.pintar(E.fila_accion(a["titulo"], clase, texto,
                               f"{TIPOS.get(a['tipo'], a['tipo'])} #{a['id']}", a["tipo"] == "alerta_sancion"))


def mostrar_detalle_tarea(ev: dict) -> None:
    """Los datos que el código adjuntó a la tarea: cambian según para qué se creó."""
    if not ev:
        st.caption("Esta tarea no tiene datos adjuntos: lo que hay que revisar está en la descripción.")
    elif "calidad_mes" in ev:
        lista = ev.get("inmobiliarias", [])
        st.markdown(f"**{ev['cantidad']} inmobiliarias para pedir correcciones** en {ev['calidad_mes']} · "
                    f"{ev['D2']} prioritarias (D2)")
        tabla([[i["nivel"], i["id_inmobiliaria"], i["razon_social"], i["alertas"], i["meses_con_alertas"]]
               for i in lista],
              ["Nivel", "Código", "Inmobiliaria", "Alertas del mes",
               f"Meses con {criterios.parametro('minimo_alertas_calidad')} o más "
               f"(de {criterios.parametro('meses_ventana_seguimiento')})"])
        st.caption((f"La tarea guarda las primeras {len(lista)}. " if ev["cantidad"] > len(lista) else "")
                   + "Para ver los avisos y los fragmentos de una, pedile al agente su tarea de corrección.")
    elif ev.get("linea") == "calidad":
        lista = ev.get("lista", [])
        st.markdown(f"**{ev['criterio']}** · {ev['alertas']} alertas en {ev['avisos_con_alerta']} avisos")
        tabla([[a["aviso"], a["tipo"], a["en_la_ficha"], a["en_el_texto"], a["fragmento"]] for a in lista],
              ["Aviso", "Contradicción", "En la ficha", "En el texto", "Fragmento"])
        st.caption((f"Se muestran {len(lista)} de las {ev['alertas']} alertas. " if ev["alertas"] > len(lista) else "")
                   + "Son alertas automáticas sin validar: conviene revisarlas antes de enviar el pedido.")
    elif "seguimiento_mes" in ev:
        lista = ev.get("inmobiliarias", [])
        st.markdown(f"**{ev['cantidad']} inmobiliarias para seguir** · riesgo repetido hasta "
                    f"{ev['seguimiento_mes']}")
        tabla([[i["id_inmobiliaria"], i["razon_social"], i["meses_con_riesgo"]] for i in lista],
              ["Código", "Inmobiliaria", f"Meses con riesgo (de {criterios.parametro('meses_ventana_seguimiento')})"])
        if ev["cantidad"] > len(lista):
            st.caption(f"La tarea guarda las primeras {len(lista)}.")
    elif "fecha" in ev:
        avisos = ev.get("avisos", [])
        E.pintar(E.datos([("Lote", ev["fecha"]), ("Avisos retenidos", ev.get("retenidos")),
                          ("Publicados con un par en revisión", ev.get("publicados_con_revision"))]))
        tabla([[a["aviso_nuevo"], a["parecido_a"], f"{a['probabilidad']:.0%}"] for a in avisos],
              ["Aviso nuevo", "Se parece a", "Probabilidad"])
        st.caption((f"Se muestran {len(avisos)} de los retenidos. " if ev.get("retenidos", 0) > len(avisos) else "")
                   + "Cada par se decide en la pestaña Revisar duplicados.")
    elif ev.get("hay_datos"):
        mostrar_evidencia(ev)
        if ev.get("republicaciones"):
            tabla(ev["republicaciones"])
    else:
        st.caption("No hay datos de esa inmobiliaria en el mes indicado.")


def es_salida_cruda(texto: str) -> bool:
    """Las reglas fijas devuelven el resultado de la herramienta como JSON: se muestra ya armado, no como texto."""
    try:
        return isinstance(json.loads(texto), dict)
    except (TypeError, ValueError):
        return False


def mostrar_corrida(corrida: dict, indice: int) -> None:
    with st.container(border=True, key=f"corrida{indice}"):
        E.pintar(f'{E.insignia(corrida["modo"], "oscura")}<span class="meta">{E.esc(corrida["resumen"])}</span>'
                 f'<div class="pregunta">{E.esc(corrida["entrada"])}</div>'
                 f'<div class="meta">{E.esc(corrida.get("motivo", ""))}</div>')
        if corrida["error"]:
            st.error(corrida["error"])
        if corrida.get("advertencia"):
            st.warning(corrida["advertencia"], icon=":material/fact_check:")
        herramientas = [p for p in corrida["pasos"] if p.tipo == "herramienta"]
        respuesta = corrida["respuesta"]
        if es_salida_cruda(respuesta):
            ultimo = herramientas[-1] if herramientas else None
            resultado = (ultimo.resultado or {}) if ultimo else {}
            if resultado.get("error"):
                st.warning(resultado["error"])
            elif resultado.get("son_par_candidato") is False or resultado.get("respondible") is False:
                st.markdown(resultado.get("conclusion") or resultado.get("nota", ""))
        else:
            st.markdown(respuesta.replace("\n", "  \n") if respuesta else "_Sin respuesta._")
        destacados = [p for p in herramientas if p.herramienta in DESTACADOS]
        if destacados:
            mostrar_destacado(destacados[-1])
        if corrida["acciones"]:
            mostrar_acciones(corrida["acciones"])
        with st.expander("Cómo lo resolvió", icon=":material/route:", expanded=False):
            for paso in corrida["pasos"]:
                mostrar_paso(paso)


def numero(v, sufijo="") -> str:
    try:
        return f"{float(v):,.0f}{sufijo}".replace(",", ".") if v is not None and v == v else "—"
    except (TypeError, ValueError):
        return "—"


def ficha_aviso(a: dict, titulo: str) -> None:
    if not a:
        st.caption("Sin datos del aviso.")
        return
    E.pintar('<div class="cabecera-aviso">' + E.insignia(titulo, "oscura") + f'<b>{E.esc(a.get("codigo"))}</b> '
             f'<span class="meta">· {E.esc(a.get("inmobiliaria"))} · {E.esc(a.get("fuente"))} · '
             f'alta {E.esc(a.get("fecha_alta"))}</span></div>'
             f'<div class="titulo-aviso">{E.esc((a.get("titulo") or "")[:140])}</div>')
    E.pintar(E.datos([("Precio", numero(a.get("precio_usd"), " USD")), ("Superficie", numero(a.get("superficie_total_m2"), " m²")),
                      ("Ambientes", numero(a.get("ambientes"))), ("Dormitorios", numero(a.get("dormitorios")))]))
    st.caption(f"{a.get('tipo_propiedad') or ''} · {a.get('tipo_operacion') or ''} · {a.get('direccion') or 'sin dirección'}")
    if a.get("descripcion"):
        with st.expander("Descripción"):
            st.write(a["descripcion"][:1200])


def fichas_de(cola: pd.DataFrame, cuantos: int) -> dict:
    """Datos de los avisos de los pares a la vista. Se guardan en la sesión y, cuando falta alguno, se traen de una
    vez también los de los pares siguientes: así decidir un par no vuelve a consultar la base."""
    guardadas = st.session_state.setdefault("fichas", {})
    guardadas.update(duplicados.fichas_cargadas())   # los que entraron por CSV no están en la base
    columnas = ["id_aviso_nuevo", "id_aviso_catalogo"]
    if any(i not in guardadas for i in cola.head(cuantos)[columnas].values.ravel()):
        faltan = [i for i in dict.fromkeys(cola.head(cuantos + ADELANTO)[columnas].values.ravel())
                  if i not in guardadas]
        con = agente().ctx.con.cursor()  # conexión propia: la compartida falla si hay otra consulta en curso
        encontradas = duplicados.detalles_avisos(con, faltan)
        guardadas.update({i: encontradas.get(i, {}) for i in faltan})
    return guardadas


def usar_ejemplo() -> None:
    elegido = st.session_state.get("ejemplo")
    if elegido:
        st.session_state.pregunta = EJEMPLOS[elegido]


def leer_archivo(contenido: bytes) -> str:
    """Excel suele guardar en Latin-1; el resto, en UTF-8."""
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("latin-1")


# ------------------------------------------------------------------ encabezado
res = acciones.resumen()
pendientes = acciones.pendientes()
res_dup = duplicados.resumen()
E.pintar(E.marca("Properati · Catálogo", "Entrega 5 · Agentes · Equipo ODD")
         # número junto a cada pestaña, según su posición
         + E.contadores({2: len(pendientes), 3: res["tareas_abiertas"], 4: res_dup["pares_pendientes"]}))

# ------------------------------------------------------------------ modelo de E3 entrenado
if not ruta_modelo().exists():
    carga_inicial.empty()
    st.warning("Falta el modelo de duplicados de E3 (`artifacts/e5/modelo_t08.joblib`). Se entrena una sola vez "
               "con los pares etiquetados y tarda alrededor de un minuto.")
    if st.button("Entrenar el modelo ahora", type="primary"):
        with st.spinner("Entrenando T08…"):
            entrenar()
        st.rerun()
    st.stop()

# ------------------------------------------------------------------ estado de la sesión
st.session_state.setdefault("corridas", [])
st.session_state.setdefault("tokens", 0)
st.session_state.setdefault("pregunta", next(iter(EJEMPLOS.values())))
# Se reasigna en cada ejecución para que el texto pegado no se pierda al pasar a "Subir un archivo".
st.session_state.csv_pegado = st.session_state.get("csv_pegado", "")

# ------------------------------------------------------------------ pestañas
# Los nombres son fijos (los contadores van en el encabezado, por CSS): si cambiara el nombre de una pestaña,
# Streamlit volvería a la primera después de cada decisión.
tab_agente, tab_pend, tab_tareas, tab_dup, tab_hist = st.tabs(
    [":material/smart_toy: Agente", ":material/pending_actions: Pendientes", ":material/task_alt: Tareas",
     ":material/content_copy: Revisar duplicados", ":material/history: Historial"])

with tab_agente:
    izquierda, derecha = st.columns([1.1, 1], gap="large", vertical_alignment="bottom")
    with izquierda:
        E.pintar(E.saludo("Hola, equipo de catálogo.", "¿Qué revisamos hoy?")
                 + E.cifra(res["pendientes"], "Alertas pendientes", "esperan que una persona decida")
                 + E.tramos([("pendientes", res["pendientes"], "ambar"),
                             ("rechazadas", res["alertas_rechazadas"], "coral"),
                             ("aprobadas", res["alertas_aprobadas"], "verde")]))
    with derecha:
        E.pintar(E.mosaico([
            E.tarjeta_tono("Tareas abiertas", res["tareas_abiertas"], "oliva", "tarea"),
            E.tarjeta_tono("Avisos retenidos", res_dup["retenidos"], "niebla", "copia"),
        ]))

    st.write("")
    with st.container(border=True, key="panel"):
        modo = st.segmented_control("Qué querés hacer", list(MODOS), format_func=MODOS.get, default="pregunta",
                                    required=True, key="modo")
        if modo == "pregunta":
            st.pills("Ejemplos", list(EJEMPLOS), key="ejemplo", on_change=usar_ejemplo)
            st.text_area("Tu pregunta o pedido", key="pregunta", height=90,
                         placeholder="Escribí una pregunta o pedí una revisión…")
            disparador = Disparador("pregunta", texto=st.session_state.pregunta.strip())
            entrada = disparador.texto
        elif modo == "cierre_mes":
            mes = st.selectbox("Mes que cierra", [f"2026-{m:02d}" for m in range(1, 8)], index=3,
                               format_func=lambda m: f"{MESES[int(m[-2:]) - 1].capitalize()} 2026")
            disparador = Disparador("cierre_mes", mes=mes)
            entrada = f"Cierre del mes {mes}"
        else:
            como = st.segmented_control("Cómo cargar los avisos", list(CARGAS), format_func=CARGAS.get,
                                        default="archivo", required=True, key="como_cargar")
            if como == "archivo":
                archivo = st.file_uploader("Archivo CSV", type=["csv", "txt"])
                texto = leer_archivo(archivo.getvalue()) if archivo else ""
                entrada = f"Avisos nuevos del archivo {archivo.name}" if archivo else ""
            else:
                texto = st.text_area("Texto del CSV", key="csv_pegado", height=200,
                                     placeholder=",".join(carga_csv.COLUMNAS))
                entrada = "Avisos nuevos pegados como CSV"
            with st.expander("Qué columnas lleva el CSV", icon=":material/table:"):
                st.markdown(f"La primera línea tiene los nombres de las columnas. Obligatorias: "
                            f"**{', '.join(carga_csv.OBLIGATORIAS)}**. Hasta {carga_csv.MAX_AVISOS} avisos por vez, "
                            "separados por comas o por punto y coma. Para que un aviso se compare, la zona "
                            "(provincia, localidad y barrio o coordenadas) tiene que escribirse como en el catálogo.")
                st.code(",".join(carga_csv.COLUMNAS), language=None, wrap_lines=True)
            st.caption("Se comparan con los avisos activos al 31/07/2026 y los posibles duplicados quedan retenidos. "
                       "No se escribe nada en los datos: se guarda aparte, en artifacts/e5/.")
            disparador = Disparador("avisos_csv", texto=texto.strip())

        sin_texto = disparador.tipo in ("pregunta", "avisos_csv") and not disparador.texto
        c_nota, c_boton = st.columns([2.2, 1], vertical_alignment="center")
        with c_nota:
            st.caption(f"Tokens del agente en esta sesión: {st.session_state.tokens:,}".replace(",", "."))
        with c_boton:
            ejecutar = st.button("Ejecutar", icon=":material/arrow_outward:", type="primary", width="stretch",
                                 disabled=sin_texto)

    with st.expander("Cómo decide qué hacer con cada inmobiliaria: matriz de criterios", icon=":material/rule:"):
        matriz = criterios.cargar()
        st.caption(matriz["estado"])
        columnas = ["Código", "Nivel", "Condición", "Acción", "Aprobación humana"]
        filas = lambda niveles: [[n["codigo"], n["nombre"], n["condicion"], TIPOS.get(n["accion"], "Ninguna"),
                                  "Sí" if n["requiere_aprobacion"] else "No"] for n in niveles]
        st.markdown("**Sanción** · solo cuentan las republicaciones")
        tabla(filas(matriz["niveles"]), columnas)
        st.caption(matriz["despues_de_aprobar"])
        st.markdown("**Calidad de datos** · solo cuentan las contradicciones")
        tabla(filas(matriz["calidad_de_datos"]["niveles"]), columnas)
        st.caption(matriz["calidad_de_datos"]["estado"] + " El nivel lo calcula el código; el agente lo cita y explica.")

    if ejecutar:
        ag = agente()
        motor = EnrutadorAutomatico(ag)
        ruta = elegir(disparador)
        usado, motivo = ruta.sistema, f"Lo resolvió {'el agente' if ruta.sistema == 'agente' else 'una regla fija'} porque {ruta.motivo}."
        modo_corrida = NOMBRES_SISTEMA[usado]
        with st.status("Trabajando…", expanded=True) as estado:
            def al_paso(paso: Paso) -> None:
                mostrar_paso(paso)
                estado.update(label=f"{paso.descripcion}…")
            r = motor.ejecutar(disparador, al_paso=al_paso)
            pasos_herr = [p for p in r.pasos if p.tipo == "herramienta"]
            if not r.pasos or not any(p.tipo == "decision" for p in r.pasos):
                for p in pasos_herr:  # las reglas no avisan paso a paso: se muestran al final
                    mostrar_paso(p)
            cache = all(p.desde_cache for p in r.pasos if p.tipo == "decision") and r.llamadas_modelo
            resumen = (f"{r.llamadas_modelo} llamadas al modelo · {r.tokens:,} tokens · {r.segundos} s"
                       + (" · desde la caché" if cache else "")).replace(",", ".")
            if "consultar_datos" in r.herramientas:
                resumen += " · la consulta SQL usa IA aparte, no contada"
            estado.update(label=f"Listo · {resumen}", state="error" if r.error else "complete", expanded=False)
        trazas.registrar(r, usado, motivo)
        st.session_state.tokens += 0 if cache else r.tokens
        st.session_state.corridas.append({"entrada": entrada, "modo": modo_corrida, "motivo": motivo,
                                          "pasos": r.pasos, "respuesta": r.respuesta, "acciones": r.acciones,
                                          "error": r.error, "resumen": resumen, "advertencia": r.advertencia})
        st.rerun()

    st.write("")
    if st.session_state.corridas:
        E.pintar('<div class="titulo-seccion">Resultados <small>· lo más nuevo arriba</small></div>')
        for indice in reversed(range(len(st.session_state.corridas))):
            mostrar_corrida(st.session_state.corridas[indice], indice)

with tab_pend:
    if pendientes.empty:
        E.pintar('<div class="vacio">No hay acciones esperando aprobación.</div>')
    for _, a in pendientes.iterrows():
        ev = json.loads(a["evidencia"]) if a["evidencia"] else {}
        with st.container(border=True, key=f"pendiente{a['id']}"):
            detalle = (f"Motivo: {E.esc(a['detalle'])}<br>Propuesta por: {E.esc(a['creada_por'])} · "
                       f"{E.esc(a['disparador'])} · {E.esc(a['fecha'].replace('T', ' '))}")
            E.pintar(E.fila_accion(a["titulo"], a["estado"], ESTADOS[a["estado"]],
                                   f"{TIPOS.get(a['tipo'])} #{a['id']}", a["tipo"] == "alerta_sancion", detalle))
            if ev:
                mostrar_evidencia(ev)
                st.caption(criterios.cargar()["despues_de_aprobar"])
                if ev.get("republicaciones"):
                    with st.expander("Ver las republicaciones (evidencia)", icon=":material/receipt_long:"):
                        tabla(ev["republicaciones"])
            comentario = st.text_input("Comentario (opcional)", key=f"com{a['id']}")
            b1, b2, _ = st.columns([1, 1, 3])
            if b1.button("Aprobar", key=f"ok{a['id']}", icon=":material/check:", type="primary", width="stretch"):
                acciones.resolver(a["id"], aprobar=True, comentario=comentario)
                st.toast(f"Alerta #{a['id']} aprobada: se notificó a la inmobiliaria y se abrió el plazo de descargo.")
                st.rerun()
            if b2.button("Rechazar", key=f"no{a['id']}", icon=":material/close:", width="stretch"):
                acciones.resolver(a["id"], aprobar=False, comentario=comentario)
                st.toast(f"Alerta #{a['id']} rechazada.")
                st.rerun()

with tab_tareas:
    registro = acciones.listar()
    tareas = registro[registro["tipo"].isin(acciones.TAREAS)]
    if tareas.empty:
        E.pintar('<div class="vacio">Todavía no hay tareas. Se crean con un <b>Cierre de mes</b>, un '
                 '<b>Ingreso de avisos</b> o cuando se lo pedís al agente.</div>')
    else:
        filtros = {"ejecutada": f"Abiertas ({res['tareas_abiertas']})",
                   "hecha": f"Hechas ({res['tareas'] - res['tareas_abiertas']})"}
        filtro = st.segmented_control("Mostrar", list(filtros), format_func=filtros.get, default="ejecutada",
                                      required=True, key="filtro_tareas")
        lista = tareas[tareas["estado"] == filtro].iloc[::-1]
        if lista.empty:
            E.pintar('<div class="vacio">'
                     + ("No quedan tareas abiertas." if filtro == "ejecutada"
                        else "Todavía no marcaste ninguna tarea como hecha.") + "</div>")
        for _, t in lista.iterrows():
            with st.container(border=True, key=f"tarea{t['id']}"):
                autor = "reglas fijas" if t["creada_por"] == "reglas" else t["creada_por"]
                detalle = (f"{E.esc(t['detalle'])}<br>Creada por: {E.esc(autor)} · {E.esc(t['disparador'])} · "
                           f"{E.esc(t['fecha'].replace('T', ' '))}")
                clase, texto = estado_visible(t["tipo"], t["estado"])
                E.pintar(E.fila_accion(t["titulo"], clase, texto, f"{TIPOS[t['tipo']]} #{t['id']}", False, detalle))
                with st.expander("Ver detalle", icon=":material/search:"):
                    mostrar_detalle_tarea(json.loads(t["evidencia"]) if t["evidencia"] else {})
                if t["estado"] == "ejecutada":
                    comentario = st.text_input("Comentario (opcional)", value=t["comentario"], key=f"comt{t['id']}")
                    if st.button("Marcar como hecha", key=f"hecha{t['id']}", icon=":material/check:", type="primary"):
                        acciones.marcar_tarea(t["id"], True, comentario=comentario)
                        st.toast(f"Tarea #{t['id']} marcada como hecha.")
                        st.rerun()
                else:
                    st.caption(f"Hecha por {t['resuelta_por']} · {t['fecha_resolucion'].replace('T', ' ')}"
                               + (f" · {t['comentario']}" if t["comentario"] else ""))
                    if st.button("Reabrir", key=f"reabrir{t['id']}", icon=":material/undo:"):
                        acciones.marcar_tarea(t["id"], False)
                        st.toast(f"Tarea #{t['id']} reabierta.")
                        st.rerun()

with tab_dup:
    E.pintar(E.saludo("Posibles duplicados.")
             + E.datos([("Lotes ingresados", res_dup["lotes"]), ("Pares por decidir", res_dup["pares_pendientes"]),
                        ("Avisos retenidos", res_dup["retenidos"]),
                        ("Duplicados confirmados", res_dup["duplicados_confirmados"]),
                        ("Pares distintos", res_dup["pares_distintos"])]))
    st.caption("Mismo inmueble: el aviso nuevo queda como duplicado del que ya está y no se publica (no se borra). "
               "Distintos: se publica y el par no se vuelve a proponer. No sé: sigue retenido. Toda decisión se puede "
               "deshacer y queda en artifacts/e5/decisiones_duplicados.csv; las de mismo y distintos sirven como "
               "etiquetas nuevas para reentrenar el modelo de E3.")
    cola = duplicados.cola(solo_pendientes=True)
    if cola.empty:
        E.pintar('<div class="vacio">No hay pares por decidir. Ingresá un lote en la pestaña Agente '
                 '(<b>Ingreso de avisos</b>).</div>')
    else:
        c_lote, c_cant = st.columns([1, 1])
        lotes = sorted(cola["fecha_lote"].unique(), reverse=True)
        lote = c_lote.selectbox("Lote", ["Todos"] + lotes)
        if lote != "Todos":
            cola = cola[cola["fecha_lote"] == lote]
        cuantos = c_cant.select_slider("Pares a mostrar", [5, 10, 20, 50], value=5)
        st.caption(f"{len(cola)} pares por decidir, de mayor a menor probabilidad.")
        fichas = fichas_de(cola, cuantos)
        for _, par in cola.head(cuantos).iterrows():
            with st.container(border=True, key=f"par{par['id_par'][:16]}"):
                zona = "retenido: no se publica todavía" if par["zona"] == "retener" else "publicado, con el par en revisión"
                if par["decision"] == "no_se":
                    zona += " · alguien marcó No sé"
                E.pintar(E.medidor(par["probabilidad"], f"probabilidad de que sean el mismo inmueble · {zona}",
                                   [(UMBRAL_REVISAR_DESPUES, "no unificar", "coral"),
                                    (UMBRAL_REVISAR_PRIMERO, "revisar después", "ambar"),
                                    (1.0, "retener", "verde")]))
                por_que = json.loads(par["motivos"]) if par["motivos"] else {}
                E.pintar(E.motivos(par["probabilidad"], motivos.para_mostrar(por_que)))
                izq, der = st.columns(2, gap="medium")
                with izq:
                    ficha_aviso(fichas[par["id_aviso_nuevo"]], f"Nuevo · lote {par['fecha_lote']}")
                with der:
                    ficha_aviso(fichas[par["id_aviso_catalogo"]], "Ya en el catálogo")
                clave = par["id_par"][:16]
                comentario = st.text_input("Comentario (opcional)", key=f"cdup{clave}")
                b1, b2, b3, _ = st.columns([1.2, 1, 1, 1.5])
                elegido = None
                if b1.button("Mismo inmueble", key=f"mis{clave}", icon=":material/check:", type="primary", width="stretch"):
                    elegido = "mismo"
                if b2.button("Distintos", key=f"dis{clave}", icon=":material/close:", width="stretch"):
                    elegido = "distintos"
                if b3.button("No sé", key=f"nos{clave}", icon=":material/help:", width="stretch"):
                    elegido = "no_se"
                if elegido:
                    duplicados.decidir(par["id_par"], elegido, comentario=comentario)
                    st.toast(f"Aviso {par['aviso_nuevo']}: {duplicados.DECISIONES[elegido]}.")
                    st.rerun()

    decididos = duplicados.cola()
    decididos = decididos[decididos["decision"].isin(["mismo", "distintos"])]
    if len(decididos):
        st.write("")
        E.pintar('<div class="titulo-seccion">Ya decididos <small>· se pueden deshacer</small></div>')
        tabla(decididos.assign(decision=decididos["decision"].map(duplicados.DECISIONES))
              [["fecha_lote", "aviso_nuevo", "aviso_catalogo", "probabilidad", "decision", "persona", "fecha_decision"]])
        c_sel, c_btn = st.columns([2, 1], vertical_alignment="bottom")
        opciones = {f"{r.aviso_nuevo} ↔ {r.aviso_catalogo} ({duplicados.DECISIONES[r.decision]})": r.id_par
                    for r in decididos.itertuples()}
        elegido = c_sel.selectbox("Deshacer una decisión", list(opciones))
        if c_btn.button("Deshacer", icon=":material/undo:", width="stretch"):
            duplicados.decidir(opciones[elegido], "deshacer")
            st.toast("Decisión deshecha: el par vuelve a estar por decidir.")
            st.rerun()

with tab_hist:
    historial = acciones.listar()
    if historial.empty:
        E.pintar('<div class="vacio">Todavía no hay acciones. Se guardan en artifacts/e5/acciones.csv.</div>')
    else:
        vista = historial.assign(
            tipo=historial["tipo"].map(TIPOS),
            estado=[estado_visible(t, e)[1] for t, e in zip(historial["tipo"], historial["estado"])],
            fecha=historial["fecha"].str.replace("T", " "))
        st.dataframe(vista[["id", "fecha", "tipo", "estado", "titulo", "disparador", "resuelta_por", "comentario"]]
                     .iloc[::-1], hide_index=True, width="stretch")
        st.download_button("Descargar el registro (CSV)", historial.to_csv(index=False).encode("utf-8"),
                           "acciones.csv", "text/csv", icon=":material/download:")
        st.caption("Las acciones son simuladas: solo se escriben en este archivo.")
    ejecuciones = trazas.listar()
    if ejecuciones:
        st.write("")
        E.pintar('<div class="titulo-seccion">Ejecuciones <small>· quién resolvió y por qué</small></div>')
        tabla([[t["fecha"].replace("T", " "), t["disparador"], NOMBRES_SISTEMA.get(t["sistema"], t["sistema"]),
                t["motivo"], " > ".join(t["herramientas"]) or "ninguna", t["tokens"], t["segundos"], t["error"]]
               for t in reversed(ejecuciones[-50:])],
              ["fecha", "disparador", "resolvió", "motivo", "herramientas", "tokens", "segundos", "error"])
        st.caption("El detalle de cada paso queda en artifacts/e5/trazas.jsonl.")
    registro_dup = duplicados.decisiones()
    if len(registro_dup):
        st.write("")
        E.pintar('<div class="titulo-seccion">Decisiones sobre duplicados <small>· solo se agregan, nunca se pisan</small></div>')
        tabla(registro_dup.assign(decision=registro_dup["decision"].map(duplicados.DECISIONES)).iloc[::-1]
              [["id", "fecha", "aviso_nuevo", "aviso_catalogo", "decision", "persona", "comentario"]])
        etiquetas = duplicados.etiquetas_nuevas()
        st.download_button(f"Descargar etiquetas nuevas para E3 ({len(etiquetas)})",
                           etiquetas.to_csv(index=False).encode("utf-8"), "etiquetas_revision.csv", "text/csv",
                           icon=":material/download:", disabled=etiquetas.empty)
    st.write("")
    with st.popover("Reiniciar la demo", icon=":material/restart_alt:"):
        st.markdown("Borra el registro de acciones, los lotes ingresados, la revisión de duplicados y los resultados "
                    "de esta sesión. Las ejecuciones se conservan.")
        if st.button("Borrar todo y empezar de cero", type="primary"):
            acciones.limpiar()
            duplicados.limpiar()
            st.session_state.corridas = []
            st.toast("Demo reiniciada.")
            st.rerun()

# ------------------------------------------------------------------ la página terminó de armarse
st.session_state.pagina_lista = True
carga_inicial.empty()
