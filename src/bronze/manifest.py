"""Generación y auditoría del manifiesto de ingesta en la capa Bronze."""

from pathlib import Path
from typing import Dict, Any, List
import json
import datetime


def generate_manifest(
    batch_id: str,
    sources_summary: List[Dict[str, Any]],
    output_dir: Path
) -> Path:
    """Escribe el ingestion_manifest.json en el directorio de la capa Bronze."""
    manifest_path = output_dir / "ingestion_manifest.json"

    manifest_data = {
        "batch_id": batch_id,
        "execution_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": "COMPLETED",
        "sources_summary": sources_summary
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2, ensure_ascii=False)

    return manifest_path

