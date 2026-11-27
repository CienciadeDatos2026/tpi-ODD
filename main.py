"""Punto de entrada único (Single-Command Runner) para el pipeline completo de Properati.

Ejecuta de punta a punta las tres capas de la arquitectura Lakehouse:
1. Capa Bronze: Ingesta cruda inmutable con batch_id y manifiesto de auditoría.
2. Capa Silver: Limpieza, tipificación, georreferenciación y ASOF Join de tipo de cambio.
3. Capa Gold: Modelado analítico, deduplicación espacial, republicaciones y flags de contradicción.

Uso:
    python main.py             # Ejecuta el pipeline completo (Bronze -> Silver -> Gold)
    python main.py --layer gold # Ejecuta solo una capa específica
    python main.py --layer estrella # Solo republica el esquema estrella sobre el Gold existente
"""

import sys
import time
import argparse
import datetime
from pathlib import Path

from src.bronze.ingest_manager import run_bronze_ingestion
from src.silver.transform_manager import transform_silver
from src.gold.build_gold import build_gold
from src.gold.star_schema import build_estrella


def print_banner(text: str) -> None:
    sep = "=" * 80
    print(f"\n{sep}\n  {text}\n{sep}\n")


def run_pipeline(layer: str = "all") -> int:
    t_start = time.time()
    print_banner("PIPELINE END-TO-END PROPERATI (BRONZE -> SILVER -> GOLD)")
    print(f"Fecha de ejecución: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Modo seleccionado: {layer.upper()}\n")

    try:
        # 1. Capa Bronze
        if layer in ("all", "bronze"):
            print_banner("CAPA 1: INGESTA BRONZE")
            t_b = time.time()
            bronze_summary = run_bronze_ingestion()
            print(f"\n[OK] Capa Bronze finalizada con éxito en {time.time() - t_b:.2f} s")

        # 2. Capa Silver
        if layer in ("all", "silver"):
            print_banner("CAPA 2: TRANSFORMACIÓN Y NORMALIZACIÓN SILVER")
            t_s = time.time()
            silver_summary = transform_silver()
            print(f"\n[OK] Capa Silver finalizada con éxito en {time.time() - t_s:.2f} s")

        # 3. Capa Gold
        if layer in ("all", "gold"):
            print_banner("CAPA 3: MODELADO Y CALIDAD GOLD")
            t_g = time.time()
            gold_summary = build_gold()
            print(f"\n[OK] Capa Gold finalizada con éxito en {time.time() - t_g:.2f} s")

        # 3b. Solo el esquema estrella, sin recalcular Gold (ya se arma dentro de la capa Gold)
        if layer == "estrella":
            print_banner("ESQUEMA ESTRELLA SOBRE GOLD")
            t_e = time.time()
            estrella = build_estrella()
            if not estrella["cumple_integridad"]:
                print("[AVISO] Hay claves duplicadas o FK huérfanas; ver gold_estrella_report.json")
            print(f"\n[OK] Esquema estrella publicado en {time.time() - t_e:.2f} s")

        t_total = time.time() - t_start
        print_banner(f"PIPELINE COMPLETADO EXITOSAMENTE EN {t_total:.2f} SEGUNDOS")
        return 0

    except Exception as e:
        print(f"\n[ERROR FATAL] Fallo en la ejecución del pipeline: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Ejecutor maestro del pipeline de datos Properati.")
    parser.add_argument(
        "--layer",
        choices=["all", "bronze", "silver", "gold", "estrella"],
        default="all",
        help="Capa a ejecutar (default: all)."
    )
    args = parser.parse_args()
    exit_code = run_pipeline(args.layer)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

