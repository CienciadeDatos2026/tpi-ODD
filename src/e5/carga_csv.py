"""Ingreso de avisos nuevos desde un CSV: se comparan con los avisos activos y se retienen los posibles duplicados.

No se escribe nada en Bronze, Silver ni Gold. Para cada carga se arma una copia temporal y chica de Gold con los
avisos nuevos y los que hacen falta para compararlos, y sobre esa copia se usan las mismas piezas de siempre:
- la búsqueda de pares y el puntaje de E1 (`src/gold/blocking.py`);
- las variables de E2 y E3 y el modelo T08 (`modelo_pares.puntuar`).

El resultado entra a la misma cola de revisión que los demás lotes (`duplicados`): con probabilidad >= 0,73 el aviso
queda retenido; entre 0,50 y 0,73 se publica y el par queda en revisión. Los avisos cargados se guardan aparte, en
`avisos_cargados.csv`, para mostrar sus fichas.

Límites: los avisos nuevos se fechan el último día de los datos (31/07/2026), se comparan solo con avisos de Gold
(no entre sí ni con cargas anteriores) y solo con los de su misma operación, tipo y zona, con superficie, ambientes
y ubicación cercanos (las reglas de E1).
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from src.e5 import duplicados
from src.gold.blocking import build_pares_candidatos
from src.silver.normalizers.text import decode_html_entities, sanitize_text
from src.utils.database import connect_analytics
from src.utils.paths import get_gold_dir

FECHA_ALTA = "2026-07-31"      # último día de los datos: una fecha posterior no se cruzaría con los avisos activos
MAX_AVISOS = 30
PARES_POR_AVISO = 50           # se puntúan los de mayor puntaje de cada aviso nuevo

COLUMNAS = ["codigo", "id_inmobiliaria", "operacion", "tipo_propiedad", "provincia", "localidad", "barrio",
            "latitud", "longitud", "precio_usd", "superficie_total_m2", "superficie_cubierta_m2", "ambientes",
            "dormitorios", "direccion", "titulo", "descripcion"]
OBLIGATORIAS = ["codigo", "operacion", "tipo_propiedad", "provincia", "titulo"]
OPERACIONES = ["venta", "alquiler", "alquiler_temporal"]
TIPOS_PROPIEDAD = ["departamento", "casa", "ph", "terreno", "cochera", "local_comercial", "otro"]
_NUMEROS = ["precio_usd", "superficie_total_m2", "superficie_cubierta_m2", "ambientes", "dormitorios"]
_ENTEROS = ["ambientes", "dormitorios"]
_COORDENADAS = {"latitud": (-55.0, -21.0), "longitud": (-73.0, -53.0)}


# ------------------------------------------------------------------ leer el CSV
def _numero(valor: str) -> float:
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", valor):   # 78.400 o 78.400,50
        valor = valor.replace(".", "")
    return float(valor.replace(",", "."))


def leer_csv(texto: str) -> List[Dict[str, Any]]:
    """Valida el CSV (separado por comas o por punto y coma) y devuelve un diccionario por aviso.

    Si algo está mal lanza `ValueError` con todos los problemas, en palabras para quien lo cargó.
    """
    texto = (texto or "").lstrip("﻿").strip()
    if not texto:
        raise ValueError("El CSV está vacío.")
    encabezado = texto.splitlines()[0]
    separador = ";" if encabezado.count(";") > encabezado.count(",") else ","
    lector = csv.DictReader(io.StringIO(texto), delimiter=separador, skipinitialspace=True)
    columnas = [(c or "").strip().lower() for c in lector.fieldnames or []]
    faltan = [c for c in OBLIGATORIAS if c not in columnas]
    if faltan:
        raise ValueError(f"Faltan columnas: {', '.join(faltan)}. La primera línea tiene que tener los nombres: "
                         f"{', '.join(COLUMNAS)}.")
    sobran = [c for c in columnas if c not in COLUMNAS]
    if sobran:
        raise ValueError(f"Columnas que no se reconocen: {', '.join(sobran)}.")
    lector.fieldnames = columnas
    crudas = list(lector)
    if not crudas:
        raise ValueError("El CSV tiene los nombres de las columnas pero ningún aviso.")
    if len(crudas) > MAX_AVISOS:
        raise ValueError(f"El CSV tiene {len(crudas)} avisos; se pueden cargar hasta {MAX_AVISOS} por vez.")

    filas, errores, codigos = [], [], set()
    for n, cruda in enumerate(crudas, start=1):
        def error(mensaje: str, aviso: int = n) -> None:
            errores.append(f"Aviso {aviso}: {mensaje}")

        if cruda.get(None):
            error("tiene más datos que columnas (revisá las comillas del texto).")
        fila: Dict[str, Any] = {c: (cruda.get(c) or "").strip() or None for c in COLUMNAS}
        for c in OBLIGATORIAS:
            if fila[c] is None:
                error(f"falta '{c}'.")
        for c, validos in (("operacion", OPERACIONES), ("tipo_propiedad", TIPOS_PROPIEDAD)):
            if fila[c] is not None:
                fila[c] = fila[c].lower()
                if fila[c] not in validos:
                    error(f"'{c}' tiene que ser uno de: {', '.join(validos)}.")
        for c in _NUMEROS + list(_COORDENADAS):
            if fila[c] is None:
                continue
            try:
                valor = float(fila[c].replace(",", ".")) if c in _COORDENADAS else _numero(fila[c])
            except ValueError:
                error(f"'{c}' tiene que ser un número y dice '{fila[c]}'.")
                fila[c] = None
                continue
            minimo, maximo = _COORDENADAS.get(c, (0.0, float("inf")))
            if not minimo <= valor <= maximo:
                error(f"'{c}' está fuera de rango: {fila[c]}.")
            fila[c] = int(round(valor)) if c in _ENTEROS else valor
        if fila["codigo"] in codigos:
            error(f"el código '{fila['codigo']}' está repetido.")
        codigos.add(fila["codigo"])
        for c in ("titulo", "descripcion", "direccion"):
            if fila[c] is not None:
                fila[c] = sanitize_text(decode_html_entities(fila[c]))[1]   # misma limpieza que Silver
        filas.append(fila)
    if errores:
        raise ValueError(" ".join(errores[:8]) + (f" Y {len(errores) - 8} más." if len(errores) > 8 else ""))
    return filas


# ------------------------------------------------------------------ comparar con Gold
# Misma clave de zona que arma E1 en `build_avisos_unificados`.
_BLOQUE = """tipo_operacion || ':' || tipo_propiedad || ':' || COALESCE(provincia_norm, 'SIN_PROV') || ':' ||
    COALESCE(localidad_norm, 'SIN_LOC') || ':' || CASE
        WHEN barrio_norm IS NOT NULL THEN barrio_norm
        WHEN latitud IS NOT NULL AND longitud IS NOT NULL THEN
            ROUND(latitud, 2)::VARCHAR || '_' || ROUND(longitud, 2)::VARCHAR
        WHEN direccion_limpia IS NOT NULL THEN 'DIR:' || direccion_limpia
        ELSE 'ISOLATED:' || surrogate_aviso_id END"""


def id_aviso(codigo: str) -> str:
    return hashlib.sha256(f"carga_csv:{codigo}".encode("utf-8")).hexdigest()


def preparar_gold(filas: List[Dict[str, Any]], destino: Path, gold: Optional[Path] = None) -> pd.DataFrame:
    """Arma en `destino` una copia chica de Gold con los avisos nuevos y devuelve sus pares con avisos existentes."""
    gold = Path(gold or get_gold_dir())
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    avisos = (gold / "avisos_unificados.parquet").as_posix()
    pares = (gold / "pares_candidatos.parquet").as_posix()
    salida_avisos = (destino / "avisos_unificados.parquet").as_posix()
    salida_pares = (destino / "pares_candidatos.parquet").as_posix()

    crudos = pd.DataFrame([{**f, "id": id_aviso(f["codigo"])} for f in filas], columns=COLUMNAS + ["id"])
    con = connect_analytics()
    try:
        con.register("crudos", crudos)
        con.execute(f"""
            CREATE TEMP TABLE nuevos AS
            WITH base AS (
                SELECT id::VARCHAR AS surrogate_aviso_id, codigo::VARCHAR AS id_origen,
                    'catalogo' AS fuente_origen,  -- la carga manual es el camino del catálogo
                    id_inmobiliaria::VARCHAR AS id_inmobiliaria, NULL::VARCHAR AS razon_social_inmobiliaria,
                    NULL::VARCHAR AS plan_inmobiliaria, tipo_propiedad::VARCHAR AS tipo_propiedad,
                    operacion::VARCHAR AS tipo_operacion, precio_usd::DOUBLE AS precio_usd_normalizado,
                    superficie_total_m2::DOUBLE AS superficie_total_m2,
                    superficie_cubierta_m2::DOUBLE AS superficie_cubierta_m2, ambientes::BIGINT AS ambientes,
                    dormitorios::BIGINT AS dormitorios, latitud::DOUBLE AS latitud, longitud::DOUBLE AS longitud,
                    provincia::VARCHAR AS provincia_norm, localidad::VARCHAR AS localidad_norm,
                    barrio::VARCHAR AS barrio_norm, direccion::VARCHAR AS direccion_limpia,
                    titulo::VARCHAR AS titulo_limpio, descripcion::VARCHAR AS descripcion_limpia,
                    DATE '{FECHA_ALTA}' AS fecha_alta, NULL::DATE AS fecha_baja, TRUE AS es_activo
                FROM crudos)
            SELECT *, {_BLOQUE} AS id_bloque_espacial, 'carga:' || surrogate_aviso_id AS id_grupo_propiedad,
                   TRUE AS propiedad_canonica_flag, 'revision_humana' AS zona_decision
            FROM base""")
        # Candidatos: activos de la misma zona que cumplen las condiciones de E1 con alguno de los nuevos.
        con.execute(f"""
            CREATE TEMP TABLE candidatos AS
            SELECT g.* FROM read_parquet('{avisos}') g
            WHERE g.id_bloque_espacial IN (SELECT id_bloque_espacial FROM nuevos)
              AND g.surrogate_aviso_id NOT IN (SELECT surrogate_aviso_id FROM nuevos)
              AND EXISTS (SELECT 1 FROM nuevos n WHERE n.id_bloque_espacial = g.id_bloque_espacial
                    AND g.fecha_alta <= n.fecha_alta AND coalesce(g.fecha_baja, DATE '{FECHA_ALTA}') >= n.fecha_alta
                    AND ((n.superficie_total_m2 IS NULL AND g.superficie_total_m2 IS NULL)
                         OR abs(n.superficie_total_m2 - g.superficie_total_m2)
                            / greatest(n.superficie_total_m2, g.superficie_total_m2) <= 0.15)
                    AND ((n.ambientes IS NULL AND g.ambientes IS NULL) OR abs(n.ambientes - g.ambientes) <= 1))""")
        con.execute(f"""COPY (SELECT * FROM nuevos UNION ALL BY NAME SELECT * FROM candidatos)
                        TO '{salida_avisos}' (FORMAT PARQUET)""")
        build_pares_candidatos(con, destino)   # reglas y puntaje de E1
        con.execute(f"""
            CREATE TEMP TABLE pares_nuevos AS
            WITH cruzados AS (
                SELECT p.*, na.surrogate_aviso_id IS NOT NULL AS a_es_nuevo
                FROM read_parquet('{salida_pares}') p
                LEFT JOIN nuevos na ON na.surrogate_aviso_id = p.surrogate_aviso_a
                LEFT JOIN nuevos nb ON nb.surrogate_aviso_id = p.surrogate_aviso_b
                WHERE (na.surrogate_aviso_id IS NULL) <> (nb.surrogate_aviso_id IS NULL))
            SELECT * FROM cruzados
            QUALIFY row_number() OVER (
                PARTITION BY CASE WHEN a_es_nuevo THEN surrogate_aviso_a ELSE surrogate_aviso_b END
                ORDER BY score_similitud_global DESC, id_par) <= {PARES_POR_AVISO}""")
        encontrados = con.execute("""
            SELECT id_par, score_similitud_global AS puntaje_gold,
                   CASE WHEN a_es_nuevo THEN surrogate_aviso_a ELSE surrogate_aviso_b END AS id_aviso_nuevo,
                   CASE WHEN a_es_nuevo THEN surrogate_aviso_b ELSE surrogate_aviso_a END AS id_aviso_catalogo
            FROM pares_nuevos ORDER BY id_par""").df()
        if not len(encontrados):
            return encontrados.assign(aviso_catalogo=[])

        # Pares que ya tenían los avisos existentes: las variables cuentan con cuántos se emparejó cada uno.
        con.execute("""CREATE TEMP TABLE otros AS
            SELECT surrogate_aviso_a AS id FROM pares_nuevos UNION SELECT surrogate_aviso_b FROM pares_nuevos""")
        con.execute(f"""
            COPY (SELECT * EXCLUDE (a_es_nuevo) FROM pares_nuevos
                  UNION ALL BY NAME
                  SELECT * FROM read_parquet('{pares}')
                  WHERE surrogate_aviso_a IN (SELECT id FROM otros) OR surrogate_aviso_b IN (SELECT id FROM otros))
            TO '{salida_pares}' (FORMAT PARQUET)""")
        # Avisos que miran las variables: los de las mismas zonas e inmobiliarias y los de igual descripción.
        con.execute("""CREATE TEMP TABLE involucrados AS
            SELECT x.* FROM (SELECT * FROM nuevos UNION ALL BY NAME SELECT * FROM candidatos) x
            SEMI JOIN otros ON otros.id = x.surrogate_aviso_id""")
        con.execute(f"""
            COPY (SELECT * FROM nuevos
                  UNION ALL BY NAME
                  SELECT * FROM read_parquet('{avisos}') g
                  WHERE g.surrogate_aviso_id NOT IN (SELECT surrogate_aviso_id FROM nuevos)
                    AND (g.id_bloque_espacial IN (SELECT id_bloque_espacial FROM involucrados)
                         OR g.id_inmobiliaria IN (SELECT id_inmobiliaria FROM involucrados)
                         OR md5(g.descripcion_limpia) IN (SELECT md5(descripcion_limpia) FROM involucrados)))
            TO '{salida_avisos}' (FORMAT PARQUET)""")
        shutil.copy(gold / "eventos_republicacion.parquet", destino / "eventos_republicacion.parquet")
        codigos = dict(con.execute(f"""SELECT surrogate_aviso_id, id_origen FROM read_parquet('{salida_avisos}')
                                       SEMI JOIN otros ON otros.id = surrogate_aviso_id""").fetchall())
        return encontrados.assign(aviso_catalogo=encontrados["id_aviso_catalogo"].map(codigos))
    finally:
        con.close()


# ------------------------------------------------------------------ ingresar la carga
def _huella(filas: List[Dict[str, Any]]) -> str:
    return hashlib.md5(repr([[f[c] for c in COLUMNAS] for f in filas]).encode("utf-8")).hexdigest()


def _resumen(lote: str, ruta: Optional[Path], ya_ingresado: bool) -> Dict[str, Any]:
    """Cómo quedó una carga: los totales y el resultado de cada aviso."""
    fila = duplicados.ingresos(ruta)
    fila = fila[fila["fecha_lote"] == lote].iloc[0]
    cargados = duplicados.avisos_cargados(ruta)
    cargados = cargados[cargados["lote"] == lote]
    detalle = [{"aviso_nuevo": r.codigo, "resultado": r.resultado,
                "probabilidad": float(r.probabilidad_max) if r.probabilidad_max else None,
                "parecido_a": r.parecido_a} for r in cargados.itertuples()]
    return {"fecha": lote, **{k: int(fila[k]) for k in duplicados.COL_INGRESOS[2:]}, "detalle": detalle,
            "ya_ingresado": ya_ingresado}


def ingresar(con, puntuar: Callable[..., pd.Series], texto: str, ruta: Optional[Path] = None,
             gold: Optional[Path] = None) -> Dict[str, Any]:
    """Carga un CSV como un lote nuevo. `con` es la estrella (para validar). Cargar dos veces lo mismo no repite."""
    filas = leer_csv(texto)
    huella = _huella(filas)
    previos = duplicados.avisos_cargados(ruta)
    mismos = previos[previos["huella"] == huella]
    if len(mismos):
        return _resumen(mismos.iloc[0]["lote"], ruta, ya_ingresado=True)

    codigos = [f["codigo"] for f in filas]
    marcas = ", ".join("?" * len(codigos))
    usados = {r[0] for r in con.execute(f"SELECT id_origen FROM dim_aviso WHERE id_origen IN ({marcas})",
                                        codigos).fetchall()}
    usados |= set(codigos) & set(previos["codigo"])
    if usados:
        raise ValueError(f"Estos códigos ya existen: {', '.join(sorted(usados))}. Usá códigos nuevos.")
    inmobiliarias = sorted({f["id_inmobiliaria"] for f in filas if f["id_inmobiliaria"]})
    nombres: Dict[str, str] = {}
    if inmobiliarias:
        nombres = dict(con.execute(
            f"SELECT id_inmobiliaria, razon_social FROM dim_inmobiliaria WHERE id_inmobiliaria IN "
            f"({', '.join('?' * len(inmobiliarias))})", inmobiliarias).fetchall())
        desconocidas = [i for i in inmobiliarias if i not in nombres]
        if desconocidas:
            raise ValueError(f"No existe la inmobiliaria {', '.join(desconocidas)}.")

    lote = f"{FECHA_ALTA} · CSV {previos['lote'].nunique() + 1}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal:
        pares = preparar_gold(filas, Path(temporal), gold)
        prob = pd.Series(dtype=float)
        if len(pares):
            prob = puntuar(pares["id_par"].tolist(), gold=Path(temporal))
            pares["probabilidad"] = prob.loc[pares["id_par"]].to_numpy().round(3)

    por_id = {id_aviso(f["codigo"]): f for f in filas}
    cola, cargados = [], []
    for ident, fila in por_id.items():
        propios = pares[pares["id_aviso_nuevo"] == ident] if len(pares) else pares
        if len(propios):
            propios = propios.sort_values(["probabilidad", "id_par"], ascending=[False, True])
        mejor = propios.iloc[0] if len(propios) else None
        for r in propios.itertuples():
            if r.probabilidad < duplicados.UMBRAL_COLA:
                continue
            cola.append({"id_par": r.id_par, "fecha_lote": lote, "aviso_nuevo": fila["codigo"],
                         "aviso_catalogo": r.aviso_catalogo, "id_aviso_nuevo": ident,
                         "id_aviso_catalogo": r.id_aviso_catalogo, "id_inmobiliaria": fila["id_inmobiliaria"] or "",
                         "probabilidad": float(r.probabilidad),
                         "zona": "retener" if r.probabilidad >= duplicados.UMBRAL_RETENER else "revisar",
                         "puntaje_gold": round(float(r.puntaje_gold), 3),
                         "motivos": duplicados.motivo_de(prob, r.id_par)})
        p = float(mejor["probabilidad"]) if mejor is not None else None
        resultado = ("Publicado: no hay avisos comparables" if p is None else
                     "Retenido" if p >= duplicados.UMBRAL_RETENER else
                     "Publicado, con un par en revisión" if p >= duplicados.UMBRAL_COLA else "Publicado")
        cargados.append({
            "id_aviso": ident, "lote": lote, "huella": huella, "codigo": fila["codigo"], "resultado": resultado,
            "probabilidad_max": "" if p is None else p,
            "parecido_a": "" if mejor is None else mejor["aviso_catalogo"],
            "inmobiliaria": nombres.get(fila["id_inmobiliaria"]) or fila["id_inmobiliaria"] or "",
            "fuente": "carga CSV", "fecha_alta": FECHA_ALTA, "tipo_propiedad": fila["tipo_propiedad"],
            "tipo_operacion": fila["operacion"], "precio_usd": fila["precio_usd"],
            "superficie_total_m2": fila["superficie_total_m2"], "ambientes": fila["ambientes"],
            "dormitorios": fila["dormitorios"], "direccion": fila["direccion"], "titulo": fila["titulo"],
            "descripcion": fila["descripcion"], "latitud": fila["latitud"], "longitud": fila["longitud"]})

    retenidos = sum(c["resultado"] == "Retenido" for c in cargados)
    en_revision = sum(c["resultado"] == "Publicado, con un par en revisión" for c in cargados)
    duplicados.registrar_lote(
        {"fecha_lote": lote, "avisos_del_lote": len(filas), "pares_candidatos": len(pares),
         "pares_puntuados": len(pares), "retenidos": retenidos, "publicados_con_revision": en_revision,
         "publicados": len(filas) - retenidos - en_revision}, cola, ruta, cargados=cargados)
    return _resumen(lote, ruta, ya_ingresado=False)
