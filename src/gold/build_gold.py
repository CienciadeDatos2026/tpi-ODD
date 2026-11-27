"""Orquestador maestro de la capa Gold.

Ejecuta secuencialmente la construcción de:
1. avisos_unificados.parquet
2. pares_candidatos.parquet (bloqueo anti-boundary effect y reglas de negocio)
3. eventos_republicacion.parquet (baja -> alta del mismo aviso, desde el historial)
4. flags_contradiccion.parquet (auditoría Regex/NLP ficha vs. texto)
5. resumen_inmobiliaria_mes.parquet (agregación que responde la Pregunta 1)
6. gold_quality_report.json (validación contractual automática)
7. gold_estrella.duckdb (esquema estrella de consumo sobre los Parquet anteriores)
"""

import time
import json
from pathlib import Path
from typing import Dict, Any
import duckdb
from src.utils.database import connect_analytics

from src.utils.paths import get_silver_dir, get_gold_dir
from src.gold.blocking import build_avisos_unificados, build_pares_candidatos
from src.gold.republications import build_eventos_republicacion
from src.gold.contradictions import build_flags_contradiccion
from src.gold.aggregator import build_resumen_inmobiliaria_mes
from src.gold.quality import generate_gold_quality_report
from src.gold.star_schema import build_estrella


def build_gold() -> Dict[str, Any]:
    """Ejecuta el pipeline completo de la capa Gold."""
    t_start = time.time()
    silver_dir = get_silver_dir()
    gold_dir = get_gold_dir()

    print("=== Iniciando Construcción Capa Gold (Modelos Especializados) ===")
    con = connect_analytics()
    con.execute("SET preserve_insertion_order = false;")

    # 1. Avisos Unificados
    print("-> 1/5. Construyendo avisos_unificados.parquet...")
    t0 = time.time()
    n_unif = build_avisos_unificados(con, silver_dir, gold_dir)
    print(f"   [OK] avisos_unificados persistido ({n_unif:,} filas en {time.time() - t0:.2f} s)")

    # 2. Pares Candidatos
    print("-> 2/5. Construyendo pares_candidatos.parquet (Bloqueo Anti-Boundary Effect)...")
    t0 = time.time()
    n_pares = build_pares_candidatos(con, gold_dir)
    print(f"   [OK] pares_candidatos persistido ({n_pares:,} pares en {time.time() - t0:.2f} s)")

    # 3. Eventos de Republicación
    print("-> 3/5. Construyendo eventos_republicacion.parquet (desde el historial de publicación)...")
    t0 = time.time()
    n_repub = build_eventos_republicacion(con, silver_dir, gold_dir)
    print(f"   [OK] eventos_republicacion persistido ({n_repub:,} secuencias en {time.time() - t0:.2f} s)")

    # 4. Flags de Contradicción
    print("-> 4/5. Construyendo flags_contradiccion.parquet (Auditoría Ficha vs. Texto)...")
    t0 = time.time()
    n_contra = build_flags_contradiccion(con, gold_dir)
    print(f"   [OK] flags_contradiccion persistido ({n_contra:,} alertas en {time.time() - t0:.2f} s)")

    # 5. Resumen Inmobiliaria Mes
    print("-> 5/5. Construyendo resumen_inmobiliaria_mes.parquet (Pregunta 1 de Gerencia)...")
    t0 = time.time()
    n_resumen = build_resumen_inmobiliaria_mes(con, silver_dir, gold_dir)
    print(f"   [OK] resumen_inmobiliaria_mes persistido ({n_resumen:,} registros en {time.time() - t0:.2f} s)")

    con.close()

    # 6. Reporte de Calidad
    print("-> 6/6. Verificando contrato de datos y generando gold_quality_report.json...")
    report_path = gold_dir / "gold_quality_report.json"
    report = generate_gold_quality_report(gold_dir, report_path)
    if not report['garantias_calidad']['cumple_contrato']:
        raise ValueError('Fallaron controles técnicos Gold; consultar gold_quality_report.json.')

    # 7. Esquema estrella (vistas de consumo sobre Gold; Konieczny cap. 8, Denormalizer)
    print("-> 7/7. Publicando esquema estrella en gold_estrella.duckdb...")
    t0 = time.time()
    estrella = build_estrella(gold_dir, silver_dir)
    estado = "OK" if estrella["cumple_integridad"] else "AVISO: hay claves duplicadas o FK huérfanas"
    print(f"   [{estado}] estrella publicada en {time.time() - t0:.2f} s (ver gold_estrella_report.json)")

    elapsed_total = time.time() - t_start
    print(f"=== Construcción Capa Gold Finalizada con Éxito en {elapsed_total:.2f} s ===")
    return report


if __name__ == "__main__":
    rep = build_gold()
    print(json.dumps(rep, indent=2))

