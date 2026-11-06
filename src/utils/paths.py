"""Gestión centralizada de rutas relativas y absolutas del proyecto."""

from pathlib import Path


def get_project_root() -> Path:
    """Devuelve la ruta absoluta de la raíz del proyecto."""
    # src/utils/paths.py -> utils -> src -> raíz
    return Path(__file__).resolve().parent.parent.parent


def get_raw_dir() -> Path:
    """Ruta a data/0-raw/."""
    return get_project_root() / "data" / "0-raw"


def get_bronze_dir() -> Path:
    """Ruta a data/1-bronze/."""
    path = get_project_root() / "data" / "1-bronze"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_silver_dir() -> Path:
    """Ruta a data/2-silver/."""
    path = get_project_root() / "data" / "2-silver"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_gold_dir() -> Path:
    """Ruta a data/3-gold/."""
    path = get_project_root() / "data" / "3-gold"
    path.mkdir(parents=True, exist_ok=True)
    return path

