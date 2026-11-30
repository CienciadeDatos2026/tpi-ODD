"""Apariencia de la página del agente: hoja de estilos y piezas HTML (sin lógica del negocio).

El tema base (colores, radios y tipografía) está en `.streamlit/config.toml`. Acá va lo que el tema no cubre.
Todo texto que venga de los datos o del modelo pasa por `esc` antes de entrar al HTML.
"""
from __future__ import annotations

import html
from typing import Any, Dict, Iterable, Tuple

import streamlit as st

CSS = """
<style>
:root { --tinta:#151515; --gris:#7c7c76; --gris-claro:#a9a9a3; --borde:#e4e4df; --fondo:#f3f3f1;
  --ambar:#e9a13b; --coral:#d9695a; --verde:#7fa636; }

[data-testid="stApp"] { background: radial-gradient(1100px 560px at 82% -8%, #ffffff 0%, rgba(255,255,255,0) 62%), var(--fondo); }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; padding: 2.4rem 2rem 4rem; }

/* indicador de carga: visible mientras la página está ejecutando algo (marca `data-test-script-state` que pone
   Streamlit); aparece con una demora para no parpadear en lo instantáneo */
@keyframes girar { to { transform:rotate(360deg); } }
@keyframes aparecer { to { opacity:1; } }
[data-testid="stApp"]:is([data-test-script-state="running"], [data-test-script-state="rerunRequested"])::after {
  content:"Cargando…"; position:fixed; bottom:28px; left:calc(50% - 85px); width:170px; box-sizing:border-box;
  padding:13px 0 13px 26px; text-align:center; font-size:.9rem; font-weight:600; line-height:1.4; color:#fff;
  background:var(--tinta); border-radius:999px; box-shadow:0 14px 30px -10px rgba(20,20,20,.55);
  z-index:1000000; pointer-events:none; opacity:0; animation:aparecer .2s ease .7s forwards; }
[data-testid="stApp"]:is([data-test-script-state="running"], [data-test-script-state="rerunRequested"])::before {
  content:""; position:fixed; bottom:42px; left:calc(50% - 56px); width:18px; height:18px; box-sizing:border-box;
  border-radius:50%; border:2px solid rgba(255,255,255,.3); border-top-color:#fff; z-index:1000001;
  pointer-events:none; opacity:0; animation:aparecer .2s ease .7s forwards, girar .8s linear infinite; }
/* con la pantalla de carga inicial a la vista alcanza con su animación */
[data-testid="stApp"]:has(.pantalla-carga)::before, [data-testid="stApp"]:has(.pantalla-carga)::after { content:none; }

/* marca */
.marca { display:flex; align-items:center; gap:12px; margin-bottom:6px; }
.marca .logo { width:40px; height:40px; border-radius:50%; background:var(--tinta); color:#fff; display:grid; place-items:center; }
.marca b { font-weight:700; letter-spacing:-.01em; display:block; line-height:1.2; }
.marca span { color:var(--gris); font-size:.8rem; display:block; line-height:1.2; }

/* navegación en píldoras */
[data-testid="stTabs"] [role="tablist"] { gap:8px; flex-wrap:wrap; justify-content:center; border:0; box-shadow:none;
  padding-bottom:6px; margin-bottom:18px; }
[data-testid="stTabs"] [role="tab"] { height:44px; padding:0 22px; border:1px solid var(--borde); border-radius:999px;
  background:rgba(255,255,255,.65); color:var(--tinta); transition:background .15s, border-color .15s; }
[data-testid="stTabs"] [role="tab"]:hover { border-color:var(--tinta); color:var(--tinta); }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background:var(--tinta); border-color:var(--tinta); color:#fff; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] * { color:#fff; }
[data-testid="stTabs"] [data-baseweb="tab-highlight"], [data-testid="stTabs"] [data-baseweb="tab-border"],
[data-testid="stTabs"] [role="tablist"]::after, [data-testid="stTabs"] .react-aria-SelectionIndicator { display:none; }
/* pantalla ancha: las píldoras suben a la fila de la marca (centro con centro), alineadas a la derecha */
@media (min-width:1100px) { [data-testid="stTabs"] { margin-top:-48px; }
  [data-testid="stTabs"] [role="tablist"] { justify-content:flex-end; } }

/* saludo y cifra grande */
[data-testid="stHorizontalBlock"]:has(.saludo) { margin:36px 0 28px; }
.saludo div { font-size:clamp(1.8rem, 3.2vw, 2.7rem); line-height:1.14; letter-spacing:-.025em; }
.saludo .uno { font-weight:600; color:var(--tinta); }
.saludo .dos { font-weight:300; color:var(--gris); }
.cifra { display:flex; align-items:flex-end; gap:16px; margin-top:22px; }
.cifra .numero { font-size:5.4rem; font-weight:300; line-height:.86; letter-spacing:-.05em; color:var(--tinta); }
.cifra b { display:block; font-weight:600; font-size:.95rem; }
.cifra span.det { display:block; color:var(--gris); font-size:.82rem; }

/* barra por tramos */
.tramos { display:flex; gap:10px; margin-top:20px; }
.tramo { flex:1; border-radius:16px; padding:10px 14px; font-size:.78rem; color:var(--gris); min-width:0; }
.tramo strong { display:block; color:var(--tinta); font-size:1.25rem; font-weight:500; }
.tramo.ambar { background:linear-gradient(180deg,#fdf0da,#fbf6ea); }
.tramo.coral { background:linear-gradient(180deg,#fbe2dd,#faefec); }
.tramo.verde { background:linear-gradient(180deg,#e6f2d6,#f1f6e8); }

/* tarjetas de color */
.mosaico { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; margin-bottom:8px;
  container-type:inline-size; }
.tono { border-radius:32px; padding:22px 22px 18px; min-height:236px; display:flex; flex-direction:column;
  justify-content:space-between; color:#fff; box-shadow:0 18px 36px -22px rgba(30,30,20,.55); }
.tono.oliva { background:radial-gradient(circle at 12% 96%, #c9da62 0, rgba(201,218,98,0) 58%),
  radial-gradient(circle at 92% 6%, #8d9c3c 0, rgba(141,156,60,0) 55%), linear-gradient(160deg,#262f10,#5d6d22); }
.tono.niebla { background:radial-gradient(circle at 85% 12%, #f4e3d3 0, rgba(244,227,211,0) 60%),
  radial-gradient(circle at 10% 90%, #e3ecd2 0, rgba(227,236,210,0) 55%), #fff; color:var(--tinta); }
.tono .cabeza { display:flex; align-items:center; gap:12px; font-weight:500; line-height:1.2; }
.tono .aro { width:42px; height:42px; flex:none; border-radius:50%; border:1px solid currentColor; display:grid; place-items:center; }
.tono .valor { font-size:3.4rem; font-weight:300; line-height:1; letter-spacing:-.04em; }
.tono .trama { height:18px; margin:10px 0 8px; opacity:.45;
  background-image:radial-gradient(currentColor 1.1px, transparent 1.4px); background-size:9px 9px; }
/* tarjetas angostas: el ícono pasa arriba del título; en celular se apilan */
@container (max-width:400px) { .tono { padding:20px 18px 16px; }
  .tono .cabeza { flex-direction:column; align-items:flex-start; } }
@container (max-width:280px) { .tono { padding:18px 12px 14px; border-radius:24px; }
  .tono .cabeza { font-size:.82rem; } }
@media (max-width:640px) { .mosaico { grid-template-columns:1fr; } }

/* paneles blancos */
.st-key-panel, [class*="st-key-corrida"], [class*="st-key-pendiente"], [class*="st-key-tarea"] { background:#fff;
  border-radius:30px !important;
  border-color:transparent !important; padding:22px 26px !important; box-shadow:0 18px 40px -30px rgba(20,20,20,.35); }
.st-key-panel { margin-top:32px; }
[class*="st-key-paso"] { background:#fafaf8; border-radius:20px !important; }
.titulo-seccion { font-size:1.15rem; font-weight:600; letter-spacing:-.01em; color:var(--tinta); }
.titulo-seccion small { font-weight:300; color:var(--gris); font-size:1.15rem; }
.vacio { border:1px dashed var(--borde); border-radius:30px; padding:34px; text-align:center; color:var(--gris); }

/* insignias */
.insignia { display:inline-block; padding:4px 12px; border-radius:999px; font-size:.74rem; font-weight:600; margin-right:8px;
  border:1px solid var(--borde); background:#fff; color:var(--tinta); vertical-align:middle; }
.insignia.oscura { background:var(--tinta); border-color:var(--tinta); color:#fff; }
.insignia.pendiente_aprobacion, .insignia.abierta { background:#fdf0da; border-color:#f2d59f; color:#835300; }
.insignia.aprobada, .insignia.ejecutada, .insignia.hecha { background:#e9f3da; border-color:#c8dea3; color:#3d5c11; }
.insignia.rechazada { background:#fbe5e1; border-color:#f0c0b8; color:#8f2a1d; }
.meta { color:var(--gris-claro); font-size:.78rem; }
.pregunta { font-size:1.2rem; font-weight:500; letter-spacing:-.01em; margin:8px 0 2px; color:var(--tinta); }

/* fila de acción */
.accion { display:flex; gap:14px; align-items:flex-start; border:1px solid var(--borde); border-radius:22px; padding:14px 18px;
  margin-bottom:10px; background:#fff; }
.accion .aro { width:40px; height:40px; flex:none; border-radius:50%; border:1px solid var(--borde); display:grid; place-items:center; }
.accion .detalle { color:var(--gris); font-size:.84rem; margin-top:4px; }

/* por qué el modelo dio esa probabilidad */
.motivos { display:flex; flex-direction:column; gap:16px; margin:14px 0 18px; font-size:.9rem; line-height:1.6;
  color:var(--tinta); }
.motivos .linea { display:flex; align-items:flex-start; gap:6px; }
.motivos .insignia { flex:none; min-width:86px; text-align:center; }
.motivos .peso { color:var(--tinta); font-weight:700; letter-spacing:.06em; margin-left:2px; }

/* tarjeta de cada par en Revisar duplicados: más aire entre una cosa y la siguiente */
[class*="st-key-par"] { gap:1.75rem; padding:30px 28px !important; margin-bottom:14px; }
[class*="st-key-par"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] { gap:1.4rem; }
[class*="st-key-par"] .medidor { margin:6px 0 22px; }
[class*="st-key-par"] .medidor .pista { margin-top:34px; }
[class*="st-key-par"] .datos { gap:14px; margin:6px 0; }
.cabecera-aviso { line-height:2.4; }
.titulo-aviso { margin-top:18px; line-height:1.6; font-weight:500; }

/* datos sueltos y medidor */
.datos { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin:8px 0 12px; }
.dato { border:1px solid var(--borde); border-radius:20px; padding:12px 16px; background:#fff; }
.dato span { display:block; color:var(--gris); font-size:.76rem; }
.dato strong { display:block; font-size:1.7rem; font-weight:300; letter-spacing:-.02em; color:var(--tinta); }
.medidor { margin:6px 0 14px; }
.medidor .grande { font-size:3.6rem; font-weight:300; line-height:1; letter-spacing:-.04em; color:var(--tinta); }
.medidor .leyenda { color:var(--gris); font-size:.82rem; margin-left:12px; }
.medidor .pista { position:relative; display:flex; gap:8px; margin-top:22px; }
.medidor .zona { height:40px; border-radius:13px; font-size:.72rem; color:var(--gris); display:flex; align-items:center;
  justify-content:center; white-space:nowrap; overflow:hidden; }
.medidor .aguja { position:absolute; top:-14px; height:62px; width:2px; margin-left:-1px; background:var(--tinta); }
.medidor .aguja::before { content:""; position:absolute; top:-4px; left:-5px; border:6px solid transparent;
  border-top:8px solid var(--tinta); }

/* controles */
[data-testid="stButtonGroup"] button[data-variant][data-selected="true"] { background:var(--tinta) !important;
  border-color:var(--tinta) !important; color:#fff !important; }
[data-testid="stButtonGroup"] button[data-variant][data-selected="true"] * { color:#fff !important; }
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button, [data-testid="stPopover"] button {
  min-height:44px; padding-left:22px; padding-right:22px; }
[data-testid="stExpander"] details { border-radius:22px; border-color:var(--borde); background:#fff; }
[data-testid="stDataFrame"] { border-radius:18px; overflow:hidden; }
</style>
"""

# Íconos de línea (SVG), para las piezas HTML. Los botones y pestañas usan los íconos de Streamlit.
_TRAZOS = {
    "casa": '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    "tarea": '<rect x="5" y="4" width="14" height="17" rx="3"/><path d="M9 4h6"/><path d="M8.5 13l2.5 2.5 4.5-5"/>',
    "alerta": '<path d="M12 4l9 16H3z"/><path d="M12 10v4"/><path d="M12 17.2v.1"/>',
    "robot": '<rect x="4" y="8" width="16" height="11" rx="4"/><path d="M12 8V4"/><path d="M9 13v.1M15 13v.1"/>',
    "reglas": '<path d="M4 7h16M4 12h10M4 17h13"/>',
    "copia": '<rect x="8" y="8" width="12" height="12" rx="3"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
}


# Se dibuja antes que la hoja de estilos, así que trae los suyos. Solo se ve mientras la página está ejecutando:
# si algo falla a mitad de camino, desaparece y deja ver el error.
PANTALLA_CARGA = """
<style>
@keyframes girar { to { transform:rotate(360deg); } }
.pantalla-carga { position:fixed; inset:0; z-index:999999; display:none; flex-direction:column; align-items:center;
  justify-content:center; gap:20px; background:#f3f3f1; color:#151515; font-weight:600; }
[data-testid="stApp"]:is([data-test-script-state="running"], [data-test-script-state="rerunRequested"])
  .pantalla-carga { display:flex; }
.pantalla-carga i { width:48px; height:48px; border-radius:50%; border:3px solid #e4e4df; border-top-color:#151515;
  animation:girar .8s linear infinite; }
</style>
<div class="pantalla-carga" role="status"><i></i><span>Cargando el agente de catálogo…</span></div>
"""


def pantalla_de_carga(contenedor) -> None:
    contenedor.markdown(PANTALLA_CARGA, unsafe_allow_html=True)


def aplicar() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(valor: Any) -> str:
    """Texto seguro para HTML dentro de `st.markdown` (también evita que `$` se lea como fórmula)."""
    return html.escape("" if valor is None else str(valor)).replace("$", "&#36;")


def icono(nombre: str, lado: int = 20) -> str:
    return (f'<svg width="{lado}" height="{lado}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{_TRAZOS[nombre]}</svg>')


def pintar(fragmento: str) -> None:
    st.markdown(fragmento, unsafe_allow_html=True)


def marca(nombre: str, detalle: str) -> str:
    return (f'<div class="marca"><div class="logo">{icono("casa")}</div>'
            f'<div><b>{esc(nombre)}</b><span>{esc(detalle)}</span></div></div>')


def contadores(por_pestana: Dict[int, int]) -> str:
    """Número entre paréntesis después del nombre de cada pestaña ({posición desde 1: cantidad})."""
    reglas = "".join(f'[data-testid="stTabs"] [role="tab"]:nth-of-type({int(p)})::after '
                     f'{{ content:"({int(n)})"; margin-left:.35em; font-size:.875rem; }}'
                     for p, n in por_pestana.items())
    return f"<style>{reglas}</style>"


def insignia(texto: str, clase: str = "") -> str:
    return f'<span class="insignia {clase}">{esc(texto)}</span>'


def saludo(uno: str, dos: str = "") -> str:
    segunda = f'<div class="dos">{esc(dos)}</div>' if dos else ""
    return f'<div class="saludo"><div class="uno">{esc(uno)}</div>{segunda}</div>'


def cifra(numero: Any, titulo: str, detalle: str) -> str:
    return (f'<div class="cifra"><span class="numero">{esc(numero)}</span>'
            f'<div><b>{esc(titulo)}</b><span class="det">{esc(detalle)}</span></div></div>')


def tramos(items: Iterable[Tuple[str, Any, str]]) -> str:
    """Barra por tramos: (etiqueta, valor, color: 'ambar', 'coral' o 'verde')."""
    partes = "".join(f'<div class="tramo {color}"><strong>{esc(v)}</strong>{esc(t)}</div>' for t, v, color in items)
    return f'<div class="tramos">{partes}</div>'


def tarjeta_tono(titulo: str, valor: Any, tono: str, nombre_icono: str) -> str:
    return (f'<div class="tono {tono}"><div class="cabeza"><div class="aro">{icono(nombre_icono)}</div>{esc(titulo)}</div>'
            f'<div><div class="valor">{esc(valor)}</div><div class="trama"></div></div></div>')


def mosaico(tarjetas: Iterable[str]) -> str:
    return f'<div class="mosaico">{"".join(tarjetas)}</div>'


def datos(items: Iterable[Tuple[str, Any]]) -> str:
    partes = "".join(f'<div class="dato"><span>{esc(t)}</span><strong>{esc(v)}</strong></div>' for t, v in items)
    return f'<div class="datos">{partes}</div>'


def motivos(probabilidad: float, por_que: Dict[str, Any]) -> str:
    """Por qué el modelo dio esa probabilidad: qué la sube y qué la baja, de lo que más pesa a lo que menos."""
    if not por_que:
        return ('<div class="motivos"><span class="meta">Este par se guardó sin los motivos del modelo: volvé a '
                'cargarlo para verlos.</span></div>')
    lineas = ""
    for lado, titulo, clase in (("sube", "▲ La sube", "hecha"), ("baja", "▼ La baja", "rechazada")):
        partes = " · ".join(f'{esc(texto)} <span class="peso">{esc(signos)}</span>'
                            for texto, signos in por_que.get(lado, []))
        if partes:
            lineas += f'<div class="linea"><span class="insignia {clase}">{titulo}</span><div>{partes}</div></div>'
    return f'<div class="motivos"><b>Por qué el modelo le da {probabilidad:.0%}</b>{lineas}</div>'


def medidor(valor: float, leyenda: str, zonas: Iterable[Tuple[float, str, str]]) -> str:
    """Valor entre 0 y 1 sobre zonas contiguas: (límite superior, etiqueta, color)."""
    valor = min(max(float(valor), 0.0), 1.0)
    partes, desde = [], 0.0
    for hasta, etiqueta, color in zonas:
        partes.append(f'<div class="zona tramo {color}" style="flex:{hasta - desde:.3f} 1 0;padding:0">{esc(etiqueta)}</div>')
        desde = hasta
    return (f'<div class="medidor"><span class="grande">{valor:.0%}</span><span class="leyenda">{esc(leyenda)}</span>'
            f'<div class="pista">{"".join(partes)}<div class="aguja" style="left:{valor:.1%}"></div></div></div>')


def fila_accion(titulo: str, estado: str, estado_texto: str, tipo_texto: str, es_alerta: bool, detalle: str = "") -> str:
    extra = f'<div class="detalle">{detalle}</div>' if detalle else ""  # `detalle` llega ya escapado
    return (f'<div class="accion"><div class="aro">{icono("alerta" if es_alerta else "tarea")}</div><div>'
            f'{insignia(estado_texto, estado)}<span class="meta">{esc(tipo_texto)}</span>'
            f'<div style="font-weight:500;margin-top:6px">{esc(titulo)}</div>{extra}</div></div>')
