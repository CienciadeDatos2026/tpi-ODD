"""Genera la muestra de pares y las planillas para etiquetar a mano (entrega 2).

Uso (desde la raíz del proyecto):
    python scripts/e2_preparar_etiquetado.py            # muestra de 400 pares, semilla 42

Escribe en etiquetas/:
    muestra_maestra.csv          # con puntaje, estrato y pesos. NO abrir antes de etiquetar.
    para_etiquetar/pares_<nombre>.xlsx   # una planilla por integrante, sin puntaje
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.ml.etiquetado import escribir_planillas  # noqa: E402
from src.ml.muestreo import agregar_detalle, asignar_etiquetadores, carpeta_etiquetas, muestrear_pares  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--dobles", type=int, default=100, help="pares que etiquetan dos personas")
    args = ap.parse_args()

    carpeta = carpeta_etiquetas()
    carpeta.mkdir(exist_ok=True)
    print("1/4 Muestreando pares por estrato...")
    muestra = muestrear_pares(semilla=args.semilla)
    print(muestra.groupby("estrato").agg(n=("id_par", "size"), poblacion=("n_poblacion_estrato", "first")).to_string())
    print("2/4 Sumando datos legibles de cada aviso...")
    muestra = agregar_detalle(muestra)
    print("3/4 Asignando etiquetadores...")
    muestra = asignar_etiquetadores(muestra, n_dobles=args.dobles, semilla=args.semilla)
    muestra.to_csv(carpeta / "muestra_maestra.csv", index=False, encoding="utf-8")
    print("4/4 Escribiendo planillas...")
    cuentas = escribir_planillas(muestra, carpeta / "para_etiquetar", semilla=args.semilla)
    print("Pares por integrante:", cuentas)
    print(f"Total en la muestra: {len(muestra)} pares ({int(muestra['doble'].sum())} los ve más de una persona)")


if __name__ == "__main__":
    main()
