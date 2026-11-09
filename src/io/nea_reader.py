"""Lector para planillas Excel de red_nea/ (Resistencia y Corrientes).

Itera sobre todas las hojas y libros de cálculo, captura tipos de celda de forma segura,
normaliza encabezados y estampa metadatos de linaje.
"""

from pathlib import Path
from typing import Dict, Any, List
import datetime
import hashlib
import pandas as pd
import duckdb

from src.utils.hashing import compute_file_sha256


def _compute_row_hash(row_values: List[str]) -> str:
    """Calcula SHA-256 sobre una lista de valores de fila con separador '|'."""
    text = "|".join("__NULL__" if v is None or pd.isna(v) else str(v) for v in row_values)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ingest_red_nea(nea_dir: Path, output_path: Path, batch_id: str) -> Dict[str, Any]:
    """Ingesta todas las planillas de red_nea hacia Parquet en Bronze."""
    if not nea_dir.exists():
        raise FileNotFoundError(f"No se encontró el directorio de red_nea en: {nea_dir}")

    excel_files = list(nea_dir.glob("*.xlsx")) + list(nea_dir.glob("*.xls"))
    if not excel_files:
        return {
            "source_name": "red_nea",
            "status": "SKIPPED",
            "message": "No se encontraron archivos de Excel en red_nea/"
        }

    dfs = []
    sheets_summary = []
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

    for file_path in excel_files:
        # El paquete tiene título, fila vacía y encabezados en la tercera fila.
        excel_data = pd.read_excel(file_path, sheet_name=None, header=2, dtype=str)
        for sheet_name, df_sheet in excel_data.items():
            if df_sheet.empty:
                continue

            # Sanitizar nombres de columnas para Parquet
            clean_columns = [
                str(c).strip().replace("\n", " ").replace("\r", "").replace("  ", " ")
                for c in df_sheet.columns
            ]
            df_sheet.columns = clean_columns

            # Calcular record_hash
            df_sheet["_record_hash"] = [
                _compute_row_hash(row) for row in df_sheet.values
            ]

            # Inyectar metadatos técnicos
            df_sheet["_source_file"] = file_path.name
            df_sheet["_sheet_name"] = str(sheet_name)
            df_sheet["_source_system"] = "red_nea"
            df_sheet["_ingestion_timestamp"] = timestamp
            df_sheet["_batch_id"] = batch_id

            dfs.append(df_sheet)
            sheets_summary.append(f"{file_path.name}::{sheet_name}")

    if not dfs:
        return {
            "source_name": "red_nea",
            "status": "SKIPPED",
            "message": "Las planillas de Excel no contenían datos válidos"
        }

    # Consolidar todo en un único DataFrame y guardar en Parquet
    combined_df = pd.concat(dfs, ignore_index=True)
    combined_df.to_parquet(output_path, engine="pyarrow", compression="zstd")

    bronze_size_bytes = output_path.stat().st_size
    bronze_sha256 = compute_file_sha256(output_path)

    return {
        "source_name": "red_nea",
        "raw_path": str(nea_dir),
        "bronze_path": str(output_path),
        "files_ingested": [f.name for f in excel_files],
        "sheets_ingested": sheets_summary,
        "bronze_size_bytes": bronze_size_bytes,
        "row_count": len(combined_df),
        "column_count": len(combined_df.columns),
        "bronze_sha256": bronze_sha256,
        "status": "SUCCESS"
    }

