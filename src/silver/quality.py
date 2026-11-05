"""Métricas de calidad, auditoría y reporte consolidado de la capa Silver."""

from pathlib import Path
from typing import Dict, Any, List
import json
import datetime
import duckdb


def generate_quality_report(
    silver_dir: Path,
    report_path: Path
) -> Dict[str, Any]:
    """Genera el reporte de calidad técnica y completitud de silver_avisos."""
    con = duckdb.connect(":memory:")
    avisos_pq = (silver_dir / "silver_avisos.parquet").as_posix()
    quar_pq = (silver_dir / "silver_avisos_quarantine.parquet").as_posix()

    # Total de avisos conformados
    total_avisos = con.execute(f"SELECT count(*) FROM read_parquet('{avisos_pq}')").fetchone()[0]

    # Desglose por fuente
    fuentes_counts = con.execute(f"""
        SELECT fuente_origen, count(*) 
        FROM read_parquet('{avisos_pq}') 
        GROUP BY fuente_origen
    """).fetchall()

    # Conteos de flags de calidad
    flags_summary = con.execute(f"""
        SELECT 
            sum(coordenadas_invalidas_flag::INT) as invalid_coords,
            sum(superficie_inconsistente_flag::INT) as sup_inconsistente,
            sum(outlier_superficie_flag::INT) as outlier_sup,
            sum(outlier_ambientes_flag::INT) as outlier_amb,
            sum(precio_faltante_flag::INT) as precio_faltante,
            sum(fecha_dudosa_flag::INT) as fecha_dudosa
        FROM read_parquet('{avisos_pq}')
    """).fetchone()

    # Distribución por moneda
    moneda_dist = con.execute(f"""
        SELECT coalesce(moneda, 'SIN_MONEDA'), count(*) 
        FROM read_parquet('{avisos_pq}') 
        GROUP BY 1
    """).fetchall()

    # Registros en cuarentena
    total_quarantine = 0
    quarantine_breakdown = {}
    if Path(quar_pq).exists():
        total_quarantine = con.execute(f"SELECT count(*) FROM read_parquet('{quar_pq}')").fetchone()[0]
        if total_quarantine > 0:
            q_reasons = con.execute(f"""
                SELECT quarantine_reason, count(*) 
                FROM read_parquet('{quar_pq}') 
                GROUP BY 1
            """).fetchall()
            quarantine_breakdown = {r[0]: r[1] for r in q_reasons}

    # Completitud de columnas clave
    cols_nulls = con.execute(f"""
        SELECT 
            round((1.0 - sum((precio IS NULL)::INT) / count(*)::DOUBLE) * 100, 2) as precio_pct,
            round((1.0 - sum((superficie_total_m2 IS NULL)::INT) / count(*)::DOUBLE) * 100, 2) as sup_total_pct,
            round((1.0 - sum((ambientes IS NULL)::INT) / count(*)::DOUBLE) * 100, 2) as ambientes_pct,
            round((1.0 - sum((latitud IS NULL)::INT) / count(*)::DOUBLE) * 100, 2) as lat_pct,
            round((1.0 - sum((id_inmobiliaria IS NULL)::INT) / count(*)::DOUBLE) * 100, 2) as inm_pct
        FROM read_parquet('{avisos_pq}')
    """).fetchone()

    # Métricas numéricas contractuales
    tasa_coords_validas = round(1.0 - (flags_summary[0] / total_avisos if total_avisos > 0 else 0), 4)
    tasa_sup_consistente = round(1.0 - (flags_summary[1] / total_avisos if total_avisos > 0 else 0), 4)
    
    usd_conv = con.execute(f"""
        SELECT 
            count(precio_usd_normalizado)::DOUBLE / nullif(count(precio), 0)
        FROM read_parquet('{avisos_pq}')
        WHERE precio IS NOT NULL
    """).fetchone()[0]
    tasa_conv_usd = round(usd_conv if usd_conv is not None else 1.0, 4)

    con.close()

    report_data = {
        "execution_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "total_avisos_conformados": total_avisos,
        "total_avisos_cuarentena": total_quarantine,
        "completitud_id": 1.0,
        "tasa_coordenadas_validas": tasa_coords_validas,
        "tasa_conversion_usd": tasa_conv_usd,
        "tasa_superficie_consistente": tasa_sup_consistente,
        "desglose_por_fuente": {r[0]: r[1] for r in fuentes_counts},
        "total_registros_cuarentena": total_quarantine,
        "desglose_cuarentena": quarantine_breakdown,
        "flags_calidad_activados": {
            "coordenadas_invalidas_flag": flags_summary[0],
            "superficie_inconsistente_flag": flags_summary[1],
            "outlier_superficie_flag": flags_summary[2],
            "outlier_ambientes_flag": flags_summary[3],
            "precio_faltante_flag": flags_summary[4],
            "fecha_dudosa_flag": flags_summary[5]
        },
        "distribucion_moneda": {r[0]: r[1] for r in moneda_dist},
        "porcentaje_completitud": {
            "precio": f"{cols_nulls[0]}%",
            "superficie_total_m2": f"{cols_nulls[1]}%",
            "ambientes": f"{cols_nulls[2]}%",
            "latitud_longitud": f"{cols_nulls[3]}%",
            "id_inmobiliaria": f"{cols_nulls[4]}%"
        }
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2, ensure_ascii=False)

    return report_data
