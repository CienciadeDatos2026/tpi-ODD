"""Página del agente de catálogo (E5).

Correr desde la raíz del repo:
    streamlit run src/e5/app.py

Se elige qué hacer (una pregunta, el cierre de un mes o la llegada de avisos), se ve paso a paso qué herramienta
eligió el agente y por qué, y las acciones con consecuencias se aprueban o rechazan desde la pestaña de pendientes.
La apariencia está en `estilo.py` y en `.streamlit/config.toml`.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from src.e5 import acciones, estilo as E, trazas  # noqa: E402
from src.e5.agente import Disparador, Paso, armar_agente  # noqa: E402
from src.e5.enrutador import EnrutadorAutomatico, elegir  # noqa: E402
from src.e5.herramientas import PROPORCION_30D_FUERTE  # noqa: E402
from src.e5.modelo_pares import (UMBRAL_REVISAR_DESPUES, UMBRAL_REVISAR_PRIMERO, entrenar,  # noqa: E402
                                 ruta_modelo)
from src.e5.reglas import EnrutadorReglas  # noqa: E402

st.set_page_config(page_title="Agente de catálogo · Properati", page_icon=":material/apartment:", layout="wide")
E.aplicar()

ESTADOS = {"pendiente_aprobacion": "Pendiente", "aprobada": "Aprobada", "rechazada": "Rechazada",
           "ejecutada": "Ejecutada"}
TIPOS = {"alerta_sancion": "Alerta de posible sanción", "tarea_revision": "Tarea de revisión"}
EJEMPLOS = {  # etiqueta corta -> pregunta completa
    "Republicaciones del mes": "¿Qué inmobiliarias republicaron más de cinco avisos este mes?",
    "Riesgo alto": "¿Qué inmobiliarias llegaron a riesgo de sanción ALTO, en qué mes, y cuántas de sus republicaciones "
                   "de ese mes fueron dentro de los 30 días?",
    "Alertar a Godoy & Peralta": "Revisá si corresponde alertar a Godoy & Peralta por las republicaciones de marzo "
                                 "de 2026.",
    "Sancionar a Estudio Martínez": "¿Hay que sancionar a Estudio Martínez - Domínguez por lo que hizo en abril de 2026?",
    "Comparar dos avisos": "¿Los avisos 419433 y 419434 son la misma propiedad?",
    "Contradicciones por región": "¿Cuántas contradicciones de severidad alta hay por región?",
}
MODOS = {"pregunta": ":material/chat_bubble: Pregunta", "cierre_mes": ":material/calendar_month: Cierre de mes",
         "avisos_nuevos": ":material/inbox: Avisos nuevos"}
SISTEMAS = {"automatico": "Automático (recomendado)", "agente": "Siempre el agente", "reglas": "Siempre reglas fijas"}
NOMBRES_SISTEMA = {"agente": "Agente (decide un modelo de lenguaje)", "reglas": "Reglas fijas (decide el código)",
                   "automatico": "Automático"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio"]
ICONOS = {"consultar_datos": ":material/search:", "inmobiliarias_en_riesgo": ":material/monitoring:",
          "evidencia_inmobiliaria": ":material/receipt_long:", "comparar_avisos": ":material/compare_arrows:",
          "revisar_avisos_nuevos": ":material/inbox:", "crear_tarea_revision": ":material/task_alt:",
          "proponer_alerta_sancion": ":material/flag:"}
NOMBRES = {"consultar_datos": "Consultar datos (Text-to-SQL de E4)", "inmobiliarias_en_riesgo": "Inmobiliarias en riesgo",
           "evidencia_inmobiliaria": "Evidencia de la inmobiliaria", "comparar_avisos": "Comparar avisos (modelo de E3)",
           "revisar_avisos_nuevos": "Revisar avisos nuevos (modelo de E3)", "crear_tarea_revision": "Crear tarea de revisión",
           "proponer_alerta_sancion": "Proponer alerta de sanción"}
DESTACADOS = ("consultar_datos", "comparar_avisos")  # su resultado también se muestra debajo de la respuesta


@st.cache_resource(show_spinner="Cargando la base, el modelo de E3 y el asistente de E4…")
def agente():
    return armar_agente()


# ------------------------------------------------------------------ cómo se muestra cada paso
def tabla(filas, columnas=None) -> None:
    st.dataframe(pd.DataFrame(filas, columns=columnas), hide_index=True, width="stretch")


def mostrar_evidencia(r: dict) -> None:
    proporcion = r.get("proporcion_30d") or 0
    items = [("Republicaciones del mes", r.get("republicaciones_mes")),
             ("Dentro de 30 días", r.get("republicaciones_30d"))]
    if r.get("contradicciones_por_severidad") is not None:
        items.append(("Contradicciones", sum(r["contradicciones_por_severidad"].values())))
    items.append(("Evidencia", str(r.get("fuerza_evidencia", "")).replace("debil", "débil")))
    E.pintar(E.datos(items))
    E.pintar(E.medidor(proporcion, "de las republicaciones del mes, dentro de los 30 días",
                       [(PROPORCION_30D_FUERTE, f"menos de {PROPORCION_30D_FUERTE:.0%}", "coral"),
                        (1.0, f"{PROPORCION_30D_FUERTE:.0%} o más", "verde")]))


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
    elif paso.herramienta == "evidencia_inmobiliaria" and r.get("hay_datos"):
        st.markdown(f"**{r.get('razon_social', '')}** · {r.get('anio_mes', '')}")
        mostrar_evidencia(r)
        if r.get("republicaciones"):
            tabla(r["republicaciones"])
    elif paso.herramienta == "revisar_avisos_nuevos" and "pares_puntuados" in r:
        E.pintar(E.datos([("Pares candidatos del día", r["pares_candidatos_del_dia"]),
                          ("Pares puntuados", r["pares_puntuados"]), ("Revisar primero", r["revisar_primero"]),
                          ("Revisar después", r["revisar_despues"])]))
        if r.get("ejemplos_revisar_primero"):
            tabla(r["ejemplos_revisar_primero"])
    elif "id_accion" in r:
        E.pintar(E.insignia(ESTADOS.get(r["estado"], r["estado"]), r["estado"]) + f"Acción #{E.esc(r['id_accion'])}")
    else:
        st.json(r, expanded=False)


def mostrar_destacado(paso: Paso) -> None:
    r = paso.resultado or {}
    if paso.herramienta == "consultar_datos" and r.get("columnas"):
        tabla(r["filas"], r["columnas"])
        if r.get("truncado"):
            st.caption(f"Se muestran las primeras 10 de {r.get('n_filas')} filas.")
    elif paso.herramienta == "comparar_avisos" and "probabilidad_misma_propiedad" in r:
        mostrar_comparacion(r)


def mostrar_paso(paso: Paso) -> None:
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
        E.pintar(E.fila_accion(a["titulo"], a["estado"], ESTADOS.get(a["estado"], a["estado"]),
                               f"{TIPOS.get(a['tipo'], a['tipo'])} #{a['id']}", a["tipo"] == "alerta_sancion"))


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


def usar_ejemplo() -> None:
    elegido = st.session_state.get("ejemplo")
    if elegido:
        st.session_state.pregunta = EJEMPLOS[elegido]


# ------------------------------------------------------------------ encabezado
E.pintar(E.marca("Properati · Catálogo", "Entrega 5 · Agentes · Equipo ODD"))

# ------------------------------------------------------------------ modelo de E3 entrenado
if not ruta_modelo().exists():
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

# ------------------------------------------------------------------ pestañas
res = acciones.resumen()
pendientes = acciones.pendientes()
tab_agente, tab_pend, tab_hist, tab_eval = st.tabs(
    [":material/smart_toy: Agente", f":material/pending_actions: Pendientes ({len(pendientes)})",
     ":material/history: Historial", ":material/analytics: Evaluación"])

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
            E.tarjeta_tono("Tareas de revisión", res["tareas"], "Internas: no afectan a terceros", "oliva", "tarea"),
            E.tarjeta_tono("Alertas aprobadas", res["alertas_aprobadas"], "Solo las aprueba una persona",
                           "terracota", "alerta"),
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
            dia = st.date_input("Día de publicación", value=date(2026, 7, 31), min_value=date(2026, 1, 1),
                                max_value=date(2026, 8, 31), format="DD/MM/YYYY")
            disparador = Disparador("avisos_nuevos", fecha=dia.isoformat())
            entrada = f"Llegaron los avisos del {dia.strftime('%d/%m/%Y')}"

        c_ruta, c_comparar, c_boton = st.columns([2.2, 1, 1], vertical_alignment="center")
        with c_comparar:
            with st.popover("Comparar", icon=":material/tune:", width="stretch"):
                sistema = st.radio("Quién resuelve", list(SISTEMAS), format_func=SISTEMAS.get, key="sistema",
                                   help="Automático elige solo. Las otras dos fuerzan un camino para compararlos.")
        sin_texto = disparador.tipo == "pregunta" and not disparador.texto
        if sistema == "automatico":
            ruta = elegir(disparador)
            usado, motivo = ruta.sistema, f"El sistema eligió este camino porque {ruta.motivo}."
        else:
            usado, motivo = sistema, "Camino elegido a mano para comparar."
        with c_ruta:
            if sin_texto:
                st.caption("Escribí un pedido y el sistema elige cómo resolverlo.")
            else:
                E.pintar(E.insignia(NOMBRES_SISTEMA[usado], "oscura" if usado == "agente" else "")
                         + f'<div class="meta" style="margin-top:6px">{E.esc(motivo)}</div>')
        with c_boton:
            ejecutar = st.button("Ejecutar", icon=":material/arrow_outward:", type="primary", width="stretch",
                                 disabled=sin_texto)
        st.caption(f"Tokens del agente en esta sesión: {st.session_state.tokens:,}".replace(",", "."))

    if ejecutar:
        ag = agente()
        motor = {"automatico": EnrutadorAutomatico(ag), "agente": ag, "reglas": EnrutadorReglas(ag.ctx)}[sistema]
        modo_corrida = NOMBRES_SISTEMA[usado]
        if sistema == "automatico":
            modo_corrida = f"Automático → {modo_corrida}"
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
                                          "error": r.error, "resumen": resumen})
        st.rerun()

    st.write("")
    if st.session_state.corridas:
        E.pintar('<div class="titulo-seccion">Resultados <small>· lo más nuevo arriba</small></div>')
        for indice in reversed(range(len(st.session_state.corridas))):
            mostrar_corrida(st.session_state.corridas[indice], indice)
    else:
        E.pintar('<div class="vacio">Elegí qué querés hacer y tocá <b>Ejecutar</b>. '
                 'Los resultados aparecen acá.</div>')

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
                if ev.get("republicaciones"):
                    with st.expander("Ver las republicaciones (evidencia)", icon=":material/receipt_long:"):
                        tabla(ev["republicaciones"])
            comentario = st.text_input("Comentario (opcional)", key=f"com{a['id']}")
            b1, b2, _ = st.columns([1, 1, 3])
            if b1.button("Aprobar", key=f"ok{a['id']}", icon=":material/check:", type="primary", width="stretch"):
                acciones.resolver(a["id"], aprobar=True, comentario=comentario)
                st.toast(f"Alerta #{a['id']} aprobada.")
                st.rerun()
            if b2.button("Rechazar", key=f"no{a['id']}", icon=":material/close:", width="stretch"):
                acciones.resolver(a["id"], aprobar=False, comentario=comentario)
                st.toast(f"Alerta #{a['id']} rechazada.")
                st.rerun()

with tab_hist:
    historial = acciones.listar()
    if historial.empty:
        E.pintar('<div class="vacio">Todavía no hay acciones. Se guardan en artifacts/e5/acciones.csv.</div>')
    else:
        vista = historial.assign(tipo=historial["tipo"].map(TIPOS), estado=historial["estado"].map(ESTADOS),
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
    st.write("")
    with st.popover("Reiniciar la demo", icon=":material/restart_alt:"):
        st.markdown("Borra el registro de acciones y los resultados de esta sesión. Las ejecuciones se conservan.")
        if st.button("Borrar todas las acciones", type="primary"):
            acciones.limpiar()
            st.session_state.corridas = []
            st.toast("Registro de acciones vacío.")
            st.rerun()

with tab_eval:
    carpetas = [RAIZ / "docs" / "E5-agentes" / "resultados", RAIZ / "artifacts" / "e5" / "evaluacion"]
    resumenes = sorted((f for c in carpetas if c.exists() for f in c.glob("resumen_*.json")), key=lambda f: f.name)
    if not resumenes:
        st.info("Todavía no se corrió la evaluación: `python -m src.e5.evaluar --copiar`.")
    else:
        d = json.loads(resumenes[-1].read_text(encoding="utf-8"))
        sistemas = {s: v for s, v in d.items() if isinstance(v, dict)}
        E.pintar(E.saludo("Agente contra reglas fijas.",
                          f"{d['casos']} casos · {d['fecha'].replace('T', ' ')}"))
        st.write("")
        tonos = {"agente": ("oliva", "robot"), "reglas": ("niebla", "reglas"), "automatico": ("terracota", "robot")}
        E.pintar(E.mosaico(
            E.tarjeta_tono(NOMBRES_SISTEMA.get(s, s), f"{v['correctos']}/{v['casos']}",
                           f"casos correctos · {v['tokens']:,} tokens".replace(",", "."),
                           *tonos.get(s, ("niebla", "reglas")))
            for s, v in sistemas.items()))
        filas = {s: {"Correctos": f"{v['correctos']}/{v['casos']}", "Herramienta correcta": v["herramienta_ok"],
                     "Acciones correctas": v["acciones_ok"], "Alertas indebidas": v["alertas_indebidas"],
                     "Llamadas al modelo": v["llamadas_modelo"], "Tokens": v["tokens"], "Segundos": v["segundos"]}
                 for s, v in sistemas.items()}
        st.table(pd.DataFrame(filas).astype(str))
        st.markdown("**Por tipo de caso**")
        st.table(pd.DataFrame({s: v["por_categoria"] for s, v in sistemas.items()}))
        st.caption("Ante los eventos (cierre de mes, avisos nuevos) las reglas aciertan igual y sin tokens: ahí no hace "
                   "falta un agente. El agente suma en los pedidos escritos libremente.")
