"""Modelos, validación y métricas para decidir si dos avisos son la misma propiedad (entrega 2).

Decisiones de método (para la memoria técnica):
- Validación cruzada por grupos: los avisos del mismo grupo de propiedad (`id_grupo_propiedad` de Gold)
  quedan siempre del mismo lado; si no, el modelo "vería la respuesta" en el examen.
- Con ~400 pares no se separa un conjunto de prueba aparte: se usan predicciones fuera de muestra
  (cada par se predice con un modelo que no lo vio) y se repite con distintas particiones.
- El modelo se entrena sin pesos; el peso de muestreo solo se usa al medir, para que las métricas
  ponderadas hablen de la población de 3,9 millones de pares y no de la muestra.
- La métrica principal es la precisión (unificar mal es el error caro). Se informa el recall que se
  logra al exigir 90 % y 95 % de precisión. Con una muestra chica son cifras inestables.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from feature_engine.encoding import OneHotEncoder, RareLabelEncoder
from feature_engine.imputation import AddMissingIndicator, MeanMedianImputer
from feature_engine.outliers import Winsorizer
from feature_engine.transformation import LogCpTransformer
from feature_engine.wrappers import SklearnTransformerWrapper
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.ml.features import COLUMNAS_LOG, COLUMNAS_WINSOR, columnas_de

TOLERANCIA_AP = 0.02  # diferencias menores se consideran ruido con una muestra tan chica


@dataclass
class Experimento:
    id: str
    hipotesis: str
    modelo: str  # 'logistica' o 'boosting'
    grupos: list[str]
    cambio: str = ""
    referencia: str = "E00"
    imputar: bool = True
    indicadores_faltantes: bool = False
    log: bool = False
    winsor: bool = False
    excluir: tuple[str, ...] = ()  # columnas sueltas que se sacan de los grupos elegidos
    extra: dict = field(default_factory=dict)


# ------------------------------------------------------------------ grupos para la validación
def grupos_de_pares(feat: pd.DataFrame) -> np.ndarray:
    """Un identificador de grupo por par: pares que comparten aviso o grupo de propiedad van juntos."""
    padre: dict[str, str] = {}

    def find(x: str) -> str:
        padre.setdefault(x, x)
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            padre[ra] = rb

    for r in feat.itertuples():
        union(f"av:{r.surrogate_aviso_a}", f"av:{r.surrogate_aviso_b}")
        union(f"av:{r.surrogate_aviso_a}", f"g:{r.grupo_a}")
        union(f"av:{r.surrogate_aviso_b}", f"g:{r.grupo_b}")
    return np.array([find(f"av:{a}") for a in feat["surrogate_aviso_a"]])


# ------------------------------------------------------------------ métricas
def _recall_con_precision(y, p, w, objetivo: float) -> float:
    prec, rec, _ = precision_recall_curve(y, p, sample_weight=w)
    ok = prec[:-1] >= objetivo
    return float(rec[:-1][ok].max()) if ok.any() else 0.0


def metricas(y, p, w=None, umbral: float = 0.5) -> dict:
    """Métricas de un conjunto de predicciones. Las terminadas en `_pond` usan el peso de muestreo."""
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    w = None if w is None else np.asarray(w, dtype=float)
    out = {"n": int(len(y)), "positivos": int(y.sum()),
           "prevalencia": float(y.mean()),
           "prevalencia_pond": float(np.average(y, weights=w)) if w is not None else float(y.mean())}
    if y.sum() in (0, len(y)):
        return out | {k: np.nan for k in ("AP", "AP_pond", "precision", "recall", "precision_pond", "recall_pond",
                                          "recall@P90", "recall@P95", "recall@P90_pond", "recall@P95_pond")}
    out["AP"] = float(average_precision_score(y, p))
    out["AP_pond"] = float(average_precision_score(y, p, sample_weight=w))
    pred = p >= umbral
    ww = np.ones(len(y)) if w is None else w
    for sufijo, peso in (("", np.ones(len(y))), ("_pond", ww)):
        tp = peso[pred & (y == 1)].sum()
        fp = peso[pred & (y == 0)].sum()
        fn = peso[~pred & (y == 1)].sum()
        out[f"precision{sufijo}"] = float(tp / (tp + fp)) if tp + fp > 0 else np.nan
        out[f"recall{sufijo}"] = float(tp / (tp + fn)) if tp + fn > 0 else np.nan
    for objetivo in (0.90, 0.95):
        etiqueta = int(objetivo * 100)
        out[f"recall@P{etiqueta}"] = _recall_con_precision(y, p, None, objetivo)
        out[f"recall@P{etiqueta}_pond"] = _recall_con_precision(y, p, w, objetivo)
    return out


def linea_base(score, y, w, umbrales=(0.8, 0.9, 1.0)) -> dict:
    """Regla simple sin aprender nada: 'es duplicado si el puntaje de similitud pasa de X'."""
    por_umbral = {u: metricas(y, score, w, umbral=u) for u in umbrales}
    return {"puntaje_como_ranking": metricas(y, score, w, umbral=umbrales[1]), "por_umbral": por_umbral}


# ------------------------------------------------------------------ pipelines
def armar_pipeline(exp: Experimento, num: list[str], cat: list[str]) -> Pipeline:
    """Preprocesa con recetas de Galli (Feature-engine) y agrega el modelo de la familia pedida."""
    pasos = []
    if exp.indicadores_faltantes and num:
        pasos.append(("indicador_faltantes", AddMissingIndicator(variables=num, missing_only=True)))
    if exp.imputar and num:
        pasos.append(("imputar_mediana", MeanMedianImputer(imputation_method="median", variables=num)))
    if exp.log:
        logs = [c for c in COLUMNAS_LOG if c in num]
        if logs:
            pasos.append(("log", LogCpTransformer(variables=logs, C=1)))
    if exp.winsor:
        recortar = [c for c in COLUMNAS_WINSOR if c in num]
        if recortar:  # se recorta el 5 % superior de las columnas continuas
            pasos.append(("recorte_extremos", Winsorizer(capping_method="quantiles", tail="right", fold=0.05,
                                                         variables=recortar)))
    if cat:
        pasos.append(("agrupar_raras", RareLabelEncoder(tol=0.05, n_categories=2, variables=cat,
                                                        replace_with="otras", ignore_format=True)))
        pasos.append(("one_hot", OneHotEncoder(variables=cat, ignore_format=True)))
    if exp.modelo == "logistica":
        if not exp.imputar:
            raise ValueError("La regresión logística necesita imputar los faltantes")
        pasos.append(("escalar", SklearnTransformerWrapper(StandardScaler())))
        pasos.append(("modelo", LogisticRegression(C=1.0, class_weight="balanced", max_iter=5000)))
    elif exp.modelo == "boosting":
        pasos.append(("modelo", HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=10, l2_regularization=1.0,
            random_state=0)))
    else:
        raise ValueError(f"Modelo desconocido: {exp.modelo}")
    return Pipeline(pasos)


def preparar_matriz(feat: pd.DataFrame, num: list[str], cat: list[str]) -> pd.DataFrame:
    X = feat[num + cat].copy()
    for c in num:
        X[c] = pd.to_numeric(X[c], errors="coerce").astype(float)
    for c in cat:
        X[c] = X[c].fillna("sin_dato").astype(str)
    return X


# ------------------------------------------------------------------ evaluación
def evaluar_experimento(exp: Experimento, feat: pd.DataFrame, y, w, grupos, repeticiones: int = 5,
                        k: int = 5, umbral: float = 0.5, semilla: int = 0) -> tuple[dict, pd.Series]:
    """Validación cruzada por grupos repetida. Devuelve métricas (media y desvío) y la predicción fuera de muestra."""
    num, cat = columnas_de(exp.grupos)
    num = [c for c in num if c not in exp.excluir and feat[c].notna().any()]
    cat = [c for c in cat if c not in exp.excluir]
    X = preparar_matriz(feat, num, cat)
    y = np.asarray(y).astype(int)
    w = np.asarray(w, dtype=float)
    k = max(2, min(k, int(np.bincount(y).min()), len(set(grupos))))
    por_repeticion, oof = [], np.zeros((repeticiones, len(y)))
    for r in range(repeticiones):
        cv = StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=semilla + r)
        for tr, te in cv.split(X, y, grupos):
            # Una columna sin dos valores distintos en el entrenamiento (pistas de texto muy raras) no se
            # puede aprender y hace fallar al boosting: se deja afuera solo en esa partición.
            usar = [c for c in num if X[c].iloc[tr].nunique() >= 2]
            modelo = armar_pipeline(exp, usar, cat)
            modelo.fit(X.iloc[tr][usar + cat], y[tr])
            oof[r, te] = modelo.predict_proba(X.iloc[te][usar + cat])[:, 1]
        por_repeticion.append(metricas(y, oof[r], w, umbral=umbral))
    tabla = pd.DataFrame(por_repeticion)
    resumen = {f"{c}_media": float(tabla[c].mean()) for c in tabla.columns if c not in ("n", "positivos")}
    resumen |= {f"{c}_desvio": float(tabla[c].std(ddof=0)) for c in ("AP", "AP_pond", "recall@P90", "recall@P95")}
    resumen |= {"n": int(len(y)), "positivos": int(y.sum()), "n_variables": len(num) + len(cat), "k": k,
                "repeticiones": repeticiones}
    return resumen, pd.Series(oof.mean(axis=0), index=feat.index, name=exp.id)


def veredicto(delta_ap: float) -> str:
    if np.isnan(delta_ap):
        return "sin_dato"
    if delta_ap > TOLERANCIA_AP:
        return "mejora"
    if delta_ap < -TOLERANCIA_AP:
        return "empeora"
    return "sin_cambio_apreciable"


def umbral_elegido_aparte(y, p, w, grupos, precision_objetivo: float = 0.95, minimo_pares: int = 5,
                          repeticiones: int = 20, k: int = 5, semilla: int = 100) -> dict:
    """Rendimiento cuando el umbral de cada par se elige mirando solo los pares de las otras particiones.

    En cada partición se toma el umbral más bajo que alcanza la precisión pedida en el resto (con al menos
    `minimo_pares` marcados) y se aplica a la partición apartada; si ninguno la alcanza, no se marca nada.
    Devuelve promedios entre repeticiones. Es una aproximación: `p` ya viene calculada (fuera de muestra) y
    el modelo y sus variables siguen elegidos con estos mismos datos.
    """
    y, p, w = np.asarray(y).astype(int), np.asarray(p, float), np.asarray(w, float)
    grilla = np.round(np.arange(0.05, 1.0, 0.01), 2)
    filas = []
    for r in range(repeticiones):
        marcado = np.zeros(len(y), bool)
        cv = StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=semilla + r)
        for tr, te in cv.split(p, y, grupos):
            umbral = next((u for u in grilla if (p[tr] >= u).sum() >= minimo_pares
                           and y[tr][p[tr] >= u].mean() >= precision_objetivo), np.inf)
            marcado[te] = p[te] >= umbral
        tp, fp = marcado & (y == 1), marcado & (y == 0)
        filas.append({"precision": tp.sum() / marcado.sum() if marcado.any() else np.nan,
                      "recall": tp.sum() / (y == 1).sum(),
                      "duplicados_encontrados": tp.sum(), "falsos_positivos": fp.sum(),
                      "precision_pond": w[tp].sum() / w[marcado].sum() if marcado.any() else np.nan})
    return pd.DataFrame(filas).mean().to_dict()


def tabla_umbrales(y, p, w, umbrales=None) -> pd.DataFrame:
    """Qué pasa con cada umbral: cuántos pares se unificarían y con qué precisión y recall."""
    y, p, w = np.asarray(y).astype(int), np.asarray(p, float), np.asarray(w, float)
    filas = []
    for u in (umbrales if umbrales is not None else np.round(np.arange(0.1, 1.0, 0.1), 2)):
        pred = p >= u
        tp, fp, fn = (pred & (y == 1)).sum(), (pred & (y == 0)).sum(), (~pred & (y == 1)).sum()
        tpw, fpw = w[pred & (y == 1)].sum(), w[pred & (y == 0)].sum()
        filas.append({"umbral": u, "pares_sobre_umbral": int(pred.sum()), "falsos_positivos": int(fp),
                      "precision": tp / (tp + fp) if tp + fp else np.nan,
                      "recall": tp / (tp + fn) if tp + fn else np.nan,
                      "precision_pond": tpw / (tpw + fpw) if tpw + fpw else np.nan,
                      "pares_poblacion_sobre_umbral": float(w[pred].sum())})
    return pd.DataFrame(filas)
