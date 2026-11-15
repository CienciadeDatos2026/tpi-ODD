"""Planillas de etiquetado a mano y consolidación de las respuestas (entrega 2).

Flujo:
1. `escribir_planillas` crea una planilla Excel por integrante, sin el puntaje de similitud.
2. Cada integrante completa la columna `etiqueta` y guarda su archivo en `etiquetas/respuestas/`.
3. `consolidar` junta todo, mide el acuerdo entre quienes vieron el mismo par y lista los desacuerdos.
4. El equipo resuelve los desacuerdos en `etiquetas/resolucion_conflictos.csv` y se vuelve a consolidar.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from src.ml.muestreo import NOMBRES

ETIQUETAS = ["misma", "distinta", "distinta_mismo_edificio", "no_se"]
POSITIVA = "misma"
NEGATIVAS = ("distinta", "distinta_mismo_edificio")

# (nombre en la planilla, campo A, campo B)
CAMPOS_VISTA = [
    ("precio USD", "A_precio_usd_normalizado", "B_precio_usd_normalizado"),
    ("superficie total m2", "A_superficie_total_m2", "B_superficie_total_m2"),
    ("superficie cubierta m2", "A_superficie_cubierta_m2", "B_superficie_cubierta_m2"),
    ("ambientes", "A_ambientes", "B_ambientes"),
    ("dormitorios", "A_dormitorios", "B_dormitorios"),
    ("tipo propiedad", "A_tipo_propiedad", "B_tipo_propiedad"),
    ("operación", "A_tipo_operacion", "B_tipo_operacion"),
    ("provincia", "A_provincia_norm", "B_provincia_norm"),
    ("localidad", "A_localidad_norm", "B_localidad_norm"),
    ("barrio", "A_barrio_norm", "B_barrio_norm"),
    ("dirección", "A_direccion_limpia", "B_direccion_limpia"),
    ("latitud", "A_latitud", "B_latitud"),
    ("longitud", "A_longitud", "B_longitud"),
    ("inmobiliaria", "A_razon_social_inmobiliaria", "B_razon_social_inmobiliaria"),
    ("fuente", "A_fuente_origen", "B_fuente_origen"),
    ("fecha alta", "A_fecha_alta", "B_fecha_alta"),
    ("fecha baja", "A_fecha_baja", "B_fecha_baja"),
    ("título", "A_titulo_limpio", "B_titulo_limpio"),
    ("descripción", "A_descripcion_limpia", "B_descripcion_limpia"),
]

LEEME = [
    "CÓMO ETIQUETAR (leer entero, son 2 minutos)",
    "",
    "Cada fila es un par de avisos (A y B). Tenés que decidir si son LA MISMA unidad física.",
    "Completá la columna `etiqueta` con una de estas opciones (hay lista desplegable):",
    "  misma                    → es la misma propiedad (mismo departamento / casa / lote).",
    "  distinta                 → son propiedades distintas.",
    "  distinta_mismo_edificio  → mismo edificio o complejo pero OTRA unidad (otro piso, otro depto).",
    "  no_se                    → con lo que hay en la planilla no se puede decidir.",
    "",
    "Reglas:",
    "- 'Misma propiedad' = la misma unidad física. Compartir edificio, calle o coordenadas NO alcanza.",
    "- El precio puede diferir un poco entre inmobiliarias; eso solo no descarta que sea la misma.",
    "- Si las descripciones son idénticas pero el precio o la superficie son muy distintos, pensá si",
    "  puede ser un proyecto con varias unidades iguales (en ese caso: distinta_mismo_edificio).",
    "- Si dudás, elegí no_se y explicá en `comentario`. No adivines: un 'no_se' honesto sirve más.",
    "- Etiquetá SOLO con lo que hay en esta planilla. No busques los avisos en internet.",
    "- No hables de un par con nadie hasta terminar: algunos pares los ve otra persona a propósito,",
    "  para medir si el criterio es parecido. Los desacuerdos se resuelven después, entre todos.",
    "- Las celdas amarillas marcan que los valores de A y B difieren (ayuda visual, no una respuesta).",
    "",
    "Al terminar: guardá el archivo con el mismo nombre en etiquetas/respuestas/.",
]


def _escribir_planilla(df: pd.DataFrame, nombre: str, destino: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "pares"
    encabezado = ["id_par", "etiqueta", "comentario"]
    for campo, _, _ in CAMPOS_VISTA:
        encabezado += [f"{campo} · A", f"{campo} · B"]
    ws.append(encabezado)
    negrita = Font(bold=True, color="FFFFFF")
    relleno = PatternFill("solid", fgColor="305496")
    for c in range(1, len(encabezado) + 1):
        celda = ws.cell(row=1, column=c)
        celda.font, celda.fill = negrita, relleno
        celda.alignment = Alignment(wrap_text=True, vertical="center")
    amarillo = PatternFill("solid", fgColor="FFF2CC")

    for fila, reg in enumerate(df.itertuples(index=False), start=2):
        d = reg._asdict()
        valores = [d["id_par"], None, None]
        for _, ca, cb in CAMPOS_VISTA:
            for v in (d[ca], d[cb]):
                if pd.isna(v):
                    v = None
                elif isinstance(v, pd.Timestamp):
                    v = v.date().isoformat()
                elif isinstance(v, (np.integer,)):
                    v = int(v)
                elif isinstance(v, (np.floating,)):
                    v = round(float(v), 6)
                valores.append(v)
        ws.append(valores)
        for k, (campo, ca, cb) in enumerate(CAMPOS_VISTA):
            va, vb = d[ca], d[cb]
            if campo in ("título", "descripción", "inmobiliaria", "fuente", "fecha alta", "fecha baja"):
                continue
            if (pd.isna(va) != pd.isna(vb)) or (not pd.isna(va) and va != vb):
                ws.cell(row=fila, column=4 + 2 * k).fill = amarillo
                ws.cell(row=fila, column=5 + 2 * k).fill = amarillo
        for c in range(1, len(encabezado) + 1):
            ws.cell(row=fila, column=c).alignment = Alignment(wrap_text=True, vertical="top")

    for c, titulo in enumerate(encabezado, start=1):
        ancho = 60 if titulo.startswith(("descripción", "título")) else 14
        if titulo in ("etiqueta",):
            ancho = 24
        if titulo == "comentario":
            ancho = 32
        if titulo == "id_par":
            ancho = 12
        ws.column_dimensions[get_column_letter(c)].width = ancho
    ws.freeze_panes = "D2"
    validacion = DataValidation(type="list", formula1='"' + ",".join(ETIQUETAS) + '"', allow_blank=True,
                                showErrorMessage=True, errorTitle="Etiqueta no válida",
                                error="Elegí una opción de la lista.")
    ws.add_data_validation(validacion)
    validacion.add(f"B2:B{len(df) + 1}")

    leeme = wb.create_sheet("LEEME", 0)
    for linea in LEEME:
        leeme.append([linea])
    leeme.column_dimensions["A"].width = 110
    leeme["A1"].font = Font(bold=True, size=13)
    wb.active = 0
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)


def escribir_planillas(muestra: pd.DataFrame, carpeta: Path, semilla: int = 42) -> dict[str, int]:
    """Escribe una planilla por integrante (sin puntaje ni estrato). Devuelve cuántos pares tiene cada uno."""
    rng = np.random.RandomState(semilla)
    cuentas = {}
    for nombre in NOMBRES:
        mio = muestra[muestra["etiquetadores"].str.split("|").apply(lambda xs: nombre in xs)]
        mio = mio.iloc[rng.permutation(len(mio))]  # orden mezclado para no ver estratos seguidos
        _escribir_planilla(mio, nombre, carpeta / f"pares_{nombre}.xlsx")
        cuentas[nombre] = len(mio)
    return cuentas


def leer_respuestas(carpeta: Path) -> pd.DataFrame:
    """Lee las planillas completadas. Devuelve una fila por (par, persona) con la etiqueta puesta."""
    filas = []
    for nombre in NOMBRES:
        ruta = carpeta / f"pares_{nombre}.xlsx"
        if not ruta.exists():
            continue
        df = pd.read_excel(ruta, sheet_name="pares", usecols=["id_par", "etiqueta", "comentario"], dtype=str)
        df["etiquetador"] = nombre
        filas.append(df)
    if not filas:
        return pd.DataFrame(columns=["id_par", "etiqueta", "comentario", "etiquetador"])
    out = pd.concat(filas, ignore_index=True)
    out["etiqueta"] = out["etiqueta"].str.strip().str.lower()
    invalidas = out[out["etiqueta"].notna() & ~out["etiqueta"].isin(ETIQUETAS)]
    if len(invalidas):
        raise ValueError(f"Etiquetas no válidas en {sorted(invalidas['etiquetador'].unique())}: "
                         f"{sorted(invalidas['etiqueta'].unique())}")
    return out


def kappa_cohen(a: pd.Series, b: pd.Series) -> float:
    """Acuerdo entre dos personas corregido por azar (1 = perfecto, 0 = lo que daría el azar)."""
    cats = sorted(set(a) | set(b))
    if len(a) == 0:
        return float("nan")
    po = float((a.to_numpy() == b.to_numpy()).mean())
    pe = sum(float((a == c).mean()) * float((b == c).mean()) for c in cats)
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def consolidar(maestra: pd.DataFrame, respuestas: pd.DataFrame, resolucion: pd.DataFrame | None = None) -> dict:
    """Une respuestas y resoluciones. Devuelve etiquetas finales, conflictos pendientes y un resumen."""
    resp = respuestas.dropna(subset=["etiqueta"])
    por_par = resp.groupby("id_par")["etiqueta"].agg(list)
    esperadas = maestra.set_index("id_par")["etiquetadores"].str.split("|").apply(len)
    hechas = por_par.apply(len).reindex(esperadas.index).fillna(0).astype(int)
    completos = hechas[hechas == esperadas].index

    final, conflictos, filas_doble = {}, [], []
    for id_par in completos:
        etqs = por_par[id_par]
        if len(set(etqs)) == 1:
            final[id_par] = etqs[0]
        else:
            conflictos.append(id_par)
        if len(etqs) == 2:
            filas_doble.append(etqs)
    if resolucion is not None and len(resolucion):
        res = resolucion.dropna(subset=["etiqueta_final"]).set_index("id_par")["etiqueta_final"].str.strip().str.lower()
        for id_par in list(conflictos):
            if id_par in res.index:
                final[id_par] = res[id_par]
                conflictos.remove(id_par)

    detalle = resp[resp["id_par"].isin(conflictos)].pivot_table(
        index="id_par", columns="etiquetador", values="etiqueta", aggfunc="first").reset_index()
    detalle["etiqueta_final"] = ""
    finales = pd.DataFrame({"id_par": list(final), "etiqueta": list(final.values())})
    finales = finales.merge(maestra[["id_par", "estrato", "peso_muestreo", "surrogate_aviso_a",
                                     "surrogate_aviso_b", "doble"]], on="id_par", how="left")
    finales["y"] = np.where(finales["etiqueta"] == POSITIVA, 1.0,
                            np.where(finales["etiqueta"].isin(NEGATIVAS), 0.0, np.nan))

    if filas_doble:
        a = pd.Series([f[0] for f in filas_doble])
        b = pd.Series([f[1] for f in filas_doble])
        acuerdo, kappa = float((a == b).mean()), kappa_cohen(a, b)
    else:
        acuerdo = kappa = float("nan")
    resumen = {
        "pares_en_muestra": int(len(maestra)),
        "pares_con_todas_las_respuestas": int(len(completos)),
        "pares_con_etiqueta_final": int(len(finales)),
        "pares_en_conflicto": int(len(conflictos)),
        "pares_dobles_comparados": int(len(filas_doble)),
        "acuerdo_simple_dobles": acuerdo,
        "kappa_cohen_dobles": kappa,
        "distribucion_etiquetas": finales["etiqueta"].value_counts().to_dict(),
    }
    return {"finales": finales, "conflictos": detalle, "resumen": resumen}
