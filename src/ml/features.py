"""Variables para decidir si un par de avisos es la misma propiedad (entrega 2).

Reglas para no hacer trampa:
- Solo se usa lo que se sabe cuando entra el aviso nuevo. Los agregados (volumen de la inmobiliaria,
  republicaciones previas, densidad de la zona, cantidad de candidatos) se calculan "a la fecha" del
  alta más reciente del par; nunca miran hacia adelante.
- No se usan etiquetas, revisiones humanas, reclamos ni nada posterior al alta. De `fecha_baja` solo
  se puede preguntar si el aviso seguía vigente a la fecha del par: cuánto duró después es futuro
  (por eso se quitó `dias_solape`).
- `score_similitud_global`, `peso_evidencia` y `zona_decision` NO son variables: el puntaje es una
  fórmula a mano de las mismas columnas y es la línea base. Se deja afuera para que los modelos
  aprendan de las columnas y se puedan comparar contra él.
- No hay variables de texto libre (descripción): eso es la entrega 3, para poder medir cuánto aporta.
  Solo se conserva `similitud_titulo_jaccard`, que ya viene en la capa Gold.
- No se usan `mismo_barrio` ni `mismo_bloque`: el bloqueo de la entrega 1 ya exige coincidir en ambos,
  así que valen siempre 1 y no distinguen nada.
- Los pares son simétricos (A y B salen del orden de un hash), así que los agregados por lado se
  resumen con mínimo y máximo.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.utils.database import connect_analytics
from src.utils.paths import get_gold_dir

FECHA_CORTE = "2026-07-31"

GRUPOS_FEATURES: dict[str, dict[str, list[str]]] = {
    "base_gold": {
        "num": ["es_cruce_interfuente", "misma_inmobiliaria", "distancia_metros", "ratio_dif_precio",
                "ratio_dif_superficie", "dif_ambientes", "similitud_titulo_jaccard", "es_terreno_lote"],
        "cat": [],
    },
    "pares_nuevas": {
        "num": ["dif_dormitorios", "ratio_dif_sup_cubierta", "distancia_cero",
                "dias_entre_altas", "precio_log"],
        "cat": ["par_fuentes", "tipo_propiedad"],
    },
    "faltantes": {
        "num": ["n_faltantes_total", "n_faltantes_max"],
        "cat": [],
    },
    "agregados_inmobiliaria": {
        "num": ["inm_n_avisos_previos_min", "inm_n_avisos_previos_max", "inm_republ_previas_min",
                "inm_republ_previas_max", "inm_republ_90d_max"],
        "cat": [],
    },
    "agregados_zona": {
        "num": ["zona_densidad_bloque", "grado_candidatos_min", "grado_candidatos_max"],
        "cat": [],
    },
}

# Variables de texto (entrega 3). Las calcula `src/nlp/variables.py`; van aparte para que E2 siga igual.
GRUPOS_TEXTO: dict[str, dict[str, list[str]]] = {
    "texto_basico": {
        "num": ["desc_identica", "desc_ratio_largo"],
        "cat": [],
    },
    "texto_tfidf": {
        "num": ["sim_desc_tfidf", "sim_titulo_tfidf"],
        "cat": [],
    },
    "texto_pistas": {
        "num": ["txt_piso_difiere", "txt_unidad_difiere", "txt_lote_difiere", "txt_manzana_difiere",
                "txt_orientacion_difiere", "txt_cochera_difiere", "txt_ambientes_difiere",
                "txt_dormitorios_difiere", "txt_codigo_difiere", "txt_superficies_dif", "txt_numeros_jaccard",
                "txt_n_difieren", "txt_n_coinciden"],
        "cat": [],
    },
    "texto_generica": {
        "num": ["desc_repeticiones_max", "desc_largo_min"],
        "cat": [],
    },
    "texto_embeddings": {  # las calcula `src/nlp/embeddings.py`
        "num": ["sim_desc_emb", "sim_titulo_emb"],
        "cat": [],
    },
}

DESCRIPCIONES = {
    "es_cruce_interfuente": "1 si los avisos vienen de fuentes distintas (catálogo, feed, red NEA).",
    "misma_inmobiliaria": "1 si los publica la misma inmobiliaria (vacío si alguno no la informa).",
    "distancia_metros": "Distancia entre los puntos de los avisos. 0 puede ser un punto genérico de la zona, no el edificio.",
    "ratio_dif_precio": "Diferencia de precio relativa (0 = mismo precio, 1 = muy distinto).",
    "ratio_dif_superficie": "Diferencia relativa de superficie total; vacío si algún aviso no la informa.",
    "dif_ambientes": "Diferencia en cantidad de ambientes (0 o 1 por cómo se armaron los pares).",
    "similitud_titulo_jaccard": "Parecido entre los títulos (0 a 1). Es la única variable de texto, ya venía en Gold.",
    "es_terreno_lote": "1 si es un terreno o lote.",
    "dif_dormitorios": "Diferencia en cantidad de dormitorios.",
    "ratio_dif_sup_cubierta": "Diferencia relativa de superficie cubierta.",
    "distancia_cero": "1 si la distancia es exactamente 0 (mismo punto).",
    "dias_entre_altas": "Días entre las fechas de publicación de ambos avisos.",
    "precio_log": "Logaritmo del precio en USD (promedio de ambos avisos).",
    "par_fuentes": "Combinación de fuentes del par (catalogo+feed, red_nea+red_nea, etc.).",
    "tipo_propiedad": "Departamento, casa, terreno, etc.",
    "n_faltantes_total": "Datos clave que faltan entre ambos avisos (precio, superficie, ambientes, coordenadas): 0 a 8.",
    "n_faltantes_max": "Datos clave que faltan en el aviso más incompleto: 0 a 4.",
    "inm_n_avisos_previos_min": "Avisos que ya había publicado la inmobiliaria más chica del par, a la fecha del par.",
    "inm_n_avisos_previos_max": "Ídem para la inmobiliaria más grande del par.",
    "inm_republ_previas_min": "Republicaciones previas de la inmobiliaria con menos republicaciones del par.",
    "inm_republ_previas_max": "Ídem para la que más republicó.",
    "inm_republ_90d_max": "Republicaciones en los 90 días previos de la inmobiliaria que más republicó.",
    "zona_densidad_bloque": "Avisos vigentes en el mismo bloque espacial a la fecha del par.",
    "grado_candidatos_min": "Con cuántos avisos ya publicados quedó emparejado el aviso con menos candidatos.",
    "grado_candidatos_max": "Ídem para el aviso con más candidatos (muchos candidatos sugiere un proyecto con unidades iguales).",
}

# Variables con cola larga donde conviene una transformación logarítmica (receta de Galli).
COLUMNAS_LOG = ["distancia_metros", "dias_entre_altas", "inm_n_avisos_previos_min",
                "inm_n_avisos_previos_max", "inm_republ_previas_min", "inm_republ_previas_max",
                "inm_republ_90d_max", "zona_densidad_bloque", "grado_candidatos_min", "grado_candidatos_max",
                "desc_repeticiones_max", "desc_largo_min"]

# Columnas continuas donde tiene sentido recortar el extremo superior (no las de tipo sí/no).
COLUMNAS_WINSOR = ["distancia_metros", "ratio_dif_precio", "ratio_dif_sup_cubierta", "dias_entre_altas",
                   "precio_log", "inm_n_avisos_previos_min", "inm_n_avisos_previos_max", "inm_republ_previas_min",
                   "inm_republ_previas_max", "inm_republ_90d_max", "zona_densidad_bloque", "grado_candidatos_min",
                   "grado_candidatos_max"]


def columnas_de(grupos: list[str]) -> tuple[list[str], list[str]]:
    num, cat = [], []
    todos = GRUPOS_FEATURES | GRUPOS_TEXTO
    for g in grupos:
        num += todos[g]["num"]
        cat += todos[g]["cat"]
    return num, cat


def construir_features(id_pares: list[str], gold: Path | None = None) -> pd.DataFrame:
    """Calcula las variables de los pares pedidos. Una fila por `id_par`, con `grupo_a`/`grupo_b` aparte."""
    gold = gold or get_gold_dir()
    pares = (gold / "pares_candidatos.parquet").as_posix()
    avisos = (gold / "avisos_unificados.parquet").as_posix()
    repub = (gold / "eventos_republicacion.parquet").as_posix()
    con = connect_analytics()
    con.register("ids_tmp", pd.DataFrame({"id_par": list(dict.fromkeys(id_pares))}))

    con.execute(f"""
        CREATE TEMP TABLE base AS
        SELECT p.id_par, p.surrogate_aviso_a AS a, p.surrogate_aviso_b AS b, p.fuente_a, p.fuente_b,
               p.es_cruce_interfuente, p.misma_inmobiliaria_flag, p.distancia_metros, p.ratio_dif_precio,
               p.ratio_dif_superficie, p.dif_ambientes, p.similitud_titulo_jaccard, p.es_terreno_lote_flag
        FROM read_parquet('{pares}') p WHERE p.id_par IN (SELECT id_par FROM ids_tmp)""")
    con.execute(f"""
        CREATE TEMP TABLE av AS
        SELECT surrogate_aviso_id, id_inmobiliaria, tipo_propiedad, tipo_operacion, precio_usd_normalizado,
               superficie_total_m2, superficie_cubierta_m2, ambientes, dormitorios, latitud, barrio_norm,
               id_bloque_espacial, id_grupo_propiedad, fecha_alta, fecha_baja
        FROM read_parquet('{avisos}')
        WHERE surrogate_aviso_id IN (SELECT a FROM base UNION SELECT b FROM base)""")
    if con.execute("SELECT count(*) FROM base").fetchone()[0] != len(set(id_pares)):
        raise ValueError("Hay id_par que no existen en pares_candidatos.parquet")

    # Un registro por lado (A y B) con la fecha de referencia del par.
    con.execute(f"""
        CREATE TEMP TABLE lados AS
        WITH ref AS (
            SELECT b.id_par, b.a, b.b, greatest(x.fecha_alta, y.fecha_alta) AS ref
            FROM base b JOIN av x ON x.surrogate_aviso_id = b.a JOIN av y ON y.surrogate_aviso_id = b.b)
        SELECT r.id_par, 'a' AS lado, r.a AS aviso, r.ref, v.id_inmobiliaria, v.id_bloque_espacial AS bloque
        FROM ref r JOIN av v ON v.surrogate_aviso_id = r.a
        UNION ALL
        SELECT r.id_par, 'b', r.b, r.ref, v.id_inmobiliaria, v.id_bloque_espacial
        FROM ref r JOIN av v ON v.surrogate_aviso_id = r.b""")

    # Volumen histórico de cada inmobiliaria hasta la fecha del par.
    con.execute(f"""
        CREATE TEMP TABLE agg_inm AS
        SELECT l.id_par, l.lado, count(x.surrogate_aviso_id) AS n_previos
        FROM lados l LEFT JOIN read_parquet('{avisos}') x
          ON x.id_inmobiliaria = l.id_inmobiliaria AND x.fecha_alta <= l.ref
        WHERE l.id_inmobiliaria IS NOT NULL GROUP BY 1, 2""")
    # Republicaciones previas de la inmobiliaria (solo las ya ocurridas antes de la fecha del par).
    con.execute(f"""
        CREATE TEMP TABLE agg_rep AS
        SELECT l.id_par, l.lado, count(e.id_republicacion) AS n_previas,
               count(e.id_republicacion) FILTER (WHERE e.fecha_alta_nuevo >= l.ref - INTERVAL 90 DAY) AS n_90d
        FROM lados l LEFT JOIN read_parquet('{repub}') e
          ON e.id_inmobiliaria = l.id_inmobiliaria AND e.fecha_alta_nuevo < l.ref
        WHERE l.id_inmobiliaria IS NOT NULL GROUP BY 1, 2""")
    # Densidad: cuántos avisos estaban vigentes en el mismo bloque espacial en esa fecha.
    con.execute(f"""
        CREATE TEMP TABLE agg_zona AS
        SELECT l.id_par, l.lado, count(x.surrogate_aviso_id) AS densidad
        FROM lados l LEFT JOIN read_parquet('{avisos}') x
          ON x.id_bloque_espacial = l.bloque AND x.fecha_alta <= l.ref
         AND coalesce(x.fecha_baja, DATE '{FECHA_CORTE}') >= l.ref
        WHERE l.bloque IS NOT NULL GROUP BY 1, 2""")
    # Grado: con cuántos avisos ya publicados quedó emparejado cada aviso en pares_candidatos.
    con.execute(f"""
        CREATE TEMP TABLE aristas AS
        SELECT surrogate_aviso_a AS x, surrogate_aviso_b AS y FROM read_parquet('{pares}')
        WHERE surrogate_aviso_a IN (SELECT aviso FROM lados)
        UNION ALL
        SELECT surrogate_aviso_b, surrogate_aviso_a FROM read_parquet('{pares}')
        WHERE surrogate_aviso_b IN (SELECT aviso FROM lados)""")
    con.execute(f"""
        CREATE TEMP TABLE agg_grado AS
        SELECT l.id_par, l.lado, count(ya.surrogate_aviso_id) AS grado
        FROM lados l JOIN aristas ar ON ar.x = l.aviso
        JOIN read_parquet('{avisos}') ya ON ya.surrogate_aviso_id = ar.y AND ya.fecha_alta <= l.ref
        GROUP BY 1, 2""")
    con.execute("""
        CREATE TEMP TABLE por_par AS
        SELECT l.id_par,
          min(coalesce(i.n_previos, 0)) FILTER (WHERE l.id_inmobiliaria IS NOT NULL) AS inm_n_avisos_previos_min,
          max(coalesce(i.n_previos, 0)) FILTER (WHERE l.id_inmobiliaria IS NOT NULL) AS inm_n_avisos_previos_max,
          min(coalesce(r.n_previas, 0)) FILTER (WHERE l.id_inmobiliaria IS NOT NULL) AS inm_republ_previas_min,
          max(coalesce(r.n_previas, 0)) FILTER (WHERE l.id_inmobiliaria IS NOT NULL) AS inm_republ_previas_max,
          max(coalesce(r.n_90d, 0)) FILTER (WHERE l.id_inmobiliaria IS NOT NULL) AS inm_republ_90d_max,
          max(z.densidad) AS zona_densidad_bloque,
          min(coalesce(g.grado, 0)) AS grado_candidatos_min,
          max(coalesce(g.grado, 0)) AS grado_candidatos_max
        FROM lados l
        LEFT JOIN agg_inm i USING (id_par, lado) LEFT JOIN agg_rep r USING (id_par, lado)
        LEFT JOIN agg_zona z USING (id_par, lado) LEFT JOIN agg_grado g USING (id_par, lado)
        GROUP BY 1""")

    df = con.execute(f"""
        SELECT b.id_par,
          b.es_cruce_interfuente::INT AS es_cruce_interfuente,
          b.misma_inmobiliaria_flag::INT AS misma_inmobiliaria,
          b.distancia_metros, b.ratio_dif_precio, b.ratio_dif_superficie,
          b.dif_ambientes::DOUBLE AS dif_ambientes, b.similitud_titulo_jaccard,
          b.es_terreno_lote_flag::INT AS es_terreno_lote,
          abs(x.dormitorios - y.dormitorios)::DOUBLE AS dif_dormitorios,
          CASE WHEN x.superficie_cubierta_m2 IS NULL OR y.superficie_cubierta_m2 IS NULL THEN NULL
               ELSE abs(x.superficie_cubierta_m2 - y.superficie_cubierta_m2)
                    / nullif(greatest(x.superficie_cubierta_m2, y.superficie_cubierta_m2), 0) END AS ratio_dif_sup_cubierta,
          CASE WHEN b.distancia_metros IS NULL THEN NULL ELSE (b.distancia_metros = 0)::INT END AS distancia_cero,
          abs(date_diff('day', x.fecha_alta, y.fecha_alta))::DOUBLE AS dias_entre_altas,
          ln(1 + coalesce((x.precio_usd_normalizado + y.precio_usd_normalizado) / 2,
                          x.precio_usd_normalizado, y.precio_usd_normalizado)) AS precio_log,
          (b.fuente_a <= b.fuente_b)::INT AS _orden,
          CASE WHEN b.fuente_a <= b.fuente_b THEN b.fuente_a || '+' || b.fuente_b
               ELSE b.fuente_b || '+' || b.fuente_a END AS par_fuentes,
          x.tipo_propiedad AS tipo_propiedad,
          ((x.precio_usd_normalizado IS NULL)::INT + (x.superficie_total_m2 IS NULL)::INT + (x.ambientes IS NULL)::INT
             + (x.latitud IS NULL)::INT + (y.precio_usd_normalizado IS NULL)::INT + (y.superficie_total_m2 IS NULL)::INT
             + (y.ambientes IS NULL)::INT + (y.latitud IS NULL)::INT)::DOUBLE AS n_faltantes_total,
          greatest((x.precio_usd_normalizado IS NULL)::INT + (x.superficie_total_m2 IS NULL)::INT + (x.ambientes IS NULL)::INT + (x.latitud IS NULL)::INT,
                   (y.precio_usd_normalizado IS NULL)::INT + (y.superficie_total_m2 IS NULL)::INT + (y.ambientes IS NULL)::INT + (y.latitud IS NULL)::INT)::DOUBLE AS n_faltantes_max,
          p.inm_n_avisos_previos_min, p.inm_n_avisos_previos_max, p.inm_republ_previas_min, p.inm_republ_previas_max,
          p.inm_republ_90d_max, p.zona_densidad_bloque, p.grado_candidatos_min, p.grado_candidatos_max,
          b.a AS surrogate_aviso_a, b.b AS surrogate_aviso_b,
          x.id_grupo_propiedad AS grupo_a, y.id_grupo_propiedad AS grupo_b
        FROM base b JOIN av x ON x.surrogate_aviso_id = b.a JOIN av y ON y.surrogate_aviso_id = b.b
        LEFT JOIN por_par p USING (id_par)""").df()
    con.close()
    return df.drop(columns=["_orden"]).set_index("id_par").loc[list(dict.fromkeys(id_pares))]
