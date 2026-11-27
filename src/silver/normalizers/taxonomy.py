"""Estandarización taxonómica de tipo de propiedad, operación e inmobiliarias de Red NEA."""

import hashlib
from typing import Dict, Iterable, Optional, Tuple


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


def agency_key(name: Optional[object]) -> str:
    """Clave de comparación de nombres: solo ignora mayúsculas y espacios repetidos.

    No se quitan palabras como 'Propiedades' u 'Home': el CRM tiene inmobiliarias
    distintas que solo se diferencian por ellas.
    """
    return " ".join(str(name).split()).lower() if name else ""


def index_agencies(agencies: Iterable[Tuple[str, str]]) -> Dict[str, Tuple[str, str]]:
    """Arma {clave de nombre: (id, razón social)} con los nombres que identifican a una sola inmobiliaria."""
    found: Dict[str, list] = {}
    for agency_id, name in agencies:
        found.setdefault(agency_key(name), []).append((agency_id, name))
    return {key: matches[0] for key, matches in found.items() if key and len(matches) == 1}


def resolve_nea_agency(
    contact_val: Optional[object],
    crm_agencies: Optional[Dict[str, Tuple[str, str]]] = None,
) -> Tuple[str, str]:
    """Resuelve la inmobiliaria de un aviso de Red NEA.

    Si el nombre coincide con una única inmobiliaria del CRM (ver `index_agencies`)
    usa su ID; si no, genera un ID sintético determinístico.

    Retorna: (id_inmobiliaria, nombre_inmobiliaria)
    """
    raw_name = str(contact_val).strip() if contact_val else ""
    if not agency_key(raw_name):
        raw_name = "Inmobiliaria Regional NEA"
    key = agency_key(raw_name)

    if crm_agencies and key in crm_agencies:
        return crm_agencies[key]

    hash_id = hashlib.md5(key.encode("utf-8")).hexdigest()[:8].upper()
    return f"INM-NEA-{hash_id}", raw_name

