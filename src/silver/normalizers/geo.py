"""Normalización geográfica, corrección de coordenadas invertidas y armonización territorial."""

from typing import Tuple, Optional
from src.silver.contracts import LATITUD_MIN_ARG, LATITUD_MAX_ARG, LONGITUD_MIN_ARG, LONGITUD_MAX_ARG

# Mapeo de provincias y regiones a estándar INDEC
PROVINCIA_MAPPING = {
    "capital federal": "Capital Federal",
    "caba": "Capital Federal",
    "ciudad autónoma de buenos aires": "Capital Federal",
    "ciudad autonoma de buenos aires": "Capital Federal",
    "bs.as. g.b.a. zona norte": "Buenos Aires",
    "bs.as. g.b.a. zona sur": "Buenos Aires",
    "bs.as. g.b.a. zona oeste": "Buenos Aires",
    "buenos aires costa atlántica": "Buenos Aires",
    "buenos aires costa atlantica": "Buenos Aires",
    "buenos aires interior": "Buenos Aires",
    "buenos aires": "Buenos Aires",
    "chaco": "Chaco",
    "corrientes": "Corrientes",
    "córdoba": "Córdoba",
    "cordoba": "Córdoba",
    "santa fe": "Santa Fe",
    "mendoza": "Mendoza",
    "salta": "Salta",
    "neuquén": "Neuquén",
    "neuquen": "Neuquén",
    "río negro": "Río Negro",
    "rio negro": "Río Negro",
    "entre ríos": "Entre Ríos",
    "entre rios": "Entre Ríos",
    "misiones": "Misiones",
    "tucumán": "Tucumán",
    "tucuman": "Tucumán",
    "san juan": "San Juan",
    "san luis": "San Luis",
    "la pampa": "La Pampa",
    "chubut": "Chubut",
    "santa cruz": "Santa Cruz",
    "tierra del fuego": "Tierra del Fuego",
    "jujuy": "Jujuy",
    "santiago del estero": "Santiago del Estero",
    "catamarca": "Catamarca",
    "la rioja": "La Rioja",
    "formosa": "Formosa"
}


def correct_coordinates(lat_raw: Optional[float], lon_raw: Optional[float]) -> Tuple[Optional[float], Optional[float], bool]:
    """Corrige la inversión de coordenadas (lat < -50 y lon > -40) y valida límites de Argentina.
    
    Retorna: (latitud_corregida, longitud_corregida, coordenadas_invalidas_flag)
    """
    if lat_raw is None or lon_raw is None:
        return None, None, True

    # Detectar inversión: en Argentina la longitud es ~ -58 a -70 y la latitud es ~ -22 a -55
    lat = float(lat_raw)
    lon = float(lon_raw)

    if lat < -50.0 and lon > -40.0:
        # Están invertidas en el origen
        lat, lon = lon, lat

    # Validar si caen dentro del Bounding Box de Argentina
    is_valid_lat = LATITUD_MIN_ARG <= lat <= LATITUD_MAX_ARG
    is_valid_lon = LONGITUD_MIN_ARG <= lon <= LONGITUD_MAX_ARG

    if is_valid_lat and is_valid_lon and not (lat == 0.0 and lon == 0.0):
        return round(lat, 6), round(lon, 6), False
    else:
        return None, None, True


def normalize_province(prov_str: Optional[str]) -> Optional[str]:
    """Armoniza nombres de provincias a la nomenclatura estándar."""
    if not prov_str:
        return None
    cleaned = str(prov_str).strip().lower()
    return PROVINCIA_MAPPING.get(cleaned, prov_str.strip().title())

