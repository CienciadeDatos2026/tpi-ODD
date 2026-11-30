"""Por qué el modelo de duplicados le dio esa probabilidad a un par.

El modelo (T08) es una regresión logística: cada variable, estandarizada, se multiplica por un peso, y la suma de
esos aportes más una constante da la probabilidad. Acá se agrupan los aportes por tema (inmobiliaria, ubicación,
precio…) y se dicen en palabras, de mayor a menor, con un peso de 1 a 3 signos. Un aporte positivo sube la
probabilidad y uno negativo la baja, siempre respecto de un par promedio de los 314 con los que se entrenó.

Solo se muestran los temas que una persona puede comprobar mirando los dos avisos (`COMPROBABLES`), y solo cuando
hay datos. El modelo usa además otras variables (tipo de propiedad, historial de las inmobiliarias, avisos de la zona,
cuánto se repite la descripción, la fuente, los títulos y qué datos faltan), así que la lista no explica todo el
número. Se dejaron afuera porque confunden: con tan pocos pares, varias tienen efectos que no son intuitivos.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional

MINIMO = 0.25      # aportes menores no se muestran
MEDIO, ALTO = 0.8, 1.6   # a partir de cuánto un aporte lleva 2 o 3 signos
CUANTOS = 4        # motivos que se muestran de cada lado
SIGNOS = {"sube": "+", "baja": "−"}

_TEMAS = {
    "misma_inmobiliaria": "inmobiliaria",
    "distancia_metros": "ubicacion", "distancia_cero": "ubicacion",
    "ratio_dif_precio": "precio",
    "ratio_dif_superficie": "superficie", "ratio_dif_sup_cubierta": "superficie",
    "dif_ambientes": "ambientes", "dif_dormitorios": "dormitorios",
    "similitud_titulo_jaccard": "titulo", "sim_titulo_tfidf": "titulo",
    "desc_identica": "descripcion", "desc_ratio_largo": "descripcion", "sim_desc_tfidf": "descripcion",
    "desc_largo_min": "descripcion", "desc_repeticiones_max": "repeticion",
    "inm_n_avisos_previos_min": "historial", "inm_n_avisos_previos_max": "historial",
    "inm_republ_previas_min": "historial", "inm_republ_previas_max": "historial", "inm_republ_90d_max": "historial",
    "zona_densidad_bloque": "zona", "grado_candidatos_min": "zona", "grado_candidatos_max": "zona",
    "es_cruce_interfuente": "origen", "precio_log": "nivel_precio", "dias_entre_altas": "fechas",
    "es_terreno_lote": "tipo", "n_faltantes_total": "completos", "n_faltantes_max": "completos",
}

# Los temas que una persona puede verificar en las dos fichas: son los únicos que se muestran.
COMPROBABLES = ("inmobiliaria", "ubicacion", "precio", "superficie", "ambientes", "dormitorios", "descripcion",
                "texto")
# Para los pares guardados antes (fuerza en palabras y más temas): cómo empiezan las frases que se siguen mostrando.
_ANTES = {"mucho": 3, "bastante": 2, "un poco": 1}
_SE_MUESTRAN = ("es la misma inmobiliaria", "son inmobiliarias", "están ", "mismo precio", "precios con",
                "misma superficie", "superficies con", "misma cantidad", "distinta cantidad", "descripciones",
                "datos del texto")


def tema(columna: str) -> str:
    """A qué tema pertenece una columna de la matriz que ve el modelo (incluye indicadores y one-hot)."""
    if columna.startswith("txt_"):
        return "texto"
    if columna.endswith("_na"):     # "este dato falta o está": no es una coincidencia ni una diferencia
        return "completos"
    if columna.startswith("tipo_propiedad"):
        return "tipo"
    if columna.startswith("par_fuentes"):
        return "origen"
    return _TEMAS.get(columna, "otros")


def _numero(valores: Mapping[str, Any], columna: str) -> float:
    v = valores.get(columna)
    try:
        return float(v) if v is not None else math.nan
    except (TypeError, ValueError):
        return math.nan


def frase(nombre: str, valores: Mapping[str, Any]) -> Optional[str]:
    """Cómo es este par en ese tema, en palabras. `None` si no se muestra o no hay datos para decirlo."""
    n = lambda c: _numero(valores, c)  # noqa: E731
    if nombre not in COMPROBABLES:
        return None
    if nombre == "inmobiliaria":
        v = n("misma_inmobiliaria")
        return None if math.isnan(v) else "es la misma inmobiliaria" if v else "son inmobiliarias distintas"
    if nombre == "ubicacion":
        v = n("distancia_metros")
        return None if math.isnan(v) else "están en el mismo punto del mapa" if v < 1 else f"están a {v:.0f} m"
    if nombre in ("precio", "superficie"):
        v = n("ratio_dif_precio" if nombre == "precio" else "ratio_dif_superficie")
        igual, distinto = (("mismo precio", "precios") if nombre == "precio"
                           else ("misma superficie", "superficies"))
        return None if math.isnan(v) else igual if v < 0.001 else f"{distinto} con {v:.0%} de diferencia"
    if nombre in ("ambientes", "dormitorios"):
        v = n(f"dif_{nombre}")
        if math.isnan(v):
            return None
        return f"misma cantidad de {nombre}" if v == 0 else f"distinta cantidad de {nombre}"
    if nombre == "descripcion":
        v = n("sim_desc_tfidf")
        if n("desc_identica") == 1:
            return "descripciones idénticas"
        if math.isnan(v):
            return None
        if v >= 0.8:
            return "descripciones casi iguales"
        return "descripciones algo parecidas" if v >= 0.35 else "descripciones distintas"
    si, no = n("txt_n_coinciden"), n("txt_n_difieren")   # "texto"
    if math.isnan(si) or math.isnan(no) or si + no == 0:
        return None
    return (f"datos del texto (piso, ambientes…): {si:.0f} {'coincide' if si == 1 else 'coinciden'} y "
            f"{no:.0f} {'difiere' if no == 1 else 'difieren'}")


def resumir(aportes: Mapping[str, float], valores: Mapping[str, Any]) -> Dict[str, List[list]]:
    """Los temas que más suben y que más bajan la probabilidad: {"sube": [[frase, peso 1 a 3]], "baja": [...]}."""
    por_tema: Dict[str, float] = {}
    for columna, aporte in aportes.items():
        por_tema[tema(columna)] = por_tema.get(tema(columna), 0.0) + float(aporte)
    salida: Dict[str, List[list]] = {}
    for lado, signo in (("sube", 1), ("baja", -1)):
        ordenados = sorted(((signo * v, t) for t, v in por_tema.items() if signo * v >= MINIMO), reverse=True)
        con_frase = [(v, frase(t, valores)) for v, t in ordenados]
        salida[lado] = [[texto, 3 if v >= ALTO else 2 if v >= MEDIO else 1]
                        for v, texto in con_frase if texto][:CUANTOS]
    return salida


def para_mostrar(por_que: Mapping[str, List[list]]) -> Dict[str, List[list]]:
    """Los motivos guardados, con el peso en signos (+++ o −). Acepta también los guardados con el formato anterior."""
    if not por_que:
        return {}
    return {lado: [[texto, signo * _ANTES.get(peso, peso)] for texto, peso in por_que.get(lado, [])
                   if texto.startswith(_SE_MUESTRAN)]
            for lado, signo in SIGNOS.items()}
