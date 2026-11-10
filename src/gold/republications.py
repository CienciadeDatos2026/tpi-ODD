"""Eventos de republicación reconstruidos desde el historial de publicación.

Una republicación es un hecho registrado: el MISMO aviso (mismo código) se da de baja y
vuelve a darse de alta. Se detecta como un par consecutivo baja -> alta en la línea de
tiempo de cada aviso. No se infiere nada por similitud entre avisos distintos: ese caso
(la misma propiedad con otro código) queda para una tabla de candidatos aparte.

Decisiones:
- Se guardan todas las republicaciones, sin tope de días. La ventana provisoria de
  30 días de la ficha es la columna `dentro_ventana_30d`, que se puede reinterpretar.
- No se calcula ningún flag de "sospecha" ni de "motivo legítimo" por precio: en el
  historial el precio previo a la baja casi nunca está disponible. Se informa el
  motivo de baja declarado y el precio cuando existe.
- Una baja y un alta del mismo día se ordenan como alta -> baja (vida normal del aviso),
  por lo que nunca forman una republicación.
"""

from pathlib import Path
import duckdb


def build_eventos_republicacion(con: duckdb.DuckDBPyConnection, silver_dir: Path, gold_dir: Path) -> int:
    """Genera eventos_republicacion.parquet y devuelve la cantidad de eventos."""
    hist_pq = (silver_dir / "silver_historial_eventos.parquet").as_posix()
    unificados_pq = (gold_dir / "avisos_unificados.parquet").as_posix()
    out_pq = (gold_dir / "eventos_republicacion.parquet").as_posix()

    has_mem_table = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 't_avisos_unificados'"
    ).fetchone()[0] > 0
    src_table = "t_avisos_unificados" if has_mem_table else f"read_parquet('{unificados_pq}')"

    query = f"""
        CREATE OR REPLACE TEMPORARY VIEW v_republicaciones_stage AS
        WITH eventos AS (
            SELECT
                surrogate_aviso_id, fecha_evento, tipo_evento, id_evento, motivo_baja, moneda, precio_nuevo,
                CASE tipo_evento WHEN 'alta' THEN 0 WHEN 'cambio de precio' THEN 1 ELSE 2 END AS orden_dia
            FROM read_parquet('{hist_pq}')
            WHERE fecha_evento IS NOT NULL AND tipo_evento IN ('alta', 'baja', 'cambio de precio')
        ),
        con_precio_vigente AS (
            SELECT *,
                LAST_VALUE(precio_nuevo IGNORE NULLS) OVER w AS precio_vigente,
                LAST_VALUE(CASE WHEN precio_nuevo IS NOT NULL THEN moneda END IGNORE NULLS) OVER w AS moneda_vigente
            FROM eventos
            WINDOW w AS (PARTITION BY surrogate_aviso_id
                         ORDER BY fecha_evento, orden_dia, id_evento
                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        ),
        altas_bajas AS (
            SELECT *,
                LEAD(tipo_evento)  OVER w AS sig_tipo,
                LEAD(fecha_evento) OVER w AS sig_fecha,
                LEAD(precio_nuevo) OVER w AS sig_precio,
                LEAD(moneda)       OVER w AS sig_moneda
            FROM con_precio_vigente
            WHERE tipo_evento IN ('alta', 'baja')
            WINDOW w AS (PARTITION BY surrogate_aviso_id ORDER BY fecha_evento, orden_dia, id_evento)
        ),
        secuencias AS (
            SELECT
                surrogate_aviso_id,
                fecha_evento AS fecha_baja_anterior,
                sig_fecha AS fecha_alta_nuevo,
                CAST(date_diff('day', fecha_evento, sig_fecha) AS BIGINT) AS dias_transcurridos,
                motivo_baja AS motivo_baja_declarado,
                precio_vigente AS precio_previo_baja,
                sig_precio AS precio_alta_nuevo,
                sig_moneda AS moneda_alta_nuevo,
                moneda_vigente AS moneda_previa
            FROM altas_bajas
            WHERE tipo_evento = 'baja' AND sig_tipo = 'alta'
        )
        SELECT
            sha256(s.surrogate_aviso_id || ':' || s.fecha_baja_anterior::VARCHAR || ':' || s.fecha_alta_nuevo::VARCHAR) AS id_republicacion,
            u.id_inmobiliaria,
            u.razon_social_inmobiliaria AS nombre_inmobiliaria,
            s.surrogate_aviso_id,
            u.id_origen AS id_aviso_origen,
            u.fuente_origen,
            s.fecha_baja_anterior,
            s.fecha_alta_nuevo,
            s.dias_transcurridos,
            (s.dias_transcurridos <= 30) AS dentro_ventana_30d,
            s.motivo_baja_declarado,
            s.precio_previo_baja,
            s.precio_alta_nuevo,
            s.moneda_alta_nuevo AS moneda_historial,
            CASE
                WHEN s.precio_previo_baja IS NOT NULL AND s.precio_previo_baja > 0 AND s.precio_alta_nuevo IS NOT NULL
                     AND s.moneda_previa = s.moneda_alta_nuevo
                THEN ROUND((s.precio_alta_nuevo - s.precio_previo_baja) / s.precio_previo_baja, 4)
            END AS pct_variacion_precio,
            'historial_mismo_codigo' AS tipo_evidencia,
            (
                'Aviso ' || u.id_origen || ' (' || u.fuente_origen || ') de la inmobiliaria '
                || COALESCE(u.id_inmobiliaria, 'sin dato')
                || COALESCE(' (' || u.razon_social_inmobiliaria || ')', '')
                || ': el historial registra una baja el ' || s.fecha_baja_anterior::VARCHAR
                || ' (motivo declarado: ' || COALESCE(s.motivo_baja_declarado, 'sin dato') || ')'
                || ' y una nueva alta el ' || s.fecha_alta_nuevo::VARCHAR
                || ' (' || s.dias_transcurridos::VARCHAR || ' días después). '
                || CASE WHEN s.dias_transcurridos <= 30
                        THEN 'Está dentro de la ventana provisoria de 30 días. '
                        ELSE 'Supera la ventana provisoria de 30 días. ' END
                || 'Es un hecho registrado en el historial; por sí solo no prueba intención de aparentar novedad.'
            ) AS evidencia_auditable
        FROM secuencias s
        JOIN {src_table} u ON u.surrogate_aviso_id = s.surrogate_aviso_id;

        COPY v_republicaciones_stage TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """
    con.execute(query)
    return con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_pq}')").fetchone()[0]
