"""Normalización Silver del historial de publicación (alta, baja y cambio de precio).

Reglas de esta capa:
- La clave sustituta usa el mismo prefijo de fuente que `silver_avisos`: los códigos
  `FD-` y `FI-` pertenecen al feed. Antes `FI-` caía en "catalogo" y 265 mil eventos
  quedaban sin enlazar con su aviso.
- Una alta o una baja repetida el mismo día para el mismo aviso es un registro
  duplicado, no un evento nuevo: se conserva el primero (menor `id_evento`).
  Si los duplicados traían precios distintos se marca `precio_conflicto_flag`.
- Los cambios de precio no se deduplican: dos cambios el mismo día pueden ser reales.
"""

from pathlib import Path
from typing import Dict
import duckdb


def build_silver_historial(con: duckdb.DuckDBPyConnection, bronze_dir: Path, silver_dir: Path) -> Dict[str, int]:
    """Genera silver_historial_eventos.parquet desde Bronze y devuelve conteos de control."""
    hist_bronze_pq = (bronze_dir / "bronze_historial_publicacion.parquet").as_posix()
    hist_pq = (silver_dir / "silver_historial_eventos.parquet").as_posix()

    con.execute(f"""
        COPY (
            WITH raw_h AS (
                SELECT
                    id_evento::VARCHAR AS id_evento,
                    trim(id_aviso)::VARCHAR AS id_aviso,
                    lower(trim(tipo_evento)) AS tipo_evento,
                    precio_anterior AS p_ant_raw,
                    precio_nuevo AS p_nue_raw,
                    upper(trim(moneda)) AS moneda,
                    trim(motivo_baja) AS motivo_baja,
                    replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(
                        lower(fecha),
                        '-ene-', '-01-'),
                        '-feb-', '-02-'),
                        '-mar-', '-03-'),
                        '-abr-', '-04-'),
                        '-may-', '-05-'),
                        '-jun-', '-06-'),
                        '-jul-', '-07-'),
                        '-ago-', '-08-'),
                        '-sep-', '-09-'),
                        '-set-', '-09-'),
                        '-oct-', '-10-'),
                        '-nov-', '-11-'),
                        '-dic-', '-12-'
                    ) AS f_trans
                FROM read_parquet('{hist_bronze_pq}')
            ),
            norm AS (
                SELECT
                    id_evento,
                    sha256(
                        CASE
                            WHEN id_aviso LIKE 'FD-%' OR id_aviso LIKE 'FI-%' THEN 'feed:'
                            WHEN id_aviso LIKE 'NEA-%' THEN 'red_nea:'
                            ELSE 'catalogo:'
                        END || id_aviso
                    ) AS surrogate_aviso_id,
                    id_aviso AS id_aviso_origen,
                    CAST(COALESCE(
                        TRY_CAST(f_trans AS DATE),
                        TRY_STRPTIME(f_trans, '%d/%m/%Y'),
                        TRY_STRPTIME(f_trans, '%d-%m-%Y'),
                        TRY_STRPTIME(f_trans, '%Y-%m-%d')
                    ) AS DATE) AS fecha_evento,
                    tipo_evento,
                    COALESCE(TRY_CAST(p_ant_raw AS DOUBLE), TRY_CAST(replace(replace(p_ant_raw, '.', ''), ',', '.') AS DOUBLE)) AS precio_anterior,
                    COALESCE(TRY_CAST(p_nue_raw AS DOUBLE), TRY_CAST(replace(replace(p_nue_raw, '.', ''), ',', '.') AS DOUBLE)) AS precio_nuevo,
                    moneda,
                    motivo_baja
                FROM raw_h
            ),
            ranked AS (
                SELECT *,
                    ROW_NUMBER() OVER (PARTITION BY surrogate_aviso_id, fecha_evento, tipo_evento ORDER BY id_evento) AS rn,
                    COUNT(*) OVER (PARTITION BY surrogate_aviso_id, fecha_evento, tipo_evento) AS n_iguales,
                    MIN(precio_nuevo) OVER (PARTITION BY surrogate_aviso_id, fecha_evento, tipo_evento) AS p_min,
                    MAX(precio_nuevo) OVER (PARTITION BY surrogate_aviso_id, fecha_evento, tipo_evento) AS p_max
                FROM norm
            )
            SELECT
                id_evento, surrogate_aviso_id, id_aviso_origen, fecha_evento, tipo_evento,
                precio_anterior, precio_nuevo, moneda, motivo_baja,
                (tipo_evento IN ('alta', 'baja') AND n_iguales > 1 AND p_min <> p_max) AS precio_conflicto_flag
            FROM ranked
            WHERE tipo_evento NOT IN ('alta', 'baja') OR fecha_evento IS NULL OR rn = 1
        ) TO '{hist_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """)

    n_bronze = con.execute(f"SELECT COUNT(*) FROM read_parquet('{hist_bronze_pq}')").fetchone()[0]
    n_silver, n_conflicto = con.execute(
        f"SELECT COUNT(*), COALESCE(SUM(precio_conflicto_flag::INT), 0) FROM read_parquet('{hist_pq}')"
    ).fetchone()
    return {
        "eventos_bronze": n_bronze,
        "eventos_silver": n_silver,
        "duplicados_descartados": n_bronze - n_silver,
        "duplicados_con_precio_conflictivo": n_conflicto,
    }
