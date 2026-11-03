"""Lector no invasivo de solo lectura para crm_properati.sqlite.

Extrae inmobiliarias, publicaciones, captaciones y cualquier tabla relacional presente,
preservando la integridad del archivo original en data/0-raw/.
"""

from pathlib import Path
from typing import Dict, Any, List
import sqlite3
import duckdb

from src.utils.hashing import compute_file_sha256


def ingest_crm(sqlite_path: Path, output_dir: Path, batch_id: str) -> Dict[str, Any]:
    """Ingesta las tablas de crm_properati.sqlite hacia Parquet en Bronze."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"No se encontró la base CRM en: {sqlite_path}")

    raw_size_bytes = sqlite_path.stat().st_size
    raw_sha256 = compute_file_sha256(sqlite_path)

    # Inspeccionar tablas existentes en SQLite mediante conexión de solo lectura
    uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = [row[0] for row in cursor.fetchall()]

    if not tables:
        return {
            "source_name": "crm_properati",
            "status": "SKIPPED",
            "message": "La base de datos SQLite no contiene tablas de usuario"
        }

    # Tablas de interés prioritario según ficha.md y plan
    priority_tables = ["inmobiliarias", "publicaciones", "captaciones"]
    tables_to_ingest = [t for t in tables if t in priority_tables]
    # Si hay otras tablas adicionales de usuario, sumarlas
    other_tables = [t for t in tables if t not in priority_tables]
    tables_to_ingest.extend(other_tables)

    ingested_tables_info = []

    con = duckdb.connect(":memory:")
    # Cargar extensión sqlite en DuckDB
    con.execute("INSTALL sqlite;")
    con.execute("LOAD sqlite;")
    sqlite_sql_path = sqlite_path.as_posix()
    con.execute(f"ATTACH '{sqlite_sql_path}' AS crm_db (TYPE SQLITE, READ_ONLY);")

    for table_name in tables_to_ingest:
        out_table_path = output_dir / f"bronze_crm_{table_name}.parquet"
        out_sql_path = out_table_path.as_posix()

        query = f"""
        COPY (
            SELECT 
                *,
                '{sqlite_path.name}' AS _source_file,
                'crm' AS _source_system,
                CURRENT_TIMESTAMP AS _ingestion_timestamp,
                '{batch_id}' AS _batch_id,
                sha256(concat_ws('|', COALESCE(COLUMNS(*)::VARCHAR, '__NULL__'))) AS _record_hash
            FROM crm_db.{table_name}
        ) TO '{out_sql_path}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """
        con.execute(query)

        count_query = f"SELECT count(*) FROM read_parquet('{out_sql_path}')"
        row_count = con.execute(count_query).fetchone()[0]

        bronze_size = out_table_path.stat().st_size
        bronze_sha = compute_file_sha256(out_table_path)

        ingested_tables_info.append({
            "table_name": table_name,
            "bronze_path": str(out_table_path),
            "row_count": row_count,
            "bronze_size_bytes": bronze_size,
            "bronze_sha256": bronze_sha
        })

    con.close()

    return {
        "source_name": "crm_properati",
        "raw_path": str(sqlite_path),
        "raw_size_bytes": raw_size_bytes,
        "raw_sha256": raw_sha256,
        "tables_ingested": ingested_tables_info,
        "status": "SUCCESS"
    }

