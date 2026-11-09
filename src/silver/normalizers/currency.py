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
            raise RuntimeError(
                "No hay cotizaciones verificables. Descargar la serie oficial o aportar "
                "data/0-raw/tipo_cambio_fallback.csv; no se generarán tasas ficticias."
            )

    if df.empty or df['fecha'].duplicated().any() or not df['tipo_cambio_usd'].gt(0).all():
        raise ValueError('La serie de cotizaciones está vacía, duplicada o contiene tasas inválidas.')

    df.to_parquet(parquet_path, index=False)
    from src.utils.hashing import compute_file_sha256
    (bronze_dir / 'tipo_cambio_manifest.json').write_text(json.dumps({
        'source_url': url,
        'series': 'dólar oficial, venta, ARS por USD; no MEP',
        'rows': len(df), 'date_min': str(df.fecha.min()), 'date_max': str(df.fecha.max()),
        'csv_sha256': compute_file_sha256(fallback_csv),
        'parquet_sha256': compute_file_sha256(parquet_path),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    return parquet_path

