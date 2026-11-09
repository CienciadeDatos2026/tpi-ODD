"""Lector preventivo para fuentes complementarias de ficha.md (reclamos, avisos históricos)."""

from pathlib import Path
from typing import Dict, Any, Optional
import duckdb
from src.utils.database import connect_analytics

from src.utils.hashing import compute_file_sha256


def ingest_optional_csv(raw_path: Path, output_path: Path, source_name: str, batch_id: str) -> Dict[str, Any]:
    """Ingesta de forma preventiva un archivo CSV opcional si existe en 0-raw."""
    if not raw_path.exists():
        return {
            "source_name": source_name,
            "status": "NOT_PRESENT",
            "message": f"Archivo opcional {raw_path.name} no encontrado en 0-raw"
        }

    raw_size_bytes = raw_path.stat().st_size
    raw_sha256 = compute_file_sha256(raw_path)

    con = connect_analytics()
    raw_sql_path = raw_path.as_posix()
    out_sql_path = output_path.as_posix()

    query = f"""
    COPY (
        SELECT 
            *,
            '{raw_path.name}' AS _source_file,
            '{source_name}' AS _source_system,
            CURRENT_TIMESTAMP AS _ingestion_timestamp,
            '{batch_id}' AS _batch_id,
            sha256(to_json(source)) AS _record_hash
        FROM read_csv_auto('{raw_sql_path}', all_varchar=true, ignore_errors=false) AS source
    ) TO '{out_sql_path}' (FORMAT PARQUET, COMPRESSION ZSTD);
    """

    con.execute(query)

    row_count = con.execute(f"SELECT count(*) FROM read_parquet('{out_sql_path}')").fetchone()[0]
    bronze_size_bytes = output_path.stat().st_size
    bronze_sha256 = compute_file_sha256(output_path)
    con.close()

    return {
        "source_name": source_name,
        "raw_path": str(raw_path),
        "bronze_path": str(output_path),
        "raw_size_bytes": raw_size_bytes,
        "bronze_size_bytes": bronze_size_bytes,
        "row_count": row_count,
        "raw_sha256": raw_sha256,
        "bronze_sha256": bronze_sha256,
        "status": "SUCCESS"
    }

