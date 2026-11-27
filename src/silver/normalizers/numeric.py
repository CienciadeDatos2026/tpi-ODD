"""Limpieza y conversión de precios, monedas, superficies y cantidades físicas."""

import re
from typing import Optional, Tuple


def parse_price_and_currency(
    price_val: Optional[object],
    currency_val: Optional[object] = None
) -> Tuple[Optional[float], Optional[str], bool, bool]:
    """Limpia el precio y moneda, detectando precios faltantes o negativos.
    
    Retorna: (precio_clean, moneda_clean, precio_faltante_flag, precio_negativo_flag)
    """
    if price_val is None:
        return None, _normalize_currency(currency_val), True, False

    s = str(price_val).strip()
    if not s or s.lower() in ("none", "null", "nan", "consultar", "a consultar", "0", "0.0", "$ 0"):
        return None, _normalize_currency(currency_val), True, False

    moneda = _normalize_currency(currency_val)

    # Si la moneda viene embebida en la cadena de precio
    if "usd" in s.lower() or "u$s" in s.lower():
        moneda = "USD"
    elif "$" in s and moneda is None:
        moneda = "ARS"

    # Limpiar caracteres que no sean dígitos, comas, puntos o signos negativos
    # Si viene formato latino 200.588,93 -> reemplazar punto por nada y coma por punto
    s_clean = re.sub(r"[^\d,\.-]", "", s)
    if not s_clean:
        return None, moneda, True, False

    try:
        if "," in s_clean and "." in s_clean:
            if s_clean.rfind(",") > s_clean.rfind("."):
                # Formato latino: 200.588,93
                s_clean = s_clean.replace(".", "").replace(",", ".")
            else:
                # Formato anglosajón: 200,588.93
                s_clean = s_clean.replace(",", "")
        elif "," in s_clean:
            # Solo coma: si tiene 2 decimales es coma decimal, si tiene 3 dígitos es miles
            parts = s_clean.split(",")
            if len(parts) == 2 and len(parts[1]) <= 2:
                s_clean = s_clean.replace(",", ".")
            else:
                s_clean = s_clean.replace(",", "")
        elif "." in s_clean:
            parts = s_clean.split(".")
            # Si tiene múltiples puntos (ej. 249.600.000) o 3 dígitos tras el punto (ej. 108.000)
            if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and float(parts[0]) > 0):
                s_clean = s_clean.replace(".", "")

        num = float(s_clean)
        if num < 0:
            return num, moneda, False, True
        if num == 0.0:
            return None, moneda, True, False
        return round(num, 2), moneda, False, False

    except Exception:
        return None, moneda, True, False


def _normalize_currency(curr_val: Optional[object]) -> Optional[str]:
    """Estandariza códigos de moneda a USD o ARS."""
    if curr_val is None:
        return None
    c = str(curr_val).strip().upper()
    if c in ("USD", "U$S", "DOLARES", "DÓLARES", "DOL"):
        return "USD"
    if c in ("ARS", "$", "PESOS", "PESO"):
        return "ARS"
    return c if c else None


def sql_importe(expresion: str) -> str:
    """Expresión SQL (DuckDB) que convierte un importe en texto a DOUBLE.

    El punto seguido de grupos de exactamente tres dígitos es separador de miles
    ('370.000' son 370000), la misma regla que `parse_price_and_currency`. El resto
    se lee como decimal con punto ('350000.0') o formato latino ('200.588,93').
    """
    texto = f"trim(CAST({expresion} AS VARCHAR))"
    return (
        f"CASE WHEN regexp_full_match({texto}, '-?[1-9][0-9]{{0,2}}(\\.[0-9]{{3}})+') "
        f"THEN TRY_CAST(replace({texto}, '.', '') AS DOUBLE) "
        f"ELSE COALESCE(TRY_CAST({texto} AS DOUBLE), "
        f"TRY_CAST(replace(replace({texto}, '.', ''), ',', '.') AS DOUBLE)) END"
    )


def parse_surface(val: Optional[object]) -> Tuple[Optional[float], bool]:
    """Extrae la superficie en m2 y evalúa si es un outlier (< 5 o > 50.000)."""
    if val is None:
        return None, False

    s = str(val).strip().lower()
    if not s or s in ("none", "null", "nan", "0", "0.0"):
        return None, False

    # Extraer primer número
    m = re.search(r"(\d+(?:[\.,]\d+)?)", s)
    if not m:
        return None, False

    num_str = m.group(1).replace(",", ".")
    try:
        surf = float(num_str)
        if surf <= 0:
            return None, False
        is_outlier = (surf < 5.0 or surf > 50000.0)
        return round(surf, 2), is_outlier
    except Exception:
        return None, False


def parse_integer_count(val: Optional[object], max_limit: int = 50) -> Tuple[Optional[int], bool]:
    """Castea cantidad de ambientes/dormitorios a entero y detecta outliers (> max_limit)."""
    if val is None:
        return None, False

    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "nan", ""):
        return None, False

    try:
        flt = float(s)
        val_int = int(round(flt))
        if val_int <= 0:
            return None, False
        is_outlier = (val_int > max_limit)
        return val_int, is_outlier
    except Exception:
        return None, False

