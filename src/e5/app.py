"""Página del agente de catálogo (E5).

Correr desde la raíz del repo:
    streamlit run src/e5/app.py

Se elige qué hacer (una pregunta, el cierre de un mes o la llegada de avisos), se ve paso a paso qué herramienta
eligió el agente y por qué, y las acciones con consecuencias se aprueban o rechazan desde la pestaña de pendientes.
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

from src.e5 import acciones  # noqa: E402
from src.e5.agente import Disparador, Paso, armar_agente  # noqa: E402
from src.e5.reglas import EnrutadorReglas  # noqa: E402

st.set_page_config(page_title="Agente de catálogo · Properati", page_icon="🏠", layout="wide")

# ------------------------------------------------------------------ estilo
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stButton button { font-family: 'Inter', sans-serif; }
.block-container { padding-top: 1.6rem; }
.encabezado { background: linear-gradient(120deg, #17223A 0%, #1E2D4F 60%, #2A2A1A 100%);
  border: 1px solid #2B3A5C; border-radius: 16px; padding: 18px 24px; margin-bottom: 14px; }
.encabezado h1 { margin: 0; font-size: 1.7rem; font-weight: 700; color: #F4F6FB; }
.encabezado p { margin: 4px 0 0 0; color: #AEB8CF; font-size: .95rem; }
.etiqueta-bloque { color: #4FC3F7; font-size: .72rem; letter-spacing: .14em; font-weight: 700; text-transform: uppercase; }
.tarjeta { background: #17223A; border: 1px solid #2B3A5C; border-radius: 14px; padding: 14px 18px; margin-bottom: 10px; }
.tarjeta h4 { margin: 0 0 6px 0; font-size: 1rem; color: #F4F6FB; }
.tarjeta .sub { color: #AEB8CF; font-size: .85rem; }
.insignia { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .75rem; font-weight: 600; margin-right: 6px; }
.pendiente_aprobacion { background: #4A3B0B; color: #F5B301; border: 1px solid #F5B301; }
.aprobada, .ejecutada { background: #0F3B2A; color: #4ADE80; border: 1px solid #22C55E; }
.rechazada { background: #3F1518; color: #F87171; border: 1px solid #EF4444; }
.herramienta { background: #102B3F; color: #4FC3F7; border: 1px solid #2B7DB5; }
.modelo { background: #2A1F45; color: #C4B5FD; border: 1px solid #7C3AED; }
div[data-testid="stMetric"] { background: #17223A; border: 1px solid #2B3A5C; border-radius: 14px; padding: 10px 16px; }
</style>
""", unsafe_allow_html=True)

ESTADOS = {"pendiente_aprobacion": "⏳ Pendiente", "aprobada": "✅ Aprobada", "rechazada": "⛔ Rechazada",
           "ejecutada": "✅ Ejecutada"}
TIPOS = {"alerta_sancion": "🚨 Alerta de posible sanción", "tarea_revision": "📝 Tarea de revisión"}
EJEMPLOS = [
    "¿Qué inmobiliarias republicaron más de cinco avisos este mes?",
    "¿Qué inmobiliarias llegaron a riesgo de sanción ALTO, en qué mes, y cuántas de sus republicaciones de ese mes fueron dentro de los 30 días?",
    "Revisá si corresponde alertar a Godoy & Peralta por las republicaciones de marzo de 2026.",
    "¿Hay que sancionar a Estudio Martínez - Domínguez por lo que hizo en abril de 2026?",
    "¿Los avisos 419433 y 419434 son la misma propiedad?",
    "¿Cuántas contradicciones de severidad alta hay por región?",
]
ICONOS = {"consultar_datos": "🔎", "inmobiliarias_en_riesgo": "📈", "evidencia_inmobiliaria": "🧾",
          "comparar_avisos": "🧠", "revisar_avisos_nuevos": "🧠", "crear_tarea_revision": "📝",
          "proponer_alerta_sancion": "🚨"}
NOMBRES = {"consultar_datos": "Consultar datos (Text-to-SQL de E4)", "inmobiliarias_en_riesgo": "Inmobiliarias en riesgo",
           "evidencia_inmobiliaria": "Evidencia de la inmobiliaria", "comparar_avisos": "Comparar avisos (modelo de E3)",
           "revisar_avisos_nuevos": "Revisar avisos nuevos (modelo de E3)", "crear_tarea_revision": "Crear tarea de revisión",
           "proponer_alerta_sancion": "Proponer alerta de sanción"}


@st.cache_resource(show_spinner="Cargando la base, el modelo de E3 y el asistente de E4…")
def agente():
    return armar_agente()


def insignia(texto: str, clase: str) -> str:
    return f'<span class="insignia {clase}">{texto}</span>'


# ------------------------------------------------------------------ cómo se muestra cada paso
def mostrar_resultado_herramienta(paso: Paso) -> None:
    r = paso.resultado or {}
    if paso.herramienta == "consultar_datos" and r.get("columnas"):
        st.code(r.get("sql", ""), language="sql")
        st.dataframe(pd.DataFrame(r["filas"], columns=r["columnas"]), hide_index=True, width="stretch")
        if r.get("truncado"):
            st.caption(f"Se muestran las primeras 10 de {r.get('n_filas')} filas.")
    elif paso.herramienta == "comparar_avisos" and "probabilidad_misma_propiedad" in r:
        p = r["probabilidad_misma_propiedad"]
        st.progress(min(max(p, 0.0), 1.0), text=f"Probabilidad de que sean la misma propiedad: {p:.0%} · zona: {r['zona']}")
    elif paso.herramienta == "inmobiliarias_en_riesgo" and r.get("riesgo_alto") is not None:
        if r["riesgo_alto"]:
            st.dataframe(pd.DataFrame(r["riesgo_alto"]), hide_index=True, width="stretch")
        else:
            st.caption(f"Ninguna inmobiliaria con riesgo ALTO en {r.get('anio_mes')}.")
    elif paso.herramienta == "evidencia_inmobiliaria" and r.get("hay_datos"):
        c1, c2, c3 = st.columns(3)
        c1.metric("Republicaciones del mes", r["republicaciones_mes"])
        c2.metric("Dentro de 30 días", f"{r['republicaciones_30d']} ({r['proporcion_30d']:.0%})")
        c3.metric("Evidencia", r["fuerza_evidencia"].replace("debil", "débil"))
        if r.get("republicaciones"):
            st.dataframe(pd.DataFrame(r["republicaciones"]), hide_index=True, width="stretch")
    else:
        st.json(r, expanded=False)


def mostrar_paso(paso: Paso) -> None:
    if paso.tipo == "decision":
        origen = "caché" if paso.desde_cache else f"{paso.segundos} s"
        st.markdown(f"{insignia('modelo', 'modelo')} **{paso.descripcion}** "
                    f"<span style='color:#7F8AA3;font-size:.8rem'>· {paso.proveedor} · {paso.tokens} tokens · {origen}</span>",
                    unsafe_allow_html=True)
    else:
        nombre = NOMBRES.get(paso.herramienta, paso.herramienta)
        with st.expander(f"{ICONOS.get(paso.herramienta, '🔧')} {nombre}", expanded=paso.herramienta != "consultar_datos"):
            if paso.argumentos:
                st.caption("Con: " + ", ".join(f"{k} = {v}" for k, v in paso.argumentos.items()))
            mostrar_resultado_herramienta(paso)


def mostrar_acciones(lista) -> None:
    for a in lista:
        st.markdown(f'<div class="tarjeta"><h4>{TIPOS.get(a["tipo"], a["tipo"])} #{a["id"]}</h4>'
                    f'{insignia(ESTADOS.get(a["estado"], a["estado"]), a["estado"])}'
                    f'<div class="sub" style="margin-top:6px">{a["titulo"]}</div></div>', unsafe_allow_html=True)


def mostrar_corrida(corrida: dict) -> None:
    with st.chat_message("user", avatar="🧑‍💼"):
        st.markdown(f"**{corrida['entrada']}**  \n<span style='color:#7F8AA3;font-size:.8rem'>{corrida['modo']}</span>",
                    unsafe_allow_html=True)
    with st.chat_message("assistant", avatar="🤖"):
        with st.expander(f"Cómo lo resolvió · {corrida['resumen']}", expanded=False):
            for paso in corrida["pasos"]:
                mostrar_paso(paso)
        if corrida["error"]:
            st.error(corrida["error"])
        st.markdown(corrida["respuesta"] or "_Sin respuesta._")
        datos = [p for p in corrida["pasos"] if p.herramienta == "consultar_datos" and (p.resultado or {}).get("columnas")]
        if datos:
            mostrar_resultado_herramienta(datos[-1])
        if corrida["acciones"]:
            mostrar_acciones(corrida["acciones"])


# ------------------------------------------------------------------ modelo de E3 entrenado
from src.e5.modelo_pares import entrenar, ruta_modelo  # noqa: E402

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
st.session_state.setdefault("pregunta", EJEMPLOS[0])

# ------------------------------------------------------------------ encabezado y métricas
st.markdown('<div class="encabezado"><div class="etiqueta-bloque">Entrega 5 · Agentes</div>'
            '<h1>🏠 Agente de catálogo · Properati</h1>'
            '<p>Ante una pregunta o un evento, decide qué herramienta usar: el asistente Text-to-SQL (E4) o el modelo '
            'de duplicados (E3). Las acciones con consecuencias esperan la aprobación de una persona.</p></div>',
            unsafe_allow_html=True)

res = acciones.resumen()
m1, m2, m3, m4 = st.columns(4)
m1.metric("⏳ Pendientes de aprobación", res["pendientes"])
m2.metric("✅ Alertas aprobadas", res["alertas_aprobadas"])
m3.metric("📝 Tareas creadas", res["tareas"])
m4.metric("🔢 Tokens en esta sesión", f"{st.session_state.tokens:,}".replace(",", "."))

# ------------------------------------------------------------------ panel lateral: qué hacer
with st.sidebar:
    st.markdown("### ¿Qué querés hacer?")
    modo = st.radio("Disparador", ["💬 Hacer una pregunta", "📅 Simular el cierre de un mes", "📥 Simular la llegada de avisos"],
                    label_visibility="collapsed")
    if modo.startswith("💬"):
        st.text_area("Tu pregunta o pedido", key="pregunta", height=110)
        st.caption("Ejemplos:")
        for i, ejemplo in enumerate(EJEMPLOS):
            st.button(ejemplo, key=f"ej{i}", width="stretch", on_click=st.session_state.__setitem__,
                      args=("pregunta", ejemplo))
        disparador = Disparador("pregunta", texto=st.session_state.pregunta.strip())
        entrada = disparador.texto
    elif modo.startswith("📅"):
        mes = st.selectbox("Mes que cierra", [f"2026-{m:02d}" for m in range(1, 8)], index=3)
        disparador = Disparador("cierre_mes", mes=mes)
        entrada = f"Cierre del mes {mes}"
    else:
        dia = st.date_input("Día de publicación", value=date(2026, 7, 31), min_value=date(2026, 1, 1),
                            max_value=date(2026, 8, 31), format="DD/MM/YYYY")
        disparador = Disparador("avisos_nuevos", fecha=dia.isoformat())
        entrada = f"Llegaron los avisos del {dia.strftime('%d/%m/%Y')}"

    st.markdown("---")
    sistema = st.radio("Resolver con", ["🤖 Agente (decide un modelo de lenguaje)", "📐 Reglas fijas (sin IA)"],
                       help="Las reglas fijas son la alternativa sin agente: sirven para comparar.")
    ejecutar = st.button("Ejecutar ▶", type="primary", width="stretch",
                         disabled=disparador.tipo == "pregunta" and not disparador.texto)
    st.markdown("---")
    with st.expander("⚙️ Demo"):
        if st.button("Borrar todas las acciones", width="stretch"):
            acciones.limpiar()
            st.session_state.corridas = []
            st.toast("Registro de acciones vacío.")
            st.rerun()

# ------------------------------------------------------------------ pestañas
pendientes = acciones.pendientes()
tab_agente, tab_pend, tab_hist, tab_eval = st.tabs(
    ["🤖 Agente", f"⏳ Pendientes ({len(pendientes)})", "📋 Historial de acciones", "📊 Evaluación"])

with tab_agente:
    for corrida in st.session_state.corridas:
        mostrar_corrida(corrida)

    if ejecutar:
        ag = agente()
        motor = ag if sistema.startswith("🤖") else EnrutadorReglas(ag.ctx)
        with st.chat_message("user", avatar="🧑‍💼"):
            st.markdown(f"**{entrada}**")
        with st.chat_message("assistant", avatar="🤖"):
            with st.status("El agente está trabajando…", expanded=True) as estado:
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
                estado.update(label=f"Listo · {resumen}", state="error" if r.error else "complete", expanded=False)
        st.session_state.tokens += 0 if cache else r.tokens
        st.session_state.corridas.append({"entrada": entrada, "modo": sistema, "pasos": r.pasos, "respuesta": r.respuesta,
                                          "acciones": r.acciones, "error": r.error, "resumen": resumen})
        st.rerun()

    if not st.session_state.corridas:
        st.info("Elegí en el panel de la izquierda qué querés hacer y tocá **Ejecutar**.")

with tab_pend:
    if pendientes.empty:
        st.success("No hay acciones esperando aprobación.")
    for _, a in pendientes.iterrows():
        ev = json.loads(a["evidencia"]) if a["evidencia"] else {}
        st.markdown(f'<div class="tarjeta"><h4>{TIPOS.get(a["tipo"])} #{a["id"]}</h4>'
                    f'{insignia(ESTADOS[a["estado"]], a["estado"])}'
                    f'<div class="sub" style="margin-top:6px"><b>{a["titulo"]}</b><br>Motivo: {a["detalle"]}<br>'
                    f'Propuesta por: {a["creada_por"]} · {a["disparador"]} · {a["fecha"].replace("T", " ")}</div></div>',
                    unsafe_allow_html=True)
        if ev:
            c1, c2, c3 = st.columns(3)
            c1.metric("Republicaciones del mes", ev.get("republicaciones_mes"))
            c2.metric("Dentro de 30 días", f"{ev.get('republicaciones_30d')} ({ev.get('proporcion_30d', 0):.0%})")
            c3.metric("Contradicciones", sum((ev.get("contradicciones_por_severidad") or {}).values()))
            if ev.get("republicaciones"):
                with st.expander("Ver las republicaciones (evidencia)"):
                    st.dataframe(pd.DataFrame(ev["republicaciones"]), hide_index=True, width="stretch")
        comentario = st.text_input("Comentario (opcional)", key=f"com{a['id']}")
        b1, b2, _ = st.columns([1, 1, 4])
        if b1.button("✅ Aprobar", key=f"ok{a['id']}", type="primary", width="stretch"):
            acciones.resolver(a["id"], aprobar=True, comentario=comentario)
            st.toast(f"Alerta #{a['id']} aprobada.")
            st.rerun()
        if b2.button("⛔ Rechazar", key=f"no{a['id']}", width="stretch"):
            acciones.resolver(a["id"], aprobar=False, comentario=comentario)
            st.toast(f"Alerta #{a['id']} rechazada.")
            st.rerun()
        st.markdown("")

with tab_hist:
    historial = acciones.listar()
    if historial.empty:
        st.info("Todavía no hay acciones. Se guardan en `artifacts/e5/acciones.csv`.")
    else:
        vista = historial.assign(tipo=historial["tipo"].map(TIPOS), estado=historial["estado"].map(ESTADOS),
                                 fecha=historial["fecha"].str.replace("T", " "))
        st.dataframe(vista[["id", "fecha", "tipo", "estado", "titulo", "disparador", "resuelta_por", "comentario"]]
                     .iloc[::-1], hide_index=True, width="stretch")
        st.download_button("⬇️ Descargar el registro (CSV)", historial.to_csv(index=False).encode("utf-8"),
                           "acciones.csv", "text/csv")
        st.caption("Las acciones son simuladas: solo se escriben en este archivo.")

with tab_eval:
    carpetas = [RAIZ / "docs" / "E5-agentes" / "resultados", RAIZ / "artifacts" / "e5" / "evaluacion"]
    resumenes = sorted((f for c in carpetas if c.exists() for f in c.glob("resumen_*.json")), key=lambda f: f.name)
    if not resumenes:
        st.info("Todavía no se corrió la evaluación: `python -m src.e5.evaluar --copiar`.")
    else:
        d = json.loads(resumenes[-1].read_text(encoding="utf-8"))
        st.markdown(f"**Agente contra reglas fijas** sobre {d['casos']} casos · {d['fecha'].replace('T', ' ')}")
        filas = {s: {"Correctos": f"{v['correctos']}/{v['casos']}", "Herramienta correcta": v["herramienta_ok"],
                     "Acciones correctas": v["acciones_ok"], "Alertas indebidas": v["alertas_indebidas"],
                     "Llamadas al modelo": v["llamadas_modelo"], "Tokens": v["tokens"], "Segundos": v["segundos"]}
                 for s, v in d.items() if isinstance(v, dict)}
        st.dataframe(pd.DataFrame(filas).astype(str), width="stretch")
        st.markdown("**Por tipo de caso**")
        st.dataframe(pd.DataFrame({s: v["por_categoria"] for s, v in d.items() if isinstance(v, dict)}),
                     width="stretch")
        st.caption("Ante los eventos (cierre de mes, avisos nuevos) las reglas aciertan igual y sin tokens: ahí no hace "
                   "falta un agente. El agente suma en los pedidos escritos libremente.")
