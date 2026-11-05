"""Estandarización taxonómica de tipo de propiedad, operación e inmobiliarias de Red NEA."""

import hashlib
import re
from typing import Optional, Tuple


def normalize_property_type(val: Optional[object]) -> str:
    """Mapea tipos de propiedad a vocabulario controlado."""
    if val is None:
        return "otro"
    s = str(val).strip().lower()
    if any(k in s for k in ("departamento", "depto", "apto", "piso", "duplex", "monoambiente")):
        return "departamento"
    if any(k in s for k in ("casa", "chalet", "quinta", "cabaña", "villa")):
        return "casa"
    if "ph" in s:
        return "ph"
    if any(k in s for k in ("terreno", "lote", "fraccion", "campo")):
        return "terreno_lote"
    if any(k in s for k in ("cochera", "garaje", "estacionamiento")):
        return "cochera"
    if any(k in s for k in ("local", "comercial", "galpon", "deposito", "nave")):
        return "local_comercial"
    if any(k in s for k in ("oficina", "consultorio")):
        return "oficina"
    return "otro"


def normalize_operation_type(val: Optional[object]) -> str:
    """Mapea tipos de operación a vocabulario controlado."""
    if val is None:
        return "venta"
    s = str(val).strip().lower()
    if "temporal" in s:
        return "alquiler_temporal"
    if "alquiler" in s or "rent" in s:
        return "alquiler"
    return "venta"


def clean_agency_name(name: Optional[str]) -> str:
    """Normaliza el nombre de una inmobiliaria para comparaciones."""
    if not name:
        return ""
    s = str(name).strip().lower()
    s = re.sub(r"[^\w\s]", "", s)
    # Remover palabras vacías habituales
    for stop in ("inmobiliaria", "propiedades", "bienes", "raices", "estudio", "home", "servicios", "inmobiliarios"):
        s = re.sub(rf"\b{stop}\b", "", s)
    return " ".join(s.split())


def resolve_nea_agency(contact_val: Optional[object]) -> Tuple[str, str]:
    """Resuelve la inmobiliaria de Red NEA generando un ID sintético determinístico si es nueva.
    
    Retorna: (id_inmobiliaria, nombre_inmobiliaria)
    """
    raw_name = str(contact_val).strip() if contact_val else "Inmobiliaria Regional NEA"
    clean_n = clean_agency_name(raw_name)
    if not clean_n:
        clean_n = "regional nea"
        raw_name = "Inmobiliaria Regional NEA"

    # ID sintético determinístico
    hash_id = hashlib.md5(clean_n.encode("utf-8")).hexdigest()[:8].upper()
    id_inm = f"INM-NEA-{hash_id}"
    return id_inm, raw_name

