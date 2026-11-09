"""Módulo de agregación mensual y KPIs por inmobiliaria (Pregunta 1 de gerencia).

Construye resumen_inmobiliaria_mes.parquet consolidando avisos activos, altas,
bajas, republicaciones sospechosas y legítimas, alertas de contradicción y el
flag explicito republico_mas_de_5_flag para respuesta a la gerencia y consultas Text-to-SQL.
"""

from pathlib import Path
import duckdb


def build_resumen_inmobiliaria_mes(con: duckdb.DuckDBPyConnection, silver_dir: Path, gold_dir: Path) -> int:
    """Construye la tabla resumen_inmobiliaria_mes.parquet."""
    unificados_pq = (gold_dir / "avisos_unificados.parquet").as_posix()
    repub_pq = (gold_dir / "eventos_republicacion.parquet").as_posix()
    contra_pq = (gold_dir / "flags_contradiccion.parquet").as_posix()
    inm_pq = (silver_dir / "silver_inmobiliarias.parquet").as_posix()
    out_pq = (gold_dir / "resumen_inmobiliaria_mes.parquet").as_posix()

    has_mem_table = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 't_avisos_unificados'").fetchone()[0] > 0
    src_table = "t_avisos_unificados" if has_mem_table else f"read_parquet('{unificados_pq}')"

    query = f"""
        CREATE OR REPLACE TEMPORARY VIEW v_resumen_inm_stage AS
        WITH 
        -- 1. Altas y bajas mensuales por inmobiliaria
        meses_actividad AS (
            SELECT 
                id_inmobiliaria,
                strftime(fecha_alta, '%Y-%m') AS anio_mes,
                SUM(altas) AS total_altas_mes,
                SUM(bajas) AS total_bajas_mes
            FROM (
                SELECT id_inmobiliaria, fecha_alta, 1 AS altas, 0 AS bajas
                FROM {src_table} WHERE fecha_alta <= DATE '2026-07-31'
                UNION ALL
                SELECT id_inmobiliaria, fecha_baja AS fecha_alta, 0 AS altas, 1 AS bajas
                FROM {src_table} WHERE fecha_baja <= DATE '2026-07-31'
            ) actividad
            WHERE id_inmobiliaria IS NOT NULL AND fecha_alta IS NOT NULL
            GROUP BY id_inmobiliaria, strftime(fecha_alta, '%Y-%m')
        ),

        stock_mes AS (
            SELECT a.id_inmobiliaria, m.anio_mes, count(*) AS activos
            FROM {src_table} a
            JOIN (SELECT DISTINCT anio_mes FROM meses_actividad) m
              ON a.fecha_alta <= LEAST(last_day(try_cast(m.anio_mes || '-01' AS DATE)), DATE '2026-07-31')
             AND (a.fecha_baja IS NULL OR a.fecha_baja > LEAST(last_day(try_cast(m.anio_mes || '-01' AS DATE)), DATE '2026-07-31'))
            GROUP BY a.id_inmobiliaria, m.anio_mes
        ),

        -- 2. Republicaciones agregadas por mes de alta del nuevo aviso
        repub_mes AS (
            SELECT 
                id_inmobiliaria,
                strftime(fecha_alta_nuevo, '%Y-%m') AS anio_mes,
                COUNT(DISTINCT CASE WHEN republicacion_sospechosa_flag THEN surrogate_aviso_nuevo END) AS rep_sospechosas,
                COUNT(DISTINCT CASE WHEN motivo_legitimo_flag THEN surrogate_aviso_nuevo END) AS rep_legitimas
            FROM read_parquet('{repub_pq}')
            WHERE id_inmobiliaria IS NOT NULL
            GROUP BY id_inmobiliaria, strftime(fecha_alta_nuevo, '%Y-%m')
        ),

        -- 3. Contradicciones mensuales
        contra_mes AS (
            SELECT 
                c.id_inmobiliaria,
                strftime(u.fecha_alta, '%Y-%m') AS anio_mes,
                COUNT(*) AS total_contradicciones
            FROM read_parquet('{contra_pq}') c
            JOIN {src_table} u ON c.surrogate_aviso_id = u.surrogate_aviso_id
            WHERE c.id_inmobiliaria IS NOT NULL AND u.fecha_alta IS NOT NULL
            GROUP BY c.id_inmobiliaria, strftime(u.fecha_alta, '%Y-%m')
        ),

        -- 4. Consolidado con padrón de inmobiliarias
        consolidado AS (
            SELECT 
                m.id_inmobiliaria,
                m.anio_mes,
                i.razon_social,
                i.provincia,
                i.plan,
                -- Estimación de activos como altas acumuladas no dadas de baja
                COALESCE(s.activos, 0) AS total_avisos_activos,
                m.total_altas_mes,
                m.total_bajas_mes,
                COALESCE(r.rep_sospechosas, 0) AS republicaciones_sospechosas,
                COALESCE(r.rep_legitimas, 0) AS republicaciones_legitimas,
                COALESCE(c.total_contradicciones, 0) AS total_alertas_contradiccion
            FROM meses_actividad m
            LEFT JOIN read_parquet('{inm_pq}') i ON m.id_inmobiliaria = i.id_inmobiliaria
            LEFT JOIN repub_mes r ON m.id_inmobiliaria = r.id_inmobiliaria AND m.anio_mes = r.anio_mes
            LEFT JOIN contra_mes c ON m.id_inmobiliaria = c.id_inmobiliaria AND m.anio_mes = c.anio_mes
            LEFT JOIN stock_mes s ON m.id_inmobiliaria = s.id_inmobiliaria AND m.anio_mes = s.anio_mes
        )
        SELECT 
            id_inmobiliaria,
            anio_mes,
            razon_social,
            provincia,
            plan,
            total_avisos_activos,
            total_altas_mes,
            total_bajas_mes,
            republicaciones_sospechosas,
            republicaciones_legitimas,
            -- RESPUESTA A LA PREGUNTA 1 DE GERENCIA:
            (republicaciones_sospechosas > 5) AS republico_mas_de_5_flag,
            total_alertas_contradiccion,
            -- Índice de calidad del catálogo [0.0 - 100.0]%
            ROUND(GREATEST(0.0, 100.0 - (
                (republicaciones_sospechosas * 4.0 + total_alertas_contradiccion * 2.0) / 
                GREATEST(total_altas_mes, 1) * 100.0
            )), 2) AS indice_calidad_catalogo,
            -- Nivel de riesgo para el área legal
            CASE 
                WHEN republicaciones_sospechosas > 5 THEN 'ALTO'
                WHEN republicaciones_sospechosas >= 2 OR total_alertas_contradiccion >= 5 THEN 'MEDIO'
                ELSE 'BAJO'
            END AS nivel_riesgo_sancion
        FROM consolidado;

        COPY v_resumen_inm_stage TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """
    con.execute(query)
    count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_pq}')").fetchone()[0]
    return count

