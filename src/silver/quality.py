"""Métricas de calidad, auditoría y reporte consolidado de la capa Silver."""

from pathlib import Path
from typing import Dict, Any, List
import json
import datetime
import duckdb
from src.utils.database import connect_analytics


def generate_quality_report(
    silver_dir: Path,
    report_path: Path
) -> Dict[str, Any]:
    """Genera el reporte de calidad técnica y completitud de silver_avisos."""
    con = connect_analytics()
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

    null_ids, distinct_ids, converted, eligible = con.execute(f"""
        SELECT count(*) FILTER (WHERE surrogate_aviso_id IS NULL),
               count(DISTINCT surrogate_aviso_id),
               count(*) FILTER (WHERE moneda IN ('ARS','USD') AND precio>0 AND precio_usd_normalizado IS NOT NULL),
               count(*) FILTER (WHERE moneda IN ('ARS','USD') AND precio>0)
        FROM read_parquet('{avisos_pq}')
    """).fetchone()
    inm_pq = (silver_dir / 'silver_inmobiliarias.parquet').as_posix()
    orphan_agencies = con.execute(f"""
        SELECT count(*) FROM read_parquet('{avisos_pq}') a
        LEFT JOIN read_parquet('{inm_pq}') i USING (id_inmobiliaria)
        WHERE a.id_inmobiliaria IS NOT NULL AND i.id_inmobiliaria IS NULL
    """).fetchone()[0]
    bronze_dir = silver_dir.parent / '1-bronze'
    original_rows = sum(con.execute(f"SELECT count(*) FROM read_parquet('{(bronze_dir/name).as_posix()}')").fetchone()[0]
                        for name in ('bronze_catalogo_avisos.parquet', 'bronze_feed_inmobiliarias.parquet', 'bronze_red_nea.parquet'))
    guarantees = {
        'ids_nulos': null_ids,
        'ids_duplicados': total_avisos - distinct_ids,
        'inmobiliarias_sin_correspondencia': orphan_agencies,
        'filas_bronze_avisos': original_rows,
        'balance_bronze_silver_cuarentena': original_rows == total_avisos + total_quarantine,
    }
    guarantees['cumple_controles_tecnicos'] = (
        null_ids == 0 and total_avisos == distinct_ids and orphan_agencies == 0
        and guarantees['balance_bronze_silver_cuarentena']
    )
    hist_pq = (silver_dir / 'silver_historial_eventos.parquet').as_posix()
    historial_stats = {}
    if Path(hist_pq).exists():
        h_total, h_sin_aviso, h_conflicto = con.execute(f"""
            SELECT count(*),
                   count(*) FILTER (WHERE a.surrogate_aviso_id IS NULL),
                   count(*) FILTER (WHERE h.precio_conflicto_flag)
            FROM read_parquet('{hist_pq}') h
            LEFT JOIN read_parquet('{avisos_pq}') a USING (surrogate_aviso_id)
        """).fetchone()
        historial_stats = {
            'eventos': h_total,
            'eventos_sin_aviso_conformado': h_sin_aviso,
            'altas_o_bajas_duplicadas_con_precio_conflictivo': h_conflicto,
        }
    table_counts = {p.stem: con.execute(f"SELECT count(*) FROM read_parquet('{p.as_posix()}')").fetchone()[0]
                    for p in sorted(silver_dir.glob('silver_*.parquet'))}
    con.close()

    report_data = {
        "execution_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "total_avisos_conformados": total_avisos,
        "desglose_por_fuente": {r[0]: r[1] for r in fuentes_counts},
        "total_registros_cuarentena": total_quarantine,
        "desglose_cuarentena": quarantine_breakdown,
        "conteos_tablas": table_counts,
        "historial_eventos": historial_stats,
        "garantias_calidad": guarantees,
        "completitud_id": 1 - null_ids / total_avisos if total_avisos else 0,
        "tasa_coordenadas_validas": 1 - (flags_summary[0] or 0) / total_avisos if total_avisos else 0,
        "tasa_conversion_usd": converted / eligible if eligible else None,
        "tasa_superficie_consistente": 1 - (flags_summary[1] or 0) / total_avisos if total_avisos else 0,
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

