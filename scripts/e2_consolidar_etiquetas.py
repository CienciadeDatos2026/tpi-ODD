"""Junta las planillas completadas y arma las etiquetas finales (entrega 2).

Uso (desde la raíz del proyecto):
    python scripts/e2_consolidar_etiquetas.py

Lee:  etiquetas/muestra_maestra.csv, etiquetas/respuestas/pares_<nombre>.xlsx
      etiquetas/resolucion_conflictos.csv (opcional, se completa a mano)
Crea: etiquetas/etiquetas_finales.csv, etiquetas/resolucion_conflictos.csv, etiquetas/resumen_etiquetado.json
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.ml.etiquetado import consolidar, leer_respuestas  # noqa: E402
from src.ml.muestreo import carpeta_etiquetas  # noqa: E402


def main() -> None:
    base = carpeta_etiquetas()
    maestra = pd.read_csv(base / "muestra_maestra.csv")
    respuestas = leer_respuestas(base / "respuestas")
    ruta_res = base / "resolucion_conflictos.csv"
    resolucion = pd.read_csv(ruta_res) if ruta_res.exists() else None

    r = consolidar(maestra, respuestas, resolucion)
    r["finales"].to_csv(base / "etiquetas_finales.csv", index=False)
    if len(r["conflictos"]):
        # Se conservan las resoluciones ya cargadas para no perder trabajo al volver a correr.
        if resolucion is not None:
            previa = resolucion.set_index("id_par")["etiqueta_final"]
            r["conflictos"]["etiqueta_final"] = r["conflictos"]["id_par"].map(previa).fillna("")
        r["conflictos"].to_csv(ruta_res, index=False)
    (base / "resumen_etiquetado.json").write_text(json.dumps(r["resumen"], indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r["resumen"], indent=2, ensure_ascii=False))
    if r["resumen"]["pares_en_conflicto"]:
        print(f"\nHay {r['resumen']['pares_en_conflicto']} desacuerdos. Completar la columna etiqueta_final en {ruta_res}")
        print("(valores: misma, distinta, distinta_mismo_edificio, no_se) y volver a correr este script.")


if __name__ == "__main__":
    main()
