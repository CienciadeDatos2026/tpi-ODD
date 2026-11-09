"""Módulo de bloqueo inteligente, deduplicación y generación de pares candidatos.

Implementa bloqueo espacial fino sin efecto de borde (anti-boundary effect),
tolerancias continuas de superficie y ambientes en predicados WHERE, y reglas
estrictas para terrenos/lotes y unidades dentro del mismo edificio.
"""

from pathlib import Path
import duckdb


def build_avisos_unificados(con: duckdb.DuckDBPyConnection, silver_dir: Path, gold_dir: Path) -> int:
    """Construye la vista canónica de avisos unificados enriquecida con datos de inmobiliaria."""
    silver_avisos_pq = (silver_dir / "silver_avisos.parquet").as_posix()
    silver_inm_pq = (silver_dir / "silver_inmobiliarias.parquet").as_posix()
    out_pq = (gold_dir / "avisos_unificados.parquet").as_posix()

    query = f"""
        CREATE OR REPLACE TEMPORARY TABLE t_avisos_unificados AS
        WITH base AS (
            SELECT 
                a.surrogate_aviso_id,
                a.id_origen,
                a.fuente_origen,
                a.id_inmobiliaria,
                COALESCE(i.razon_social, a.nombre_inmobiliaria) AS razon_social_inmobiliaria,
                i.plan AS plan_inmobiliaria,
                a.tipo_propiedad,
                a.tipo_operacion,
                a.precio_usd_normalizado,
                a.superficie_total_m2,
                a.superficie_cubierta_m2,
                a.ambientes,
                a.dormitorios,
                a.latitud,
                a.longitud,
                a.provincia_norm,
                a.localidad_norm,
                a.barrio_norm,
                a.direccion_limpia,
                a.titulo_limpio,
                a.descripcion_limpia,
                a.fecha_alta,
                a.fecha_baja,
                a.es_activo,
                -- Clave de bloqueo espacial fina sin boundary de superficie
                (
                    a.tipo_operacion || ':' || 
                    a.tipo_propiedad || ':' || 
                    COALESCE(a.provincia_norm, 'SIN_PROV') || ':' || 
                    COALESCE(a.localidad_norm, 'SIN_LOC') || ':' || 
                    CASE 
                        WHEN a.barrio_norm IS NOT NULL THEN a.barrio_norm
                        WHEN a.latitud IS NOT NULL AND a.longitud IS NOT NULL THEN ROUND(a.latitud, 2)::VARCHAR || '_' || ROUND(a.longitud, 2)::VARCHAR
                        WHEN a.direccion_limpia IS NOT NULL THEN 'DIR:' || a.direccion_limpia
                        ELSE 'ISOLATED:' || a.surrogate_aviso_id
                    END
                ) AS id_bloque_espacial,
                -- Agrupamiento base V1 determinístico
                sha256(
                    a.tipo_operacion || ':' || 
                    a.tipo_propiedad || ':' || 
                    COALESCE(a.provincia_norm, 'SIN_PROV') || ':' || 
                    COALESCE(a.localidad_norm, 'SIN_LOC') || ':' || 
                    CASE 
                        WHEN a.barrio_norm IS NOT NULL THEN a.barrio_norm
                        WHEN a.latitud IS NOT NULL AND a.longitud IS NOT NULL THEN ROUND(a.latitud, 2)::VARCHAR || '_' || ROUND(a.longitud, 2)::VARCHAR
                        WHEN a.direccion_limpia IS NOT NULL THEN 'DIR:' || a.direccion_limpia
                        ELSE 'ISOLATED:' || a.surrogate_aviso_id
                    END || ':' ||
                    COALESCE(ROUND(a.superficie_total_m2)::VARCHAR, '0') || ':' ||
                    COALESCE(a.ambientes::VARCHAR, '0')
                ) AS id_grupo_propiedad
            FROM read_parquet('{silver_avisos_pq}') a
            LEFT JOIN read_parquet('{silver_inm_pq}') i ON a.id_inmobiliaria = i.id_inmobiliaria
        )
        SELECT 
            b.*,
            (ROW_NUMBER() OVER(
                PARTITION BY b.id_grupo_propiedad 
                ORDER BY b.es_activo DESC, b.fecha_alta ASC, b.surrogate_aviso_id ASC
            ) = 1) AS propiedad_canonica_flag,
            CASE 
                WHEN COUNT(*) OVER(PARTITION BY b.id_grupo_propiedad) = 1 THEN 'no_unificar'
                ELSE 'revision_humana'
            END AS zona_decision
        FROM base b;

        COPY t_avisos_unificados TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """
    con.execute(query)
    count = con.execute("SELECT COUNT(*) FROM t_avisos_unificados").fetchone()[0]
    return count


def build_pares_candidatos(con: duckdb.DuckDBPyConnection, gold_dir: Path) -> int:
    """Genera la tabla de pares candidatos aplicando bloqueo anti-boundary effect y reglas de negocio."""
    unificados_pq = (gold_dir / "avisos_unificados.parquet").as_posix()
    out_pq = (gold_dir / "pares_candidatos.parquet").as_posix()

    has_mem_table = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 't_avisos_unificados'").fetchone()[0] > 0
    src_table = "t_avisos_unificados" if has_mem_table else f"read_parquet('{unificados_pq}')"

    query = f"""
        CREATE OR REPLACE TEMPORARY VIEW v_pares_candidatos_stage AS
        WITH pairs_base AS (
            SELECT 
                a.surrogate_aviso_id AS surrogate_aviso_a,
                b.surrogate_aviso_id AS surrogate_aviso_b,
                a.fuente_origen AS fuente_a,
                b.fuente_origen AS fuente_b,
                (a.fuente_origen != b.fuente_origen) AS es_cruce_interfuente,
                (a.id_inmobiliaria IS NOT NULL AND a.id_inmobiliaria = b.id_inmobiliaria) AS misma_inmobiliaria_flag,
                a.tipo_propiedad,
                a.precio_usd_normalizado AS p_a,
                b.precio_usd_normalizado AS p_b,
                a.superficie_total_m2 AS s_a,
                b.superficie_total_m2 AS s_b,
                a.ambientes AS amb_a,
                b.ambientes AS amb_b,
                a.direccion_limpia AS dir_a,
                b.direccion_limpia AS dir_b,
                a.titulo_limpio AS tit_a,
                b.titulo_limpio AS tit_b,
                -- Distancia geodésica Haversine en metros (calculada una sola vez)
                CASE 
                    WHEN a.latitud IS NOT NULL AND b.latitud IS NOT NULL AND a.longitud IS NOT NULL AND b.longitud IS NOT NULL THEN
                        ROUND(2 * 6371000 * asin(sqrt(
                            sin(radians(a.latitud - b.latitud) / 2) ^ 2 +
                            cos(radians(a.latitud)) * cos(radians(b.latitud)) * sin(radians(a.longitud - b.longitud) / 2) ^ 2
                        )), 2)
                    ELSE NULL 
                END AS distancia_metros
            FROM {src_table} a
            JOIN {src_table} b 
                ON a.id_bloque_espacial = b.id_bloque_espacial
                AND a.surrogate_aviso_id < b.surrogate_aviso_id
                AND a.tipo_propiedad != 'otro'
                AND b.tipo_propiedad != 'otro'
                -- 1. Superposición temporal de vigencia (aviso activo o períodos concurrentes)
                AND a.fecha_alta <= COALESCE(b.fecha_baja, '2026-07-31'::DATE)
                AND b.fecha_alta <= COALESCE(a.fecha_baja, '2026-07-31'::DATE)
                -- 2. Condición continua de superficie (tolerancia <= 15% o ambas nulas)
                AND (
                    (a.superficie_total_m2 IS NULL AND b.superficie_total_m2 IS NULL)
                    OR (
                        a.superficie_total_m2 IS NOT NULL AND b.superficie_total_m2 IS NOT NULL
                        AND ABS(a.superficie_total_m2 - b.superficie_total_m2) / GREATEST(a.superficie_total_m2, b.superficie_total_m2) <= 0.15
                    )
                )
                -- 3. Condición continua de ambientes (diferencia <= 1 o ambas nulas)
                AND (
                    (a.ambientes IS NULL AND b.ambientes IS NULL)
                    OR (
                        a.ambientes IS NOT NULL AND b.ambientes IS NOT NULL
                        AND ABS(a.ambientes - b.ambientes) <= 1
                    )
                )
                -- 4. Radio geográfico si ambos tienen coordenadas (<= 250m)
                AND (
                    a.latitud IS NULL OR b.latitud IS NULL OR
                    2 * 6371000 * asin(sqrt(
                        sin(radians(a.latitud - b.latitud) / 2) ^ 2 +
                        cos(radians(a.latitud)) * cos(radians(b.latitud)) * sin(radians(a.longitud - b.longitud) / 2) ^ 2
                    )) <= 250
                )
        ),
        scored AS (
            SELECT 
                surrogate_aviso_a,
                surrogate_aviso_b,
                fuente_a,
                fuente_b,
                es_cruce_interfuente,
                misma_inmobiliaria_flag,
                distancia_metros,
                -- Diferencia de precio relativa
                CASE 
                    WHEN p_a IS NOT NULL AND p_b IS NOT NULL AND GREATEST(p_a, p_b) > 0 THEN
                        ROUND(ABS(p_a - p_b) / GREATEST(p_a, p_b), 4)
                    ELSE NULL 
                END AS ratio_dif_precio,
                -- Diferencia de superficie relativa
                CASE 
                    WHEN s_a IS NOT NULL AND s_b IS NOT NULL AND GREATEST(s_a, s_b) > 0 THEN
                        ROUND(ABS(s_a - s_b) / GREATEST(s_a, s_b), 4)
                    ELSE 0.0 
                END AS ratio_dif_superficie,
                -- Diferencia de ambientes
                ABS(COALESCE(amb_a, 0) - COALESCE(amb_b, 0)) AS dif_ambientes,
                -- Similitud Jaccard de títulos
                COALESCE(jaccard(tit_a, tit_b), 0.0) AS similitud_titulo_jaccard,
                -- Detección de departamentos distintos en el mismo edificio (ej. "3° A" vs. "5° B")
                COALESCE((
                    (dir_a IS NOT NULL AND dir_b IS NOT NULL AND dir_a = dir_b)
                    AND (
                        regexp_extract(tit_a, '(\\d+)\\s*(piso|°|º|ambientes)', 1) != 
                        regexp_extract(tit_b, '(\\d+)\\s*(piso|°|º|ambientes)', 1)
                    )
                ), FALSE) AS mismo_edificio_distinto_depto,
                -- Regla de lotes y terrenos
                (tipo_propiedad IN ('terreno', 'lote')) AS es_terreno_lote_flag,
                -- Ponderación global multicriterio de similitud [0.0 - 1.0]
                ROUND(
                    (0.30 * (1.0 - (CASE WHEN s_a IS NOT NULL AND s_b IS NOT NULL AND GREATEST(s_a, s_b) > 0 THEN ROUND(ABS(s_a - s_b) / GREATEST(s_a, s_b), 4) ELSE 0.0 END))) +
                    (0.25 * (1.0 - LEAST(COALESCE((CASE WHEN p_a IS NOT NULL AND p_b IS NOT NULL AND GREATEST(p_a, p_b) > 0 THEN ROUND(ABS(p_a - p_b) / GREATEST(p_a, p_b), 4) ELSE NULL END), 0.20), 1.0))) +
                    (0.15 * (CASE WHEN ABS(COALESCE(amb_a, 0) - COALESCE(amb_b, 0)) = 0 THEN 1.0 ELSE 0.5 END)) +
                    (0.15 * (CASE WHEN distancia_metros IS NOT NULL THEN GREATEST(0.0, 1.0 - (distancia_metros / 250.0)) ELSE 0.70 END)) +
                    (0.15 * COALESCE(jaccard(tit_a, tit_b), 0.0))
                , 4) AS score_similitud_global
            FROM pairs_base
        )
        SELECT 
            sha256(surrogate_aviso_a || ':' || surrogate_aviso_b) AS id_par,
            surrogate_aviso_a,
            surrogate_aviso_b,
            fuente_a,
            fuente_b,
            es_cruce_interfuente,
            misma_inmobiliaria_flag,
            distancia_metros,
            ratio_dif_precio,
            ratio_dif_superficie,
            dif_ambientes,
            similitud_titulo_jaccard,
            score_similitud_global,
            mismo_edificio_distinto_depto,
            es_terreno_lote_flag,
            -- Regla de negocio: Lotes y Unidades distintas NUNCA se unifican automáticamente
            CASE 
                WHEN es_terreno_lote_flag OR mismo_edificio_distinto_depto THEN
                    CASE WHEN score_similitud_global >= 0.70 THEN 'revision_humana' ELSE 'descarte' END
                -- E1: todas las sugerencias requieren revisión hasta validar los umbrales.
                WHEN score_similitud_global >= 0.90 AND (distancia_metros IS NULL OR distancia_metros <= 50) THEN 'revision_humana'
                WHEN score_similitud_global >= 0.70 THEN 'revision_humana'
                ELSE 'descarte'
            END AS zona_decision
        FROM scored
        WHERE score_similitud_global >= 0.70;

        COPY v_pares_candidatos_stage TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """
    con.execute(query)
    count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_pq}')").fetchone()[0]
    return count
