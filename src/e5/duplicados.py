"""Ingreso simulado de avisos nuevos y revisión humana de posibles duplicados.

Simulación: los avisos publicados en una fecha se tratan como un **lote que acaba de llegar y todavía no se
publicó**. No se inventan avisos ni se escribe nada en Bronze, Silver o Gold: el lote se selecciona de Gold (que ya
tiene calculados sus pares candidatos contra el catálogo) y el estado de cada aviso se guarda aparte, en archivos
chicos de `artifacts/e5/`. Gold es un resultado que el pipeline recalcula; las decisiones de las personas no se
pueden recalcular, por eso no van ahí. En producción vivirían en la base operativa de la plataforma y entrarían al
pipeline como una fuente más de Bronze.

Qué decide el código al ingresar un lote (los umbrales son los de E3):
- Se puntúan con el modelo T08 los pares del día con mayor puntaje de Gold (prefiltro, para que tarde segundos).
- Probabilidad >= 0,73: el aviso nuevo queda **retenido** (no se publica) hasta que una persona decida.
- Entre 0,50 y 0,73: se publica, pero el par entra a la cola de revisión.
- Menos de 0,50, o fuera del prefiltro: se publica.

Qué decide una persona, par por par (el agente no tiene esta herramienta):
- **Mismo inmueble:** el aviso nuevo queda como "duplicado de" el del catálogo y no se publica. No se borra.
- **Distintos:** el aviso se publica y el par queda registrado para no volver a proponerlo.
- **No sé:** el aviso sigue retenido y el par queda para otra persona.
- **Deshacer:** vuelve el par a pendiente. Las decisiones se agregan al registro, nunca se pisan.

Las decisiones "mismo" y "distintos" son etiquetas nuevas para reentrenar el modelo de E3.

Archivos (carpeta `ODD_E5_DUPLICADOS`, por defecto `artifacts/e5/`):
- `ingresos.csv`: un renglón por lote ingresado.
- `cola_duplicados.csv`: un renglón por par que entró a revisión.
- `decisiones_duplicados.csv`: registro de decisiones, solo se agregan renglones.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from src.utils.paths import get_project_root

UMBRAL_RETENER = 0.73      # = UMBRAL_REVISAR_PRIMERO de E3
UMBRAL_COLA = 0.50         # = UMBRAL_REVISAR_DESPUES de E3
PARES_A_PUNTUAR = 100      # prefiltro: pares de mayor puntaje de Gold del día
DECISIONES = {"mismo": "Mismo inmueble", "distintos": "Distintos", "no_se": "No sé", "deshacer": "Deshecha"}

COL_INGRESOS = ["fecha_lote", "fecha_ingreso", "avisos_del_lote", "pares_candidatos", "pares_puntuados",
                "retenidos", "publicados_con_revision", "publicados"]
COL_COLA = ["id_par", "fecha_lote", "aviso_nuevo", "aviso_catalogo", "id_aviso_nuevo", "id_aviso_catalogo",
            "id_inmobiliaria", "probabilidad", "zona", "puntaje_gold", "motivos"]
COL_DECISIONES = ["id", "fecha", "id_par", "aviso_nuevo", "aviso_catalogo", "decision", "persona", "comentario"]
# Avisos que entraron por CSV (`carga_csv`): no están en Gold, así que sus datos se guardan acá.
COL_CARGADOS = ["id_aviso", "lote", "huella", "codigo", "resultado", "probabilidad_max", "parecido_a", "inmobiliaria",
                "fuente", "fecha_alta", "tipo_propiedad", "tipo_operacion", "precio_usd", "superficie_total_m2",
                "ambientes", "dormitorios", "direccion", "titulo", "descripcion", "latitud", "longitud"]


# ------------------------------------------------------------------ archivos
def carpeta(ruta: Optional[Path] = None) -> Path:
    if ruta:
        return Path(ruta)
    return Path(os.environ.get("ODD_E5_DUPLICADOS", get_project_root() / "artifacts" / "e5"))


def _leer(nombre: str, columnas: List[str], ruta: Optional[Path]) -> pd.DataFrame:
    f = carpeta(ruta) / nombre
    if not f.exists():
        return pd.DataFrame(columns=columnas)
    df = pd.read_csv(f, dtype=str, keep_default_na=False)
    for columna in columnas:   # un archivo guardado antes puede no tener las columnas nuevas
        if columna not in df.columns:
            df[columna] = ""
    return df


def _agregar(nombre: str, columnas: List[str], filas: List[Dict[str, Any]], ruta: Optional[Path]) -> None:
    if not filas:
        return
    f = carpeta(ruta) / nombre
    f.parent.mkdir(parents=True, exist_ok=True)
    nuevas = pd.DataFrame(filas, columns=columnas).astype(object)
    nuevas = nuevas.where(nuevas.notna(), "").astype(str)   # un dato vacío se guarda vacío, no como "None"
    df = pd.concat([_leer(nombre, columnas, ruta), nuevas], ignore_index=True)
    df[columnas].to_csv(f, index=False)


def _ahora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def motivo_de(prob: pd.Series, id_par: str) -> str:
    """Los motivos que el modelo dio para un par, listos para guardar en la cola (vacío si no los informa)."""
    motivos = prob.attrs.get("motivos", {}).get(id_par)
    return json.dumps(motivos, ensure_ascii=False) if motivos else ""


def ingresos(ruta: Optional[Path] = None) -> pd.DataFrame:
    return _leer("ingresos.csv", COL_INGRESOS, ruta)


def decisiones(ruta: Optional[Path] = None) -> pd.DataFrame:
    return _leer("decisiones_duplicados.csv", COL_DECISIONES, ruta)


def limpiar(ruta: Optional[Path] = None) -> None:
    """Borra los lotes ingresados, la cola y las decisiones (para empezar una demo de cero)."""
    for nombre in ("ingresos.csv", "cola_duplicados.csv", "decisiones_duplicados.csv", "avisos_cargados.csv"):
        f = carpeta(ruta) / nombre
        if f.exists():
            f.unlink()


def avisos_cargados(ruta: Optional[Path] = None) -> pd.DataFrame:
    return _leer("avisos_cargados.csv", COL_CARGADOS, ruta)


def registrar_lote(fila: Dict[str, Any], filas_cola: List[Dict[str, Any]], ruta: Optional[Path] = None,
                   cargados: Optional[List[Dict[str, Any]]] = None) -> None:
    """Guarda un lote ya evaluado: sus pares a revisar y, si vino por CSV, sus avisos."""
    _agregar("cola_duplicados.csv", COL_COLA, filas_cola, ruta)
    _agregar("avisos_cargados.csv", COL_CARGADOS, cargados or [], ruta)
    _agregar("ingresos.csv", COL_INGRESOS, [{**fila, "fecha_ingreso": _ahora()}], ruta)


def fichas_cargadas(ruta: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Las fichas de los avisos que entraron por CSV, con el mismo formato que `detalles_avisos`."""
    numeros = ("precio_usd", "superficie_total_m2", "ambientes", "dormitorios", "latitud", "longitud")
    fichas = {}
    for fila in avisos_cargados(ruta).to_dict(orient="records"):
        ficha = {k: (v if v != "" else None) for k, v in fila.items()}
        for k in numeros:
            if ficha[k] is not None:
                ficha[k] = float(ficha[k])
        fichas[ficha["id_aviso"]] = ficha
    return fichas


# ------------------------------------------------------------------ ingreso de un lote
def _resumen_ingreso(fila: Dict[str, Any], cola_lote: pd.DataFrame, ejemplos: int) -> Dict[str, Any]:
    retenidos = cola_lote[cola_lote["zona"] == "retener"].sort_values(["probabilidad", "id_par"],
                                                                       ascending=[False, True])
    return {"fecha": fila["fecha_lote"], **{k: int(fila[k]) for k in COL_INGRESOS[2:]},
            "ejemplos_retenidos": [{"aviso_nuevo": r.aviso_nuevo, "parecido_a": r.aviso_catalogo,
                                    "probabilidad": float(r.probabilidad)}
                                   for r in retenidos.head(ejemplos).itertuples()]}


def ingresar_lote(con, puntuar: Callable[[List[str]], pd.Series], fecha: str, ruta: Optional[Path] = None,
                  ejemplos: int = 5) -> Dict[str, Any]:
    """Ingresa los avisos de `fecha` como un lote nuevo. Si ya se ingresó, devuelve cómo quedó (no repite)."""
    previo = ingresos(ruta)
    previo = previo[previo["fecha_lote"] == fecha]
    if len(previo):
        res = _resumen_ingreso(previo.iloc[0].to_dict(), cola(ruta, fecha=fecha), ejemplos)
        return {**res, "ya_ingresado": True}

    id_fecha = int(fecha.replace("-", ""))
    avisos = con.execute("SELECT count(*) FROM dim_aviso WHERE id_fecha_alta = ?", [id_fecha]).fetchone()[0]
    total_pares = con.execute("SELECT count(*) FROM fact_par_candidato WHERE id_fecha_alta_reciente = ?",
                              [id_fecha]).fetchone()[0]
    # El aviso nuevo es el que se publicó en la fecha del lote; si los dos son del mismo día, el de código mayor.
    cur = con.execute(f"""
        SELECT p.id_par, p.score_similitud_global AS puntaje_gold,
               CASE WHEN a.id_fecha_alta = ? AND (b.id_fecha_alta <> ? OR a.id_origen > b.id_origen)
                    THEN 'a' ELSE 'b' END AS lado_nuevo,
               a.id_aviso AS ia, a.id_origen AS oa, a.id_inmobiliaria AS inm_a,
               b.id_aviso AS ib, b.id_origen AS ob, b.id_inmobiliaria AS inm_b
        FROM fact_par_candidato p
        JOIN dim_aviso a ON a.id_aviso = p.id_aviso_a JOIN dim_aviso b ON b.id_aviso = p.id_aviso_b
        WHERE p.id_fecha_alta_reciente = ?
        ORDER BY p.score_similitud_global DESC, p.id_par LIMIT {PARES_A_PUNTUAR}""", [id_fecha, id_fecha, id_fecha])
    pares = pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])

    filas_cola: List[Dict[str, Any]] = []
    if len(pares):
        prob = puntuar(pares["id_par"].tolist())
        for r in pares.itertuples():
            p = float(prob.loc[r.id_par])
            if p < UMBRAL_COLA:
                continue
            nuevo_a = r.lado_nuevo == "a"
            filas_cola.append({
                "id_par": r.id_par, "fecha_lote": fecha,
                "aviso_nuevo": r.oa if nuevo_a else r.ob, "aviso_catalogo": r.ob if nuevo_a else r.oa,
                "id_aviso_nuevo": r.ia if nuevo_a else r.ib, "id_aviso_catalogo": r.ib if nuevo_a else r.ia,
                "id_inmobiliaria": (r.inm_a if nuevo_a else r.inm_b) or "",
                "probabilidad": round(p, 3), "zona": "retener" if p >= UMBRAL_RETENER else "revisar",
                "puntaje_gold": round(float(r.puntaje_gold), 3), "motivos": motivo_de(prob, r.id_par)})
    cola_lote = pd.DataFrame(filas_cola, columns=COL_COLA)
    retenidos = cola_lote.loc[cola_lote["zona"] == "retener", "aviso_nuevo"].nunique()
    en_revision = cola_lote.loc[~cola_lote["aviso_nuevo"].isin(
        cola_lote.loc[cola_lote["zona"] == "retener", "aviso_nuevo"]), "aviso_nuevo"].nunique()
    fila = {"fecha_lote": fecha, "fecha_ingreso": _ahora(), "avisos_del_lote": int(avisos),
            "pares_candidatos": int(total_pares), "pares_puntuados": len(pares), "retenidos": int(retenidos),
            "publicados_con_revision": int(en_revision),
            "publicados": int(avisos) - int(retenidos) - int(en_revision)}
    _agregar("cola_duplicados.csv", COL_COLA, filas_cola, ruta)
    _agregar("ingresos.csv", COL_INGRESOS, [fila], ruta)
    return {**_resumen_ingreso(fila, cola_lote.astype({"probabilidad": float}), ejemplos), "ya_ingresado": False}


# ------------------------------------------------------------------ cola y decisiones
def cola(ruta: Optional[Path] = None, fecha: str = "", solo_pendientes: bool = False) -> pd.DataFrame:
    """Pares en revisión con su última decisión (vacía si está pendiente o se deshizo)."""
    df = _leer("cola_duplicados.csv", COL_COLA, ruta)
    if fecha:
        df = df[df["fecha_lote"] == fecha]
    df = df.astype({"probabilidad": float})
    dec = decisiones(ruta)
    ultima = (dec.drop_duplicates("id_par", keep="last").set_index("id_par")[["decision", "persona", "fecha"]]
              if len(dec) else pd.DataFrame(columns=["decision", "persona", "fecha"]))
    df = df.join(ultima.rename(columns={"fecha": "fecha_decision"}), on="id_par")
    df[["decision", "persona", "fecha_decision"]] = df[["decision", "persona", "fecha_decision"]].fillna("")
    df.loc[df["decision"] == "deshacer", ["decision", "persona", "fecha_decision"]] = ""
    if solo_pendientes:
        df = df[df["decision"].isin(["", "no_se"])]
    return df.sort_values(["probabilidad", "id_par"], ascending=[False, True]).reset_index(drop=True)


def decidir(id_par: str, decision: str, persona: str = "persona del área", comentario: str = "",
            ruta: Optional[Path] = None) -> Dict[str, str]:
    """Registra la decisión de una persona sobre un par. Solo la toma una persona: el agente no la tiene."""
    if decision not in DECISIONES:
        raise ValueError(f"Decisión desconocida: {decision}")
    par = cola(ruta)
    par = par[par["id_par"] == id_par]
    if not len(par):
        raise KeyError(f"El par {id_par} no está en la cola de revisión")
    p = par.iloc[0]
    if decision == "deshacer" and not p["decision"]:
        raise ValueError("El par no tiene una decisión para deshacer")
    previas = decisiones(ruta)
    fila = {"id": str(len(previas) + 1), "fecha": _ahora(), "id_par": id_par, "aviso_nuevo": p["aviso_nuevo"],
            "aviso_catalogo": p["aviso_catalogo"], "decision": decision, "persona": persona, "comentario": comentario}
    _agregar("decisiones_duplicados.csv", COL_DECISIONES, [fila], ruta)
    return fila


def estado_avisos(ruta: Optional[Path] = None, fecha: str = "") -> pd.DataFrame:
    """Estado de cada aviso nuevo que entró a revisión. Se calcula de la cola y las decisiones; no se guarda.

    - duplicado: alguna persona dijo "mismo inmueble"; no se publica (queda "duplicado de" el del catálogo).
    - retenido: tiene un par con probabilidad >= 0,73 sin decidir (o con "no sé"); no se publica todavía.
    - publicado: el resto (se publicó con el par en la cola, o la persona dijo "distintos").
    """
    c = cola(ruta, fecha=fecha)
    filas = []
    for aviso, g in c.groupby("aviso_nuevo", sort=False):
        mismos = g[g["decision"] == "mismo"]
        if len(mismos):
            estado, detalle = "duplicado", f"duplicado de {mismos.iloc[0]['aviso_catalogo']}"
        elif ((g["zona"] == "retener") & g["decision"].isin(["", "no_se"])).any():
            estado, detalle = "retenido", "espera la revisión de una persona"
        else:
            estado, detalle = "publicado", ("revisado: distinto" if (g["decision"] == "distintos").all()
                                            else "publicado con un par en revisión")
        filas.append({"aviso_nuevo": aviso, "fecha_lote": g.iloc[0]["fecha_lote"], "estado": estado,
                      "detalle": detalle, "id_inmobiliaria": g.iloc[0]["id_inmobiliaria"],
                      "probabilidad_max": float(g["probabilidad"].max()), "pares": len(g)})
    return pd.DataFrame(filas, columns=["aviso_nuevo", "fecha_lote", "estado", "detalle", "id_inmobiliaria",
                                        "probabilidad_max", "pares"])


def resumen(ruta: Optional[Path] = None) -> Dict[str, int]:
    c = cola(ruta)
    est = estado_avisos(ruta)
    return {"lotes": len(ingresos(ruta)), "pares_pendientes": int(c["decision"].isin(["", "no_se"]).sum()),
            "retenidos": int((est["estado"] == "retenido").sum()),
            "duplicados_confirmados": int((est["estado"] == "duplicado").sum()),
            "pares_distintos": int((c["decision"] == "distintos").sum())}


def etiquetas_nuevas(ruta: Optional[Path] = None) -> pd.DataFrame:
    """Las decisiones "mismo" y "distintos" como etiquetas (y = 1 o 0) para reentrenar el modelo de E3."""
    c = cola(ruta)
    c = c[c["decision"].isin(["mismo", "distintos"])]
    return pd.DataFrame({"id_par": c["id_par"], "etiqueta": c["decision"],
                         "y": (c["decision"] == "mismo").astype(int), "persona": c["persona"],
                         "fecha": c["fecha_decision"]})


def detalles_avisos(con, ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Los datos de varios avisos en una sola consulta: cada consulta recorre la tabla entera (más de un segundo),
    así que conviene pedirlos juntos y no de a uno."""
    if not ids:
        return {}
    cur = con.execute(f"""
        SELECT a.id_aviso, a.id_origen AS codigo, coalesce(i.razon_social, a.id_inmobiliaria) AS inmobiliaria,
               a.id_fuente AS fuente, a.fecha_alta, a.tipo_propiedad, a.tipo_operacion,
               a.precio_usd_normalizado AS precio_usd, a.superficie_total_m2, a.ambientes, a.dormitorios,
               a.direccion_limpia AS direccion, a.titulo_limpio AS titulo, a.descripcion_limpia AS descripcion
        FROM dim_aviso a LEFT JOIN dim_inmobiliaria i USING (id_inmobiliaria)
        WHERE a.id_aviso IN ({", ".join("?" * len(ids))})""", list(ids))
    return {f[0]: dict(zip([d[0] for d in cur.description], f)) for f in cur.fetchall()}

