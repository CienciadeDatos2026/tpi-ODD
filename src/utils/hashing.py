"""Utilidades de cálculo de hashes criptográficos para auditoría e idempotencia."""

import hashlib
from pathlib import Path
from typing import Optional


def record_hash_sql(columns: list[str], alias: str = "source") -> str:
    """Una huella de la fila completa; distingue nulos, separadores y columnas."""
    fields = ", ".join(
        '"{0}" := {1}."{0}"'.format(column.replace('"', '""'), alias)
        for column in columns
    )
    return f"sha256(to_json(struct_pack({fields})))"


def compute_file_sha256(file_path: Path, chunk_size: int = 65536) -> Optional[str]:
    """Calcula el hash SHA-256 de un archivo en disco de forma eficiente por bloques."""
    if not file_path.exists() or not file_path.is_file():
        return None
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            sha256.update(chunk)
    return sha256.hexdigest()

