"""Normalizador cambiario con ASOF Join sobre la serie histórica de tipo de cambio diario."""

from pathlib import Path
import json
import urllib.request
import pandas as pd
import duckdb

from src.utils.paths import get_bronze_dir, get_raw_dir


def ensure_exchange_rate_bronze() -> Path:
    """Verifica que bronze_tipo_cambio.parquet exista; si no, lo genera desde la API o fallback."""
    bronze_dir = get_bronze_dir()
    parquet_path = bronze_dir / "bronze_tipo_cambio.parquet"
    if parquet_path.exists():
        return parquet_path

    raw_dir = get_raw_dir()
    fallback_csv = raw_dir / "tipo_cambio_fallback.csv"

    # Intentar descargar de la API
    url = "https://api.argentinadatos.com/v1/cotizaciones/dolares/oficial"
    df = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            df = pd.DataFrame(data)
            df = df[df["fecha"] >= "2025-01-01"][["fecha", "venta"]].rename(columns={"venta": "tipo_cambio_usd"})
            df["fecha"] = pd.to_datetime(df["fecha"]).dt.date
            df = df.sort_values("fecha").reset_index(drop=True)
            df.to_csv(fallback_csv, index=False)
    except Exception as e:
        print(f"Aviso: No se pudo conectar a la API de tipo de cambio ({e}). Usando fallback...")

    # Si falló la API, usar fallback local
    if df is None:
        if fallback_csv.exists():
            df = pd.read_csv(fallback_csv)
            df["fecha"] = pd.to_datetime(df["fecha"]).dt.date
        else:
            # Crear serie de contingencia mínima
            dates = pd.date_range("2025-01-01", "2026-08-01", freq="D")
            df = pd.DataFrame({
                "fecha": [d.date() for d in dates],
                "tipo_cambio_usd": [1250.0] * len(dates)
            })

    df.to_parquet(parquet_path, index=False)
    return parquet_path

