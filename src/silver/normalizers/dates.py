"""Parser y normalizador universal de fechas (ISO, español, timestamps y valores centinela)."""

import datetime
import re
from typing import Optional, Tuple

MESES_ESPANOL = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12
}

FECHA_CORTE_DATASET = datetime.date(2026, 7, 31)


def parse_universal_date(val: Optional[object]) -> Optional[datetime.date]:
    """Convierte múltiples formatos de fecha en un datetime.date estándar ISO."""
    if val is None:
        return None

    if isinstance(val, (datetime.date, datetime.datetime)):
        if isinstance(val, datetime.datetime):
            return val.date()
        return val

    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "nan", "nat", ""):
        return None

    # Centinela de fin infinito
    if s.startswith("9999"):
        return None

    # 1. Formato ISO YYYY-MM-DD o YYYY-MM-DDTHH:MM...
    m_iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m_iso:
        y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return datetime.date(y, m, d)
        except ValueError:
            return None

    # 2. Formato en español: 19-jun-2025 o 19/jun/2025
    m_es = re.match(r"^(\d{1,2})[-/ ]([a-zA-Z]{3,4})[-/ ](\d{4})", s)
    if m_es:
        d = int(m_es.group(1))
        mes_txt = m_es.group(2).lower()[:3]
        y = int(m_es.group(3))
        m = MESES_ESPANOL.get(mes_txt)
        if m:
            try:
                return datetime.date(y, m, d)
            except ValueError:
                return None

    # 3. Formato Latino DD/MM/YYYY
    m_lat = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m_lat:
        d, m, y = int(m_lat.group(1)), int(m_lat.group(2)), int(m_lat.group(3))
        try:
            return datetime.date(y, m, d)
        except ValueError:
            return None

    return None


def sql_fecha(expresion: str) -> str:
    """Expresión SQL (DuckDB) que convierte a DATE los formatos de las fuentes.

    Reconoce ISO (con o sin hora), DD/MM/AAAA, DD-MM-AAAA y D-mes-AAAA con el mes
    abreviado en español. Un `TRY_CAST` simple deja en NULL los tres últimos.
    """
    texto = f"lower(trim(CAST({expresion} AS VARCHAR)))"
    for abreviatura, numero in MESES_ESPANOL.items():
        texto = f"regexp_replace({texto}, '[-/ ]{abreviatura}[-/ ]', '-{numero:02d}-')"
    return (
        f"CAST(COALESCE(TRY_STRPTIME({texto}, ['%d/%m/%Y', '%d-%m-%Y']), "
        f"TRY_CAST({texto} AS DATE)) AS DATE)"
    )


def resolve_publication_dates(
    start_val: Optional[object],
    end_val: Optional[object]
) -> Tuple[Optional[datetime.date], Optional[datetime.date], bool, bool]:
    """Determina fecha_alta, fecha_baja, es_activo y fecha_dudosa_flag."""
    fecha_alta = parse_universal_date(start_val)
    fecha_baja = parse_universal_date(end_val)

    # Si end_date era '9999-12-31', parse_universal_date devuelve None
    es_activo = (fecha_baja is None)

    # Chequeo de fecha dudosa
    fecha_dudosa = False
    if fecha_alta:
        if fecha_alta > FECHA_CORTE_DATASET:
            fecha_dudosa = True
        if fecha_baja and fecha_baja < fecha_alta:
            fecha_dudosa = True

    return fecha_alta, fecha_baja, es_activo, fecha_dudosa

