"""Embeddings locales del título y la descripción (entrega 3).

Modelo multilingüe MiniLM en formato ONNX, vía `fastembed`. Corre en la computadora: la primera vez baja el
modelo (0,22 GB) de Hugging Face a `artifacts/modelos/`; los textos no se envían a ningún servicio. Recibe
textos ya enmascarados.

El modelo lee hasta 128 tokens por vez: cada texto se parte en tramos de `PALABRAS_POR_TRAMO` palabras
(como máximo `MAX_TRAMOS`; lo que sigue se ignora) y se promedian los vectores de sus tramos.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from src.utils.paths import get_project_root

MODELO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
PALABRAS_POR_TRAMO = 70
MAX_TRAMOS = 8

Codificador = Callable[[list[str]], np.ndarray]


def cargar_codificador(carpeta: Path | None = None) -> Codificador:
    """Devuelve una función que convierte una lista de textos en una matriz de vectores."""
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")  # sin datos de uso hacia Hugging Face
    from fastembed import TextEmbedding  # importación demorada: solo la necesita quien usa embeddings

    modelo = TextEmbedding(MODELO, cache_dir=str(carpeta or get_project_root() / "artifacts" / "modelos"))
    return lambda textos: np.asarray(list(modelo.embed(textos)), dtype=float)


def tramos(texto: str) -> list[str]:
    palabras = texto.split()[:PALABRAS_POR_TRAMO * MAX_TRAMOS]
    return [" ".join(palabras[i:i + PALABRAS_POR_TRAMO]) for i in range(0, len(palabras), PALABRAS_POR_TRAMO)]


def _normalizar(v: np.ndarray) -> np.ndarray:
    return v / np.clip(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12, None)


def vectores(textos: list[str], codificar: Codificador) -> dict[str, np.ndarray]:
    """Un vector de norma 1 por cada texto distinto que no esté vacío."""
    partes = {t: tramos(t) for t in dict.fromkeys(textos)}
    partes = {t: p for t, p in partes.items() if p}
    if not partes:
        return {}
    matriz = _normalizar(codificar([tramo for p in partes.values() for tramo in p]))
    cortes = np.cumsum([len(p) for p in partes.values()])[:-1]
    return {t: _normalizar(bloque.mean(axis=0)) for t, bloque in zip(partes, np.split(matriz, cortes))}


def variables_de_embeddings(textos: pd.DataFrame, codificar: Codificador | None = None) -> pd.DataFrame:
    """Parecido coseno entre las descripciones y entre los títulos de cada par. Sin dato si falta un texto."""
    codificar = codificar or cargar_codificador()
    out = pd.DataFrame(index=textos.index)
    for campo, columna in (("descripcion", "sim_desc_emb"), ("titulo", "sim_titulo_emb")):
        a, b = textos[f"{campo}_a"], textos[f"{campo}_b"]
        v = vectores([*a, *b], codificar)
        out[columna] = [float(np.clip(v[x] @ v[y], -1, 1)) if x in v and y in v else np.nan for x, y in zip(a, b)]
    return out
