"""Lector DuckDB para historial_publicacion.csv.

Preserva la cronología de eventos (altas, bajas, cambios de precio) e inyecta metadatos de auditoría.
"""

from pathlib import Path
from typing import Dict, Any
import duckdb
from src.utils.database import connect_analytics

from src.utils.hashing import compute_file_sha256


def ingest_events(raw_path: Path, output_path: Path, batch_id: str) -> Dict[str, Any]:
    """Ingesta historial_publicacion.csv hacia Parquet en Bronze."""
    if not raw_path.exists():
        raise FileNotFoundError(f"No se encontró el historial de publicaciones en: {raw_path}")

    raw_size_bytes = raw_path.stat().st_size
    raw_sha256 = compute_file_sha256(raw_path)

    con = connect_analytics()
    con.execute("SET preserve_insertion_order = false;")

    raw_sql_path = raw_path.as_posix()
    out_sql_path = output_path.as_posix()

    query = f"""
    COPY (
        SELECT 
            *,
            '{raw_path.name}' AS _source_file,
            'historial' AS _source_system,
            CURRENT_TIMESTAMP AS _ingestion_timestamp,
            '{batch_id}' AS _batch_id,
            sha256(to_json(source)) AS _record_hash
        FROM read_csv_auto('{raw_sql_path}', all_varchar=true, ignore_errors=false) AS source
    ) TO '{out_sql_path}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """

    con.execute(query)

    count_query = f"SELECT count(*) FROM read_parquet('{out_sql_path}')"
    row_count = con.execute(count_query).fetchone()[0]

    cols_query = f"DESCRIBE SELECT * FROM read_parquet('{out_sql_path}')"
    column_count = len(con.execute(cols_query).fetchall())

    bronze_size_bytes = output_path.stat().st_size
    bronze_sha256 = compute_file_sha256(output_path)

    con.close()

    return {
        "source_name": "historial_publicacion",
        "raw_path": str(raw_path),
        "bronze_path": str(output_path),
        "raw_size_bytes": raw_size_bytes,
        "bronze_size_bytes": bronze_size_bytes,
        "row_count": row_count,
        "column_count": column_count,
        "raw_sha256": raw_sha256,
        "bronze_sha256": bronze_sha256,
        "status": "SUCCESS"
    }

