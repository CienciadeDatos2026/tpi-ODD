"""Lector no invasivo de solo lectura para crm_properati.sqlite.

Extrae inmobiliarias, publicaciones, captaciones y cualquier tabla relacional presente,
preservando la integridad del archivo original en data/0-raw/.
"""

from pathlib import Path
from typing import Dict, Any, List
from contextlib import closing
import sqlite3
import datetime
import hashlib
import json
import pyarrow as pa
import pyarrow.parquet as pq

from src.utils.hashing import compute_file_sha256


def ingest_crm(sqlite_path: Path, output_dir: Path, batch_id: str) -> Dict[str, Any]:
    """Ingesta las tablas de crm_properati.sqlite hacia Parquet en Bronze."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"No se encontró la base CRM en: {sqlite_path}")

    raw_size_bytes = sqlite_path.stat().st_size
    raw_sha256 = compute_file_sha256(sqlite_path)

    # Inspeccionar tablas existentes en SQLite mediante conexión de solo lectura
    uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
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

    # Lectura estándar por bloques: no instala extensiones ni modifica SQLite.
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        for table_name in tables_to_ingest:
            quoted = '"' + table_name.replace('"', '""') + '"'
            info = conn.execute(f"PRAGMA table_info({quoted})").fetchall()
            fields = []
            for _, name, declared, *_ in info:
                declared = declared.upper()
                dtype = pa.int64() if "INT" in declared else (
                    pa.float64() if any(t in declared for t in ("REAL", "FLOAT", "DOUBLE")) else pa.string()
                )
                fields.append(pa.field(name, dtype))
            metadata = ["_source_file", "_source_system", "_ingestion_timestamp", "_batch_id", "_record_hash"]
            schema = pa.schema(fields + [pa.field(name, pa.string()) for name in metadata])
            out_table_path = output_dir / f"bronze_crm_{table_name}.parquet"
            cursor = conn.execute(f"SELECT * FROM {quoted}")
            row_count = 0
            with pq.ParquetWriter(out_table_path, schema, compression="zstd", compression_level=1) as writer:
                while rows := cursor.fetchmany(25_000):
                    values = {field.name: [row[i] for row in rows] for i, field in enumerate(fields)}
                    values.update({
                        "_source_file": [sqlite_path.name] * len(rows),
                        "_source_system": ["crm"] * len(rows),
                        "_ingestion_timestamp": [timestamp] * len(rows),
                        "_batch_id": [batch_id] * len(rows),
                        "_record_hash": [hashlib.sha256(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest() for row in rows],
                    })
                    writer.write_table(pa.Table.from_pydict(values, schema=schema))
                    row_count += len(rows)
            ingested_tables_info.append({
                "table_name": table_name,
                "bronze_path": str(out_table_path),
                "row_count": row_count,
                "bronze_size_bytes": out_table_path.stat().st_size,
                "bronze_sha256": compute_file_sha256(out_table_path),
            })

    return {
        "source_name": "crm_properati",
        "raw_path": str(sqlite_path),
        "raw_size_bytes": raw_size_bytes,
        "raw_sha256": raw_sha256,
        "tables_ingested": ingested_tables_info,
        "status": "SUCCESS"
    }

