"""Sanitización y normalización de textos, preservando el contenido original intacto."""

import html
import re
from typing import Optional, Tuple


def decode_html_entities(texto: str) -> str:
    """Convierte entidades HTML ('&nbsp;', '&aacute;') en los caracteres que representan.

    El catálogo trae texto codificado muchas veces ('&amp;amp;nbsp;'), así que se repite
    hasta que no cambie. Termina siempre: cada decodificación acorta el texto.
    """
    while (decodificado := html.unescape(texto)) != texto:
        texto = decodificado
    return texto.replace("\xa0", " ")


def register_html_decoder(con) -> None:
    """Deja disponible `decodificar_html(texto)` en las consultas SQL de esta conexión."""
    con.create_function("decodificar_html", decode_html_entities, ["VARCHAR"], "VARCHAR")


def sanitize_text(val: Optional[object]) -> Tuple[Optional[str], Optional[str]]:
    """Sanitiza el texto eliminando HTML y caracteres de control, preservando el original.
    
    Retorna: (texto_original, texto_limpio)
    """
    if val is None:
        return None, None

    orig = str(val)
    if not orig.strip() or orig.lower() in ("none", "null", "nan"):
        return None, None

    # Limpieza para el campo limpio
    clean = html.unescape(orig)
    # Remover etiquetas HTML
    clean = re.sub(r"<[^>]+>", " ", clean)
    # Remover caracteres de control y secuencias de escape
    clean = re.sub(r"[\r\n\t]+", " ", clean)
    # Colapsar espacios múltiples
    clean = re.sub(r"\s+", " ", clean).strip().lower()

    return orig, clean if clean else None

