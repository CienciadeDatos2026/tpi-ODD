"""Módulo de detección y tipificación de secuencias temporales de republicación.

Identifica secuencias de baja y posterior alta de una misma inmobiliaria sobre
propiedades comparables en una ventana de tiempo <= 30 días, discriminando entre
maniobras para resetear antigüedad (mismo precio) y cambios comerciales legítimos.
"""

from pathlib import Path
import duckdb


def build_eventos_republicacion(con: duckdb.DuckDBPyConnection, gold_dir: Path) -> int:
    """Detecta secuencias de republicación temporal y genera eventos_republicacion.parquet."""
    unificados_pq = (gold_dir / "avisos_unificados.parquet").as_posix()
    out_pq = (gold_dir / "eventos_republicacion.parquet").as_posix()

    has_mem_table = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 't_avisos_unificados'").fetchone()[0] > 0
    src_table = "t_avisos_unificados" if has_mem_table else f"read_parquet('{unificados_pq}')"

    query = f"""
        CREATE OR REPLACE TEMPORARY VIEW v_republicaciones_stage AS
        WITH seq_base AS (
            SELECT 
                a.id_inmobiliaria,
                a.razon_social_inmobiliaria AS nombre_inmobiliaria,
                a.surrogate_aviso_id AS surrogate_aviso_anterior,
                b.surrogate_aviso_id AS surrogate_aviso_nuevo,
                a.id_origen AS id_aviso_anterior_origen,
                b.id_origen AS id_aviso_nuevo_origen,
                a.fecha_baja AS fecha_baja_anterior,
                b.fecha_alta AS fecha_alta_nuevo,
                CAST(b.fecha_alta - a.fecha_baja AS BIGINT) AS dias_transcurridos,
                a.precio_usd_normalizado AS precio_anterior_usd,
                b.precio_usd_normalizado AS precio_nuevo_usd,
                ROUND(b.precio_usd_normalizado - a.precio_usd_normalizado, 2) AS diferencia_precio_usd,
                CASE 
                    WHEN a.precio_usd_normalizado IS NOT NULL AND a.precio_usd_normalizado > 0 THEN
                        ROUND((b.precio_usd_normalizado - a.precio_usd_normalizado) / a.precio_usd_normalizado, 4)
                    ELSE NULL 
                END AS pct_variacion_precio,
                a.tipo_propiedad,
                a.localidad_norm,
                a.superficie_total_m2,
                a.ambientes
            FROM {src_table} a
            JOIN {src_table} b
                ON a.id_inmobiliaria = b.id_inmobiliaria
                AND a.id_bloque_espacial = b.id_bloque_espacial
                AND a.surrogate_aviso_id != b.surrogate_aviso_id
                AND a.fecha_baja IS NOT NULL
                AND b.fecha_alta >= a.fecha_baja
                AND (b.fecha_alta - a.fecha_baja) <= 30
                AND (
                    (a.superficie_total_m2 IS NULL AND b.superficie_total_m2 IS NULL)
                    OR (
                        a.superficie_total_m2 IS NOT NULL AND b.superficie_total_m2 IS NOT NULL
                        AND ABS(a.superficie_total_m2 - b.superficie_total_m2) / GREATEST(a.superficie_total_m2, b.superficie_total_m2) <= 0.05
                    )
                )
                AND (
                    (a.ambientes IS NULL AND b.ambientes IS NULL)
                    OR (
                        a.ambientes IS NOT NULL AND b.ambientes IS NOT NULL
                        AND a.ambientes = b.ambientes
                    )
                )
        )
        SELECT 
            sha256(surrogate_aviso_anterior || ':' || surrogate_aviso_nuevo) AS id_republicacion,
            id_inmobiliaria,
            nombre_inmobiliaria,
            surrogate_aviso_anterior,
            surrogate_aviso_nuevo,
            id_aviso_anterior_origen,
            id_aviso_nuevo_origen,
            fecha_baja_anterior,
            fecha_alta_nuevo,
            dias_transcurridos,
            precio_anterior_usd,
            precio_nuevo_usd,
            diferencia_precio_usd,
            pct_variacion_precio,
            'retiro_y_republicacion' AS motivo_baja_declarado,
            -- Flag sospechoso: variación <= 1% o idéntico precio
            (
                precio_anterior_usd IS NOT NULL AND precio_nuevo_usd IS NOT NULL 
                AND ABS(precio_nuevo_usd - precio_anterior_usd) / precio_anterior_usd <= 0.01
            ) AS republicacion_sospechosa_flag,
            -- Motivo comercial legítimo: cambio sustancial de precio (>= 5%)
            (
                precio_anterior_usd IS NOT NULL AND precio_nuevo_usd IS NOT NULL 
                AND ABS(precio_nuevo_usd - precio_anterior_usd) / precio_anterior_usd >= 0.05
            ) AS motivo_legitimo_flag,
            -- Evidencia narrativa auditable para el área legal
            (
                'Inmobiliaria ' || COALESCE(id_inmobiliaria, 'N/A') || ' (' || COALESCE(nombre_inmobiliaria, 'Sin nombre') || ') ' ||
                'dio de baja aviso ' || id_aviso_anterior_origen || ' el ' || fecha_baja_anterior::VARCHAR || ' ' ||
                'y dio de alta aviso ' || id_aviso_nuevo_origen || ' el ' || fecha_alta_nuevo::VARCHAR || ' (' || dias_transcurridos::VARCHAR || ' días). ' ||
                CASE 
                    WHEN ABS(COALESCE(diferencia_precio_usd, 0)) <= 1.0 THEN 'Precio idéntico (USD ' || COALESCE(precio_nuevo_usd::VARCHAR, 'N/A') || '). Presunto reseteo de antigüedad.'
                    ELSE 'Diferencia de precio: USD ' || COALESCE(diferencia_precio_usd::VARCHAR, '0') || ' (' || ROUND(COALESCE(pct_variacion_precio, 0) * 100, 1)::VARCHAR || '%).'
                END
            ) AS evidencia_auditable
        FROM seq_base;

        COPY v_republicaciones_stage TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """
    con.execute(query)
    count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_pq}')").fetchone()[0]
    return count
