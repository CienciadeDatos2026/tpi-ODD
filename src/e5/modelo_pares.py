"""El modelo de E3 (T08) como herramienta: ¿estos dos avisos son la misma propiedad?

Se entrena una sola vez con los 314 pares etiquetados, con las mismas variables y la misma receta que T08,
y se guarda junto con el vocabulario de TF-IDF en `artifacts/e5/modelo_t08.joblib` (no se versiona).
Después, puntuar pares nuevos no necesita volver a entrenar ni ajustar TF-IDF.

Umbrales de E3 (zonas de decisión, siempre con revisión humana): probabilidad >= 0,73 "revisar primero";
entre 0,50 y 0,73 "revisar después"; menos de 0,50, no unificar.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.e5.motivos import resumir
from src.ml.features import columnas_de, construir_features
from src.ml.modelado import armar_pipeline, preparar_matriz
from src.ml.rutas import carpeta_etiquetas
from src.nlp.experimentos import EXPERIMENTOS_TEXTO
from src.nlp.variables import (ajustar_tfidf, corpus_catalogo, textos_de_pares, variables_de_texto_generico,
                               variables_de_textos)
from src.utils.paths import get_project_root

# Las variables recorren todos los avisos de Gold (muestra de TF-IDF, repeticiones de la descripción):
# con el límite por defecto de DuckDB (1 GB) no alcanza. Se puede cambiar con ODD_MEMORY_LIMIT.
os.environ.setdefault("ODD_MEMORY_LIMIT", "3GB")

UMBRAL_REVISAR_PRIMERO = 0.73
UMBRAL_REVISAR_DESPUES = 0.50
EXPERIMENTO = "T08"


def ruta_modelo() -> Path:
    return get_project_root() / "artifacts" / "e5" / "modelo_t08.joblib"


def _variables(id_pares: list[str], tfidf, gold: Path | None = None) -> pd.DataFrame:
    textos = textos_de_pares(id_pares, gold)
    texto = variables_de_textos(textos, tfidf).join(variables_de_texto_generico(id_pares, gold))
    return construir_features(id_pares, gold).join(texto)


def entrenar(ruta: Path | None = None) -> Path:
    """Entrena T08 con todos los pares etiquetados y lo guarda. Tarda unos minutos (TF-IDF sobre 60.000 avisos)."""
    etiquetas = pd.read_csv(carpeta_etiquetas() / "etiquetas_finales.csv").dropna(subset=["y"])
    ids = etiquetas["id_par"].tolist()
    textos = textos_de_pares(ids)
    avisos = set(textos["surrogate_aviso_a"]) | set(textos["surrogate_aviso_b"])
    tfidf = ajustar_tfidf(corpus_catalogo(excluir=avisos))  # igual que en E3: sin los avisos etiquetados
    feat = construir_features(ids).join(variables_de_textos(textos, tfidf)).join(variables_de_texto_generico(ids))
    y = etiquetas.set_index("id_par").loc[feat.index, "y"].astype(int).to_numpy()

    exp = {e.id: e for e in EXPERIMENTOS_TEXTO}[EXPERIMENTO]
    num, cat = columnas_de(exp.grupos)
    num = [c for c in num if feat[c].nunique() >= 2]  # igual que en E3: sin columnas constantes
    modelo = armar_pipeline(exp, num, cat).fit(preparar_matriz(feat, num, cat), y)

    ruta = Path(ruta or ruta_modelo())
    ruta.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"modelo": modelo, "tfidf": tfidf, "num": num, "cat": cat, "experimento": EXPERIMENTO,
                 "n_pares": len(y), "duplicados": int(y.sum())}, ruta)
    cargar.cache_clear()
    return ruta


@lru_cache(maxsize=1)
def cargar() -> dict:
    ruta = ruta_modelo()
    if not ruta.exists():
        raise FileNotFoundError(f"Falta {ruta}. Entrenarlo con: python -m src.e5.modelo_pares")
    return joblib.load(ruta)


def zona(probabilidad: float) -> str:
    if probabilidad >= UMBRAL_REVISAR_PRIMERO:
        return "revisar_primero"
    if probabilidad >= UMBRAL_REVISAR_DESPUES:
        return "revisar_despues"
    return "no_unificar"


def puntuar(id_pares: list[str], gold: Path | None = None) -> pd.Series:
    """Probabilidad de que cada par sea la misma propiedad, en el mismo orden que `id_pares`.

    `gold` permite puntuar pares de una copia de Gold (los avisos cargados por CSV). En `.attrs["motivos"]` va,
    por par, qué sube y qué baja su probabilidad (ver `motivos.py`)."""
    if not id_pares:
        return pd.Series(dtype=float)
    art = cargar()
    feat = _variables(list(dict.fromkeys(id_pares)), art["tfidf"], gold)
    X = preparar_matriz(feat, art["num"], art["cat"])
    modelo = art["modelo"]
    p = modelo.predict_proba(X)[:, 1]
    salida = pd.Series(np.round(p, 3), index=feat.index).loc[id_pares]
    # Aporte de cada variable en la regresión logística: valor estandarizado por su peso.
    matriz = modelo[:-1].transform(X)
    aportes = matriz * modelo[-1].coef_[0]
    salida.attrs["motivos"] = {par: resumir(aportes.loc[par].to_dict(), X.loc[par].to_dict()) for par in X.index}
    return salida


if __name__ == "__main__":
    print("Entrenando T08 con los pares etiquetados...")
    print("Guardado en", entrenar())
