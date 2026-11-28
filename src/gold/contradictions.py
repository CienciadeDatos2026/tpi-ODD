"""Módulo de detección y auditoría de contradicciones entre ficha estructurada y texto libre.

Aplica expresiones regulares sobre títulos y descripciones para contrastar ambientes,
dormitorios, superficies y precios faltantes explícitos en el texto, tipificando
el nivel de severidad para el equipo de calidad y auditoría legal.
"""

from pathlib import Path
import duckdb


def build_flags_contradiccion(con: duckdb.DuckDBPyConnection, gold_dir: Path) -> int:
    """Extrae afirmaciones textuales y detecta contradicciones contra la ficha estructurada."""
    unificados_pq = (gold_dir / "avisos_unificados.parquet").as_posix()
    out_pq = (gold_dir / "flags_contradiccion.parquet").as_posix()

    has_mem_table = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 't_avisos_unificados'").fetchone()[0] > 0
    src_table = "t_avisos_unificados" if has_mem_table else f"read_parquet('{unificados_pq}')"

    query = f"""
        CREATE OR REPLACE TEMPORARY VIEW v_contradicciones_stage AS
        WITH 
        -- 1. Contradicción de Ambientes (Ficha vs. Título/Descripción)
        contra_amb AS (
            SELECT 
                surrogate_aviso_id,
                id_origen,
                fuente_origen,
                id_inmobiliaria,
                'CONTRADICCION_AMBIENTES' AS tipo_contradiccion,
                'ambientes' AS campo_estructurado,
                ambientes::VARCHAR AS valor_estructurado,
                txt_amb::VARCHAR AS valor_detectado_texto,
                ('Ficha declara ' || ambientes::VARCHAR || ' amb, pero texto indica: "' || fragmento || '"') AS fragmento_evidencia,
                'ALTA' AS nivel_severidad,
                TRUE AS requiere_revision_humana
            FROM (
                SELECT 
                    surrogate_aviso_id, id_origen, fuente_origen, id_inmobiliaria, ambientes,
                    TRY_CAST(regexp_extract(titulo_limpio, '(\\d+)\\s*(amb|ambiente)', 1) AS BIGINT) AS txt_amb,
                    regexp_extract(titulo_limpio, '.{{0,20}}\\d+\\s*(amb|ambiente).{{0,20}}', 0) AS fragmento
                FROM {src_table}
                WHERE ambientes IS NOT NULL
                  AND regexp_extract(titulo_limpio, '(\\d+)\\s*(amb|ambiente)', 1) != ''
            ) t
            WHERE txt_amb IS NOT NULL AND txt_amb != ambientes
        ),

        -- 2. Contradicción de Dormitorios (Ficha vs. Título/Descripción)
        contra_dorm AS (
            SELECT 
                surrogate_aviso_id,
                id_origen,
                fuente_origen,
                id_inmobiliaria,
                'CONTRADICCION_DORMITORIOS' AS tipo_contradiccion,
                'dormitorios' AS campo_estructurado,
                dormitorios::VARCHAR AS valor_estructurado,
                txt_dorm::VARCHAR AS valor_detectado_texto,
                ('Ficha declara ' || dormitorios::VARCHAR || ' dorm, pero texto indica: "' || fragmento || '"') AS fragmento_evidencia,
                'MEDIA' AS nivel_severidad,
                TRUE AS requiere_revision_humana
            FROM (
                SELECT 
                    surrogate_aviso_id, id_origen, fuente_origen, id_inmobiliaria, dormitorios,
                    TRY_CAST(regexp_extract(titulo_limpio, '(\\d+)\\s*(dorm|dormitorio|habitacion)', 1) AS BIGINT) AS txt_dorm,
                    regexp_extract(titulo_limpio, '.{{0,20}}\\d+\\s*(dorm|dormitorio|habitacion).{{0,20}}', 0) AS fragmento
                FROM {src_table}
                WHERE dormitorios IS NOT NULL
                  AND regexp_extract(titulo_limpio, '(\\d+)\\s*(dorm|dormitorio|habitacion)', 1) != ''
            ) t
            WHERE txt_dorm IS NOT NULL AND txt_dorm != dormitorios
        ),

        -- 3. Superficie Cubierta Inconsistente (Cubierta > Total)
        contra_sup AS (
            SELECT 
                surrogate_aviso_id,
                id_origen,
                fuente_origen,
                id_inmobiliaria,
                'SUPERFICIE_INCONSISTENTE' AS tipo_contradiccion,
                'superficie_cubierta_m2' AS campo_estructurado,
                superficie_cubierta_m2::VARCHAR AS valor_estructurado,
                superficie_total_m2::VARCHAR AS valor_detectado_texto,
                ('Superficie cubierta (' || superficie_cubierta_m2::VARCHAR || ' m2) supera a la total (' || superficie_total_m2::VARCHAR || ' m2)') AS fragmento_evidencia,
                'ALTA' AS nivel_severidad,
                TRUE AS requiere_revision_humana
            FROM {src_table}
            WHERE superficie_cubierta_m2 IS NOT NULL 
              AND superficie_total_m2 IS NOT NULL 
              AND superficie_cubierta_m2 > superficie_total_m2
        ),

        -- 4. Precio Faltante en Ficha con Importe Explícito en Texto
        contra_precio AS (
            SELECT 
                surrogate_aviso_id,
                id_origen,
                fuente_origen,
                id_inmobiliaria,
                'PRECIO_TEXTUAL_FALTANTE' AS tipo_contradiccion,
                'precio' AS campo_estructurado,
                'NULL / 0' AS valor_estructurado,
                txt_precio AS valor_detectado_texto,
                ('Ficha sin precio, pero texto explicita: "' || fragmento || '"') AS fragmento_evidencia,
                'ALTA' AS nivel_severidad,
                TRUE AS requiere_revision_humana
            FROM (
                SELECT 
                    surrogate_aviso_id, id_origen, fuente_origen, id_inmobiliaria,
                    regexp_extract(titulo_limpio, '(usd|u\\$s|\\$)\\s*([0-9]{{2,3}}(?:\\.[0-9]{{3}})+|[0-9]{{4,8}})', 0) AS txt_precio,
                    regexp_extract(titulo_limpio, '.{{0,20}}(usd|u\\$s|\\$)\\s*([0-9]{{2,3}}(?:\\.[0-9]{{3}})+|[0-9]{{4,8}}).{{0,20}}', 0) AS fragmento
                FROM {src_table}
                WHERE (precio_usd_normalizado IS NULL OR precio_usd_normalizado = 0)
                  AND regexp_extract(titulo_limpio, '(usd|u\\$s|\\$)\\s*([0-9]{{2,3}}(?:\\.[0-9]{{3}})+|[0-9]{{4,8}})', 0) != ''
            ) t
        ),

        -- 5. Contradicción de Tipo de Operación (Venta en ficha vs. Alquiler Temporal en texto)
        contra_op AS (
            SELECT 
                surrogate_aviso_id,
                id_origen,
                fuente_origen,
                id_inmobiliaria,
                'CONTRADICCION_OPERACION' AS tipo_contradiccion,
                'tipo_operacion' AS campo_estructurado,
                tipo_operacion AS valor_estructurado,
                'alquiler_temporal' AS valor_detectado_texto,
                ('Ficha declara venta, pero texto menciona: "' || fragmento || '"') AS fragmento_evidencia,
                'ALTA' AS nivel_severidad,
                TRUE AS requiere_revision_humana
            FROM (
                SELECT 
                    surrogate_aviso_id, id_origen, fuente_origen, id_inmobiliaria, tipo_operacion,
                    regexp_extract(titulo_limpio, '.{{0,20}}(alquiler temporal|por dia|temporario|por semana).{{0,20}}', 0) AS fragmento
                FROM {src_table}
                WHERE tipo_operacion = 'venta'
                  AND regexp_extract(titulo_limpio, '(alquiler temporal|por dia|temporario|por semana)', 0) != ''
            ) t
        ),

        unificados_todos AS (
            SELECT * FROM contra_amb
            UNION ALL BY NAME
            SELECT * FROM contra_dorm
            UNION ALL BY NAME
            SELECT * FROM contra_sup
            UNION ALL BY NAME
            SELECT * FROM contra_precio
            UNION ALL BY NAME
            SELECT * FROM contra_op
        )
        SELECT 
            sha256(surrogate_aviso_id || ':' || tipo_contradiccion) AS id_contradiccion,
            surrogate_aviso_id,
            id_origen,
            fuente_origen,
            id_inmobiliaria,
            tipo_contradiccion,
            campo_estructurado,
            valor_estructurado,
            valor_detectado_texto,
            fragmento_evidencia,
            nivel_severidad,
            requiere_revision_humana
        FROM unificados_todos;

        COPY v_contradicciones_stage TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """
    con.execute(query)
    count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_pq}')").fetchone()[0]
    return count

