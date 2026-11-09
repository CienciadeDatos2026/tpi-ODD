"""Lector para feed_inmobiliarias/ (archivos JSON mensuales).

Preserva los datos del feed estructurado e inyecta linaje por archivo mensual.
"""

from pathlib import Path
from typing import Dict, Any, List
import duckdb
from src.utils.database import connect_analytics

from src.utils.hashing import compute_file_sha256, record_hash_sql


def ingest_feed(feed_dir: Path, output_path: Path, batch_id: str) -> Dict[str, Any]:
    """Ingesta los archivos JSON de feed_inmobiliarias/ hacia Parquet en Bronze."""
    if not feed_dir.exists():
        raise FileNotFoundError(f"No se encontró el directorio del feed en: {feed_dir}")

    json_files = sorted(feed_dir.glob("*.json"))
    if not json_files:
        return {
            "source_name": "feed_inmobiliarias",
            "status": "SKIPPED",
            "message": "No se encontraron archivos .json en el directorio"
        }

    feed_glob_path = (feed_dir / "*.json").as_posix()
    out_sql_path = output_path.as_posix()

    con = connect_analytics()

    columns = [row[0] for row in con.execute(
        f"DESCRIBE SELECT * FROM read_json_auto('{feed_glob_path}', filename=true)"
    ).fetchall() if row[0] != "filename"]
    hash_expression = record_hash_sql(columns)
    query = f"""
    COPY (
        SELECT 
            *,
            filename AS _source_file,
            'feed' AS _source_system,
            CURRENT_TIMESTAMP AS _ingestion_timestamp,
            '{batch_id}' AS _batch_id,
            {hash_expression} AS _record_hash
        FROM read_json_auto('{feed_glob_path}', filename=true) AS source
    ) TO '{out_sql_path}' (FORMAT PARQUET, COMPRESSION ZSTD);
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
        "source_name": "feed_inmobiliarias",
        "raw_path": str(feed_dir),
        "bronze_path": str(output_path),
        "files_ingested": [f.name for f in json_files],
        "bronze_size_bytes": bronze_size_bytes,
        "row_count": row_count,
        "column_count": column_count,
        "bronze_sha256": bronze_sha256,
        "status": "SUCCESS"
    }

