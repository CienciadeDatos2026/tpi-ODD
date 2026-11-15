"""Rutas de la entrega 2. Las variables ODD_E2_* permiten correr pruebas sin tocar los archivos reales."""
import os
from pathlib import Path

from src.utils.paths import get_project_root


def carpeta_etiquetas() -> Path:
    return Path(os.environ.get("ODD_E2_ETIQUETAS_DIR", get_project_root() / "etiquetas"))


def carpeta_docs() -> Path:
    """Acá vive la bitácora (se versiona)."""
    ruta = Path(os.environ.get("ODD_E2_DOCS_DIR", get_project_root() / "docs" / "E2-features-modelos"))
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def carpeta_artefactos() -> Path:
    """Resultados pesados o reproducibles (no se versionan)."""
    ruta = Path(os.environ.get("ODD_E2_ARTEFACTOS_DIR", get_project_root() / "artifacts" / "E2"))
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta
