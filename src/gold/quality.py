"""Módulo de validación contractual y reporte automático de calidad de la capa Gold."""

from pathlib import Path
from typing import Dict, Any
import datetime
import json
import duckdb
from src.utils.database import connect_analytics


def generate_gold_quality_report(gold_dir: Path, report_path: Path) -> Dict[str, Any]:
    """Valida los contratos de datos y genera gold_quality_report.json."""
    con = connect_analytics()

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

    # 5. Republicaciones: orden temporal válido y coherencia de la ventana provisoria de 30 días
    repub_window = con.execute(f"""
        SELECT
            COALESCE(MIN(dias_transcurridos), 0),
            COALESCE(MAX(dias_transcurridos), 0),
            COALESCE(SUM(CASE WHEN dias_transcurridos < 1 OR fecha_alta_nuevo <= fecha_baja_anterior THEN 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN dentro_ventana_30d != (dias_transcurridos <= 30) THEN 1 ELSE 0 END), 0),
            COALESCE(SUM(dentro_ventana_30d::INT), 0),
            COUNT(*),
            COALESCE(SUM((id_inmobiliaria IS NULL)::INT), 0)
        FROM read_parquet('{repub_pq}')
    """).fetchone()

    # 6. Consistencia de la Pregunta 1
    q1_inconsistencias = con.execute(f"""
        SELECT COUNT(*) 
        FROM read_parquet('{resumen_pq}') 
        WHERE republico_mas_de_5_flag != (republicaciones_mes > 5)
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

    # Pares: evidencia comparable suficiente y score válido
    pares_evidencia_insuficiente, pares_score_invalido = con.execute(f"""
        SELECT
            COALESCE(SUM((peso_evidencia < 0.5 OR peso_evidencia IS NULL)::INT), 0),
            COALESCE(SUM((score_similitud_global IS NULL OR score_similitud_global < 0 OR score_similitud_global > 1)::INT), 0)
        FROM read_parquet('{pares_pq}')
    """).fetchone()

    # Desglose de tipos de contradicción
    tipos_contra = con.execute(f"""
        SELECT tipo_contradiccion, COUNT(*) 
        FROM read_parquet('{contra_pq}') 
        GROUP BY tipo_contradiccion
    """).fetchall()

    primary_keys = {
        'avisos_unificados': ('surrogate_aviso_id',),
        'pares_candidatos': ('id_par',),
        'eventos_republicacion': ('id_republicacion',),
        'flags_contradiccion': ('id_contradiccion',),
        'resumen_inmobiliaria_mes': ('id_inmobiliaria', 'anio_mes'),
    }
    duplicates = {}
    for table, keys in primary_keys.items():
        path = (gold_dir / (table + '.parquet')).as_posix()
        expression = keys[0] if len(keys) == 1 else '(' + ','.join(keys) + ')'
        duplicates[table] = con.execute(f"SELECT count(*)-count(DISTINCT {expression}) FROM read_parquet('{path}')").fetchone()[0]
    foreign_keys = {}
    agencies = (gold_dir.parent / '2-silver/silver_inmobiliarias.parquet').as_posix()
    for table, column, parent_path, parent_key in (
        ('avisos_unificados', 'id_inmobiliaria', agencies, 'id_inmobiliaria'),
        ('pares_candidatos', 'surrogate_aviso_a', unif_pq, 'surrogate_aviso_id'),
        ('pares_candidatos', 'surrogate_aviso_b', unif_pq, 'surrogate_aviso_id'),
        ('eventos_republicacion', 'surrogate_aviso_id', unif_pq, 'surrogate_aviso_id'),
        ('eventos_republicacion', 'id_inmobiliaria', agencies, 'id_inmobiliaria'),
        ('flags_contradiccion', 'surrogate_aviso_id', unif_pq, 'surrogate_aviso_id'),
        ('resumen_inmobiliaria_mes', 'id_inmobiliaria', agencies, 'id_inmobiliaria'),
    ):
        path = (gold_dir / (table + '.parquet')).as_posix()
        foreign_keys[table + '.' + column] = con.execute(f"""
            SELECT count(*) FROM read_parquet('{path}') child
            LEFT JOIN read_parquet('{parent_path}') parent ON child.{column}=parent.{parent_key}
            WHERE child.{column} IS NOT NULL AND parent.{parent_key} IS NULL
        """).fetchone()[0]
    con.close()

    report_data = {
        "execution_timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "alcance": "Controles técnicos de estructura e integridad; no certifica identidad de propiedades, precisión de alertas ni infracciones.",
        "modo_decision": "E1: todas las sugerencias se envían a revisión humana.",
        "total_registros": {
            "avisos_unificados": n_unif,
            "pares_candidatos": n_pares,
            "eventos_republicacion": n_repub,
            "flags_contradiccion": n_contra,
            "resumen_inmobiliaria_mes": n_resumen
        },
        "garantias_calidad": {
            "pks_nulas_totales": sum(null_pks),
            "pks_duplicadas_por_tabla": duplicates,
            "fks_huerfanas_por_relacion": foreign_keys,
            "lotes_en_unificacion_automatica": lotes_auto,
            "mismo_edificio_en_unificacion_automatica": edif_auto,
            "republicaciones_con_orden_temporal_invalido": repub_window[2],
            "republicaciones_flag_ventana_inconsistente": repub_window[3],
            "inconsistencias_logicas_pregunta_1": q1_inconsistencias,
            "pares_con_evidencia_insuficiente": pares_evidencia_insuficiente,
            "pares_con_score_invalido": pares_score_invalido,
            "cumple_contrato": (
                sum(null_pks) == 0 and sum(duplicates.values()) == 0 and sum(foreign_keys.values()) == 0 and
                lotes_auto == 0 and 
                edif_auto == 0 and 
                repub_window[2] == 0 and 
                repub_window[3] == 0 and 
                q1_inconsistencias == 0 and
                pares_evidencia_insuficiente == 0 and
                pares_score_invalido == 0
            )
        },
        "estadisticas_pares_candidatos": {
            "desglose_por_zona": {r[0]: r[1] for r in zonas_pares}
        },
        "estadisticas_republicaciones": {
            "dias_min": repub_window[0],
            "dias_max": repub_window[1],
            "total_eventos": repub_window[5],
            "dentro_ventana_30d": repub_window[4],
            "sin_inmobiliaria_informada": repub_window[6],
            "inmobiliarias_con_mas_de_5_en_algun_mes": inm_mas_5
        },
        "estadisticas_contradicciones": {
            "desglose_por_tipo": {r[0]: r[1] for r in tipos_contra}
        }
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2, ensure_ascii=False)

    return report_data

