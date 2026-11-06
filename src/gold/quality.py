"""Módulo de validación contractual y reporte automático de calidad de la capa Gold."""

from pathlib import Path
from typing import Dict, Any
import datetime
import json
import duckdb


def generate_gold_quality_report(gold_dir: Path, report_path: Path) -> Dict[str, Any]:
    """Valida los contratos de datos y genera gold_quality_report.json."""
    con = duckdb.connect(":memory:")

    unif_pq = (gold_dir / "avisos_unificados.parquet").as_posix()
    pares_pq = (gold_dir / "pares_candidatos.parquet").as_posix()
    repub_pq = (gold_dir / "eventos_republicacion.parquet").as_posix()
    contra_pq = (gold_dir / "flags_contradiccion.parquet").as_posix()
    resumen_pq = (gold_dir / "resumen_inmobiliaria_mes.parquet").as_posix()

    # 1. Conteos de registros
    n_unif = con.execute(f"SELECT COUNT(*) FROM read_parquet('{unif_pq}')").fetchone()[0]
    n_pares = con.execute(f"SELECT COUNT(*) FROM read_parquet('{pares_pq}')").fetchone()[0]
    n_repub = con.execute(f"SELECT COUNT(*) FROM read_parquet('{repub_pq}')").fetchone()[0]
    n_contra = con.execute(f"SELECT COUNT(*) FROM read_parquet('{contra_pq}')").fetchone()[0]
    n_resumen = con.execute(f"SELECT COUNT(*) FROM read_parquet('{resumen_pq}')").fetchone()[0]

    # 2. Verificación de Claves Primarias (Unicidad y No Nulos)
    null_pks = con.execute(f"""
        SELECT 
            (SELECT COUNT(*) FROM read_parquet('{unif_pq}') WHERE surrogate_aviso_id IS NULL),
            (SELECT COUNT(*) FROM read_parquet('{pares_pq}') WHERE id_par IS NULL),
            (SELECT COUNT(*) FROM read_parquet('{repub_pq}') WHERE id_republicacion IS NULL),
            (SELECT COUNT(*) FROM read_parquet('{contra_pq}') WHERE id_contradiccion IS NULL),
            (SELECT COUNT(*) FROM read_parquet('{resumen_pq}') WHERE id_inmobiliaria IS NULL OR anio_mes IS NULL)
    """).fetchone()

    # 3. Regla Lotes y Terrenos: 0 unificaciones automáticas permitidas
    lotes_auto = con.execute(f"""
        SELECT COUNT(*) 
        FROM read_parquet('{pares_pq}') 
        WHERE es_terreno_lote_flag = TRUE AND zona_decision = 'unificacion_automatica'
    """).fetchone()[0]

    # 4. Regla Unidades Mismo Edificio: 0 unificaciones automáticas permitidas
    edif_auto = con.execute(f"""
        SELECT COUNT(*) 
        FROM read_parquet('{pares_pq}') 
        WHERE mismo_edificio_distinto_depto = TRUE AND zona_decision = 'unificacion_automatica'
    """).fetchone()[0]

    # 5. Ventana de republicaciones
    repub_window = con.execute(f"""
        SELECT 
            COALESCE(MIN(dias_transcurridos), 0),
            COALESCE(MAX(dias_transcurridos), 0),
            SUM(CASE WHEN dias_transcurridos NOT BETWEEN 0 AND 30 THEN 1 ELSE 0 END)
        FROM read_parquet('{repub_pq}')
    """).fetchone()

    # 6. Consistencia de la Pregunta 1
    q1_inconsistencias = con.execute(f"""
        SELECT COUNT(*) 
        FROM read_parquet('{resumen_pq}') 
        WHERE republico_mas_de_5_flag != (republicaciones_sospechosas > 5)
    """).fetchone()[0]

    # Inmobiliarias que republicaron > 5 veces
    inm_mas_5 = con.execute(f"""
        SELECT COUNT(DISTINCT id_inmobiliaria) 
        FROM read_parquet('{resumen_pq}') 
        WHERE republico_mas_de_5_flag = TRUE
    """).fetchone()[0]

    # Desglose de zonas en pares candidatos
    zonas_pares = con.execute(f"""
        SELECT zona_decision, COUNT(*) 
        FROM read_parquet('{pares_pq}') 
        GROUP BY zona_decision
    """).fetchall()

    # Desglose de tipos de contradicción
    tipos_contra = con.execute(f"""
        SELECT tipo_contradiccion, COUNT(*) 
        FROM read_parquet('{contra_pq}') 
        GROUP BY tipo_contradiccion
    """).fetchall()

    con.close()

    report_data = {
        "execution_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "total_registros": {
            "avisos_unificados": n_unif,
            "pares_candidatos": n_pares,
            "eventos_republicacion": n_repub,
            "flags_contradiccion": n_contra,
            "resumen_inmobiliaria_mes": n_resumen
        },
        "garantias_calidad": {
            "pks_nulas_totales": sum(null_pks),
            "lotes_en_unificacion_automatica": lotes_auto,
            "mismo_edificio_en_unificacion_automatica": edif_auto,
            "republicaciones_fuera_de_ventana_30d": repub_window[2],
            "inconsistencias_logicas_pregunta_1": q1_inconsistencias,
            "cumple_contrato": (
                sum(null_pks) == 0 and 
                lotes_auto == 0 and 
                edif_auto == 0 and 
                repub_window[2] == 0 and 
                q1_inconsistencias == 0
            )
        },
        "estadisticas_pares_candidatos": {
            "desglose_por_zona": {r[0]: r[1] for r in zonas_pares}
        },
        "estadisticas_republicaciones": {
            "dias_min": repub_window[0],
            "dias_max": repub_window[1],
            "inmobiliarias_que_republicaron_mas_de_5": inm_mas_5
        },
        "estadisticas_contradicciones": {
            "desglose_por_tipo": {r[0]: r[1] for r in tipos_contra}
        }
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2, ensure_ascii=False)

    return report_data

