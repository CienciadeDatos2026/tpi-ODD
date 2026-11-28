"""Variables de texto para decidir si un par de avisos es la misma propiedad (entrega 3).

Tres representaciones del título y la descripción, siempre sobre texto ya enmascarado:
- básicas: si la descripción es idéntica y cuánto difiere en largo;
- TF-IDF: parecido entre palabras, dando más peso a las poco frecuentes;
- pistas con reglas: piso, unidad, lote, manzana, orientación, cochera, ambientes, códigos y números.

Una pista "difiere" vale 1 si ambos avisos la nombran y no coinciden, 0 si coinciden y queda vacía si
alguno no la nombra: no decir el piso no es lo mismo que tener otro piso.

El vocabulario y los pesos de TF-IDF se aprenden de una muestra de avisos del catálogo, sin etiquetas
y sin los avisos de los pares evaluados. Es texto publicado en cualquier fecha: en producción habría
que ajustarlo solo con avisos anteriores.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from src.ml.features import GRUPOS_TEXTO
from src.nlp.privacidad import MARCAS, enmascarar
from src.utils.database import connect_analytics
from src.utils.paths import get_gold_dir

PALABRAS_VACIAS = sorted(set("""
a al algo ante como con contra cual de del desde donde e el en entre es esta este estos ha hasta la las le les lo los
mas me mi muy ni no nos o para pero por que se ser si sin sobre son su sus tambien te tiene un una uno unos y ya
""".split()) | set(MARCAS))

DESCRIPCIONES_TEXTO = {
    "desc_identica": "1 si ambas descripciones son iguales (después de ocultar datos personales).",
    "desc_ratio_largo": "Largo de la descripción más corta sobre el de la más larga.",
    "sim_desc_tfidf": "Parecido TF-IDF entre descripciones (0 a 1).",
    "sim_titulo_tfidf": "Parecido TF-IDF entre títulos, por palabras (0 a 1).",
    "txt_piso_difiere": "1 si los textos nombran pisos distintos.",
    "txt_unidad_difiere": "1 si nombran unidades distintas (letra o número).",
    "txt_lote_difiere": "1 si nombran números de lote distintos.",
    "txt_manzana_difiere": "1 si nombran manzanas distintas.",
    "txt_orientacion_difiere": "1 si uno es al frente y el otro contrafrente.",
    "txt_cochera_difiere": "1 si uno dice tener cochera y el otro no tenerla.",
    "txt_ambientes_difiere": "1 si el texto dice cantidades de ambientes distintas.",
    "txt_dormitorios_difiere": "1 si el texto dice cantidades de dormitorios distintas.",
    "txt_codigo_difiere": "1 si traen códigos de aviso distintos.",
    "txt_superficies_dif": "Proporción de superficies nombradas que no comparten (0 = todas iguales).",
    "txt_numeros_jaccard": "Proporción de números del texto que comparten (0 a 1).",
    "txt_n_difieren": "Cantidad de pistas que difieren.",
    "txt_n_coinciden": "Cantidad de pistas que coinciden.",
    "desc_repeticiones_max": "Avisos publicados hasta la fecha del par con exactamente la misma descripción "
                             "(la más repetida de las dos).",
    "desc_largo_min": "Largo en caracteres de la descripción más corta.",
    "sim_desc_emb": "Parecido de significado entre descripciones según un modelo de embeddings (-1 a 1).",
    "sim_titulo_emb": "Parecido de significado entre títulos según el mismo modelo.",
}
# Grupos que `variables_de_textos` no calcula: el primero consulta la base y el segundo necesita el modelo.
GRUPOS_APARTE = ("texto_generica", "texto_embeddings")

_ORDINALES = {"primer": "1", "segundo": "2", "tercer": "3", "cuarto": "4", "quinto": "5", "sexto": "6",
              "septimo": "7", "octavo": "8", "noveno": "9", "decimo": "10"}
_NRO = r"(?:(?:n[°o.]{0,2}|nro\.?|numero)\s*)?"
_PATRONES = {
    "piso": [rf"(?<![a-z])piso\s*{_NRO}(\d{{1,2}})(?![\d.,]\d|\d|\s*(?:m2|mts|x\b|%|amb|dorm))",
             r"(?<![\d.,])(\d{1,2})\s*(?:°|o\.?|er|ro|do|to|vo|mo|no)?\s*piso(?![a-z])",
             rf"(?<![a-z])({'|'.join(_ORDINALES)}) piso(?![a-z])"],
    "unidad": [r"(?<![a-z])(?:depto|dpto|departamento|unidad)\.?\s*[\"'“”]\s*([a-h])\s*[\"'“”]",
               rf"(?<![a-z])(?:unidad|uf|u\.f\.)\.?\s*{_NRO}(\d{{1,4}})(?!\d|\s*(?:amb|dorm|m2|mts))"],
    "lote": [rf"(?<![a-z])lotes?\s*{_NRO}(\d{{1,4}})(?!\d|[.,]\d|\s*(?:m2|mts|mt\b|m\b|x|metros|ha\b|%))"],
    "manzana": [rf"(?<![a-z])(?:manzana|mza|mz)\.?\s*{_NRO}(\d{{1,4}})(?!\d)"],
    "ambientes": [r"(?<![\d.,])(\d{1,2})\s*amb(?:iente)?s?(?![a-z])"],
    "dormitorios": [r"(?<![\d.,])(\d{1,2})\s*(?:dorm(?:itorio)?s?|habitacion(?:es)?)(?![a-z])"],
    "codigo": [r"(?<![a-z])(?:cod(?:igo)?|ref(?:erencia)?)\.?\s*[:#]*\s*((?:[a-z]{1,5}-?)?\d{2,12})",
               r"mls id\s*#?\s*(\d{3,12}(?:-\d{1,4})?)"],
}
_PATRONES = {k: [re.compile(p) for p in v] for k, v in _PATRONES.items()}
ATRIBUTOS = ["piso", "unidad", "lote", "manzana", "orientacion", "cochera", "ambientes", "dormitorios", "codigo"]
_SUPERFICIE = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d{1,6}(?:[.,]\d{1,2})?)\s*"
                         r"(?:m2|mts2|mt2|(?:metros|mts) cuadrados)(?![a-z])")


def pistas(texto: str) -> dict[str, set]:
    """Lo que un texto (ya limpio) afirma sobre la unidad. Conjunto vacío = no lo nombra."""
    out = {k: {_ORDINALES.get(m, m) for p in v for m in p.findall(texto)} for k, v in _PATRONES.items()}
    if "monoambiente" in texto:
        out["ambientes"].add("1")
    out["orientacion"] = set()
    if re.search(r"contra\s?frente", texto):
        out["orientacion"].add("contrafrente")
    if re.search(r"(?<![a-z])(?:al frente|a la calle)(?![a-z])", texto):
        out["orientacion"].add("frente")
    if re.search(r"(?:sin|no (?:tiene|posee|incluye|cuenta con)) cochera", texto):
        out["cochera"] = {"no"}
    else:
        out["cochera"] = {"si"} if re.search(r"(?<![a-z])(?:cochera|garage|garaje)", texto) else set()
    superficies = set()
    for m in _SUPERFICIE.findall(texto):
        numero = m.replace(".", "") if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", m) else m.replace(",", ".")
        superficies.add(round(float(numero)))
    out["superficies"] = superficies
    out["numeros"] = set(re.findall(r"\d{2,}", texto))
    return out


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else np.nan


def comparar(texto_a: str, texto_b: str) -> dict[str, float]:
    """Variables de pistas de un par de textos."""
    a, b = pistas(texto_a), pistas(texto_b)
    out = {f"txt_{k}_difiere": (float(not (a[k] & b[k])) if a[k] and b[k] else np.nan) for k in ATRIBUTOS}
    valores = [v for v in out.values() if not np.isnan(v)]
    out["txt_superficies_dif"] = 1 - _jaccard(a["superficies"], b["superficies"])
    out["txt_numeros_jaccard"] = _jaccard(a["numeros"], b["numeros"])
    out["txt_n_difieren"] = float(sum(valores))
    out["txt_n_coinciden"] = float(len(valores) - sum(valores))
    return out


def textos_de_pares(id_pares: list[str], gold: Path | None = None) -> pd.DataFrame:
    """Título y descripción enmascarados de ambos avisos. Una fila por `id_par`."""
    gold = gold or get_gold_dir()
    con = connect_analytics()
    con.register("ids_tmp", pd.DataFrame({"id_par": list(dict.fromkeys(id_pares))}))
    df = con.execute(f"""
        SELECT p.id_par, p.surrogate_aviso_a, p.surrogate_aviso_b,
               x.titulo_limpio AS titulo_a, y.titulo_limpio AS titulo_b,
               x.descripcion_limpia AS descripcion_a, y.descripcion_limpia AS descripcion_b
        FROM read_parquet('{(gold / "pares_candidatos.parquet").as_posix()}') p
        JOIN read_parquet('{(gold / "avisos_unificados.parquet").as_posix()}') x
          ON x.surrogate_aviso_id = p.surrogate_aviso_a
        JOIN read_parquet('{(gold / "avisos_unificados.parquet").as_posix()}') y
          ON y.surrogate_aviso_id = p.surrogate_aviso_b
        WHERE p.id_par IN (SELECT id_par FROM ids_tmp)""").df().set_index("id_par")
    con.close()
    if len(df) != len(set(id_pares)):
        raise ValueError("Hay id_par que no existen en pares_candidatos.parquet")
    for columna in ("titulo_a", "titulo_b", "descripcion_a", "descripcion_b"):
        df[columna] = df[columna].map(enmascarar)  # un faltante queda como texto vacío
    return df.loc[list(dict.fromkeys(id_pares))]


def corpus_catalogo(gold: Path | None = None, excluir: set[str] | None = None, n: int = 60_000,
                    semilla: int = 42) -> pd.DataFrame:
    """Muestra reproducible de títulos y descripciones enmascarados para ajustar TF-IDF."""
    gold = gold or get_gold_dir()
    avisos = (gold / "avisos_unificados.parquet").as_posix()
    con = connect_analytics()
    con.execute("SET preserve_insertion_order = false")
    con.register("excluir_tmp", pd.DataFrame({"id": sorted(excluir or {""})}))
    # Orden por hash: la misma muestra en cualquier máquina, sin depender de hilos.
    # En dos pasos (primero los códigos, después el texto) para no ordenar un millón de descripciones.
    con.execute(f"""
        CREATE TEMP TABLE elegidos AS
        SELECT surrogate_aviso_id FROM read_parquet('{avisos}')
        WHERE descripcion_limpia IS NOT NULL AND surrogate_aviso_id NOT IN (SELECT id FROM excluir_tmp)
        ORDER BY hash(surrogate_aviso_id || '{semilla}') LIMIT {int(n)}""")
    df = con.execute(f"""
        SELECT surrogate_aviso_id AS id, titulo_limpio AS titulo, descripcion_limpia AS descripcion
        FROM read_parquet('{avisos}') SEMI JOIN elegidos USING (surrogate_aviso_id)""").df()
    con.close()
    df = df.sort_values("id", ignore_index=True).drop(columns="id")
    return df.apply(lambda c: c.map(enmascarar))


def ajustar_tfidf(corpus: pd.DataFrame, min_df: int = 3) -> dict[str, TfidfVectorizer]:
    """Un vectorizador para títulos y otro para descripciones (palabras y pares de palabras)."""
    out = {}
    for campo in ("titulo", "descripcion"):
        textos = corpus[campo][corpus[campo] != ""]
        out[campo] = TfidfVectorizer(ngram_range=(1, 2), min_df=min_df, max_df=0.6, sublinear_tf=True,
                                     max_features=300_000, stop_words=PALABRAS_VACIAS).fit(textos)
    return out


def variables_de_textos(textos: pd.DataFrame, tfidf: dict[str, TfidfVectorizer]) -> pd.DataFrame:
    """Calcula las variables a partir de los textos enmascarados de cada par."""
    out = pd.DataFrame(index=textos.index)
    da, db = textos["descripcion_a"], textos["descripcion_b"]
    ambas = (da != "") & (db != "")
    out["desc_identica"] = np.where(ambas, (da == db).astype(float), np.nan)
    largo_a, largo_b = da.str.len(), db.str.len()
    out["desc_ratio_largo"] = np.where(ambas, np.minimum(largo_a, largo_b) / np.maximum(largo_a, largo_b).clip(1), np.nan)
    for campo, columna in (("descripcion", "sim_desc_tfidf"), ("titulo", "sim_titulo_tfidf")):
        a, b = textos[f"{campo}_a"], textos[f"{campo}_b"]
        va, vb = tfidf[campo].transform(a), tfidf[campo].transform(b)
        similitud = np.clip(np.asarray(va.multiply(vb).sum(axis=1)).ravel(), 0, 1)  # vectores de norma 1
        out[columna] = np.where((a != "") & (b != ""), similitud, np.nan)
    filas = [comparar(f"{r.titulo_a} {r.descripcion_a}", f"{r.titulo_b} {r.descripcion_b}") for r in textos.itertuples()]
    out = out.join(pd.DataFrame(filas, index=textos.index))
    return out[[c for g, cols in GRUPOS_TEXTO.items() if g not in GRUPOS_APARTE for c in cols["num"]]]


def variables_de_texto_generico(id_pares: list[str], gold: Path | None = None) -> pd.DataFrame:
    """Cuán genérica es la descripción: repetirla muchas veces (o que sea muy corta) la vuelve poca evidencia.

    Solo cuenta avisos publicados hasta la fecha del alta más reciente del par. Compara huellas (hash) de
    las descripciones dentro de la base: el texto original no sale de ella.
    """
    gold = gold or get_gold_dir()
    pares = (gold / "pares_candidatos.parquet").as_posix()
    avisos = (gold / "avisos_unificados.parquet").as_posix()
    con = connect_analytics()
    con.register("ids_tmp", pd.DataFrame({"id_par": list(dict.fromkeys(id_pares))}))
    con.execute(f"""
        CREATE TEMP TABLE lados AS
        SELECT p.id_par, md5(x.descripcion_limpia) AS huella_a, md5(y.descripcion_limpia) AS huella_b,
               length(x.descripcion_limpia) AS largo_a, length(y.descripcion_limpia) AS largo_b,
               greatest(x.fecha_alta, y.fecha_alta) AS ref
        FROM read_parquet('{pares}') p
        JOIN read_parquet('{avisos}') x ON x.surrogate_aviso_id = p.surrogate_aviso_a
        JOIN read_parquet('{avisos}') y ON y.surrogate_aviso_id = p.surrogate_aviso_b
        WHERE p.id_par IN (SELECT id_par FROM ids_tmp)""")
    df = con.execute(f"""
        WITH objetivo AS (  -- UNION sin ALL: si ambas descripciones son iguales se cuenta una sola vez
            SELECT id_par, huella_a AS huella, ref FROM lados UNION
            SELECT id_par, huella_b, ref FROM lados),
        conteo AS (
            SELECT o.id_par, o.huella, count(*) AS n
            FROM objetivo o
            JOIN (SELECT md5(descripcion_limpia) AS huella, fecha_alta FROM read_parquet('{avisos}')
                  WHERE descripcion_limpia IS NOT NULL) x
              ON x.huella = o.huella AND x.fecha_alta <= o.ref
            GROUP BY 1, 2)
        SELECT l.id_par,
               (SELECT max(c.n) FROM conteo c WHERE c.id_par = l.id_par)::DOUBLE AS desc_repeticiones_max,
               CASE WHEN l.largo_a IS NOT NULL AND l.largo_b IS NOT NULL
                    THEN least(l.largo_a, l.largo_b) END::DOUBLE AS desc_largo_min
        FROM lados l""").df()
    con.close()
    return df.set_index("id_par").loc[list(dict.fromkeys(id_pares))]


def construir_features_texto(id_pares: list[str], gold: Path | None = None, n_corpus: int = 60_000,
                             min_df: int = 3) -> pd.DataFrame:
    """Variables de texto de los pares pedidos, en el mismo orden. Una fila por `id_par`.

    No incluye los embeddings (`src/nlp/embeddings.py`), que necesitan descargar un modelo.
    """
    textos = textos_de_pares(id_pares, gold)
    avisos = set(textos["surrogate_aviso_a"]) | set(textos["surrogate_aviso_b"])
    tfidf = ajustar_tfidf(corpus_catalogo(gold, excluir=avisos, n=n_corpus), min_df=min_df)
    return variables_de_textos(textos, tfidf).join(variables_de_texto_generico(id_pares, gold))
