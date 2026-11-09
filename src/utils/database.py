"""Conexiones analíticas con recursos acotados para ejecuciones locales."""

import os
from pathlib import Path

import duckdb

from src.utils.paths import get_project_root


def connect_analytics() -> duckdb.DuckDBPyConnection:
    """Usa disco temporal y permite ajustar memoria/hilos mediante variables ODD_."""
    temporary = get_project_root() / "artifacts" / "duckdb_tmp" / str(os.getpid())
    temporary.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(":memory:", config={
        "memory_limit": os.environ.get("ODD_MEMORY_LIMIT", "1GB"),
        "threads": int(os.environ.get("ODD_THREADS", "2")),
        "temp_directory": temporary.as_posix(),
        "preserve_insertion_order": False,
    })
