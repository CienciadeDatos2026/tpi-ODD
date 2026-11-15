"""Genera notebooks/E2-features-modelos/04_features_modelos.ipynb (sin ejecutar).

Uso:  python scripts/generate_e2_notebook.py
El notebook necesita etiquetas/etiquetas_finales.csv (ver etiquetas/README.md).
"""
from pathlib import Path

import nbformat as nbf

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "notebooks" / "E2-features-modelos" / "04_features_modelos.ipynb"

celdas = []


def md(texto: str) -> None:
    celdas.append(nbf.v4.new_markdown_cell(texto.strip("\n")))


def code(texto: str) -> None:
    celdas.append(nbf.v4.new_code_cell(texto.strip("\n")))


md("""
# Entrega 2 · Variables y modelos: ¿estos dos avisos son la misma propiedad?

**Equipo 9 · ODD · Situación 9 (Avisos a unificar o corregir).**

## Qué hace este notebook, en simple

1. Toma los pares de avisos que el equipo **etiquetó a mano** (misma propiedad / distinta).
2. Calcula **variables**: columnas que describen cada par (diferencia de precio, distancia, historial de la inmobiliaria...).
3. Mide una **línea base**: la regla simple "es duplicado si el puntaje de similitud pasa de X".
4. Prueba **experimentos** uno por uno. Cada uno es una hipótesis y se mide contra la línea base. Queda todo en la **bitácora**.
5. Compara **dos familias de modelos** (regresión logística y árboles con boosting).
6. Mira **dónde se equivoca** el mejor modelo y propone zonas de decisión (unificar solo / revisar / no unificar).

**Lo que más importa para el negocio:** no unificar avisos que son distintos (una inmobiliaria pierde una publicación paga). Por eso la métrica principal es la **precisión**.

> Requisito: haber corrido `scripts/e2_consolidar_etiquetas.py` (ver `etiquetas/README.md`).
""")

code("""
import json
import sys
from pathlib import Path

RAIZ = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "src").exists() and (p / "main.py").exists())
sys.path.insert(0, str(RAIZ))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import Markdown, display
from sklearn.metrics import precision_recall_curve

from src.ml.experimentos import EXPERIMENTOS, correr_experimentos, guardar_explicacion
from src.ml.features import DESCRIPCIONES, GRUPOS_FEATURES, construir_features
from src.ml.modelado import grupos_de_pares, linea_base, metricas, tabla_umbrales
from src.ml.rutas import carpeta_artefactos, carpeta_docs, carpeta_etiquetas

ETQ, DOCS, ART = carpeta_etiquetas(), carpeta_docs(), carpeta_artefactos()
pd.set_option("display.width", 200)
pd.set_option("display.max_colwidth", 70)
""")

md("""
## 1. Las etiquetas: la "hoja de respuestas"

Sin una lista de duplicados correctos no se puede entrenar ni medir. Las armó el equipo a mano sobre una **muestra de 400 pares** de los 3,9 millones de `pares_candidatos`.
La muestra está estratificada (más casos de cruces entre fuentes y de la red NEA, que son pocos pero importantes) y cada par guarda un **peso de muestreo**: cuántos pares de la población representa. Las métricas "ponderadas" usan ese peso.
""")

code("""
ruta_fin = ETQ / "etiquetas_finales.csv"
assert ruta_fin.exists(), ("Falta etiquetas/etiquetas_finales.csv: primero hay que etiquetar y correr "
                           "scripts/e2_consolidar_etiquetas.py (ver etiquetas/README.md)")
fin_todas = pd.read_csv(ruta_fin)
maestra = pd.read_csv(ETQ / "muestra_maestra.csv")
resumen_etq = json.loads((ETQ / "resumen_etiquetado.json").read_text(encoding="utf-8")) if (ETQ / "resumen_etiquetado.json").exists() else {}

display(Markdown("**Etiquetas finales:**"))
display(fin_todas["etiqueta"].value_counts().rename("pares").to_frame())
if resumen_etq:
    print(f"Acuerdo entre quienes etiquetaron el mismo par: {resumen_etq.get('acuerdo_simple_dobles')} (kappa de Cohen = {resumen_etq.get('kappa_cohen_dobles')})")
    print(f"Desacuerdos sin resolver: {resumen_etq.get('pares_en_conflicto')}")
    if resumen_etq.get("pares_en_conflicto"):
        print("ATENCIÓN: hay pares en conflicto sin resolver; esos pares quedan afuera.")

# 'no_se' no se usa para entrenar ni para medir (no hay respuesta).
fin = fin_todas.dropna(subset=["y"]).copy()
print(f"\\nSe usan {len(fin)} pares ({int(fin['y'].sum())} 'misma', {int((fin['y'] == 0).sum())} 'distinta'). Quedan afuera {len(fin_todas) - len(fin)} 'no_se'.")
""")

md("""
**Cómo leer el kappa:** mide cuánto coinciden dos personas más allá del azar (1 = siempre igual, 0 = como tirar una moneda). Si es bajo, el criterio de "misma propiedad" no está claro y hay que ajustar las reglas antes de confiar en las etiquetas.
""")

md("""
## 2. Variables

Cada fila es un **par de avisos** y cada columna describe qué tan parecidos son o en qué contexto están. Reglas para no hacer trampa:

- Se usa solo lo que se sabe **cuando entra el aviso nuevo**. Los agregados (volumen de la inmobiliaria, republicaciones previas, densidad de la zona, cantidad de candidatos) se calculan **a la fecha** del alta más reciente del par.
- **No** se usa el puntaje `score_similitud_global`: es una fórmula a mano de las mismas columnas y es nuestra **línea base**. Si entrara como variable, el modelo sería una copia de la regla.
- **No** hay variables de texto libre (descripción): eso es la entrega 3, así se puede medir cuánto mejora el modelo al sumar texto. Solo queda `similitud_titulo_jaccard`, que ya venía en Gold.
""")

code("""
feat = construir_features(fin["id_par"].tolist())
fin = fin.set_index("id_par").loc[feat.index]
y = fin["y"].to_numpy()
w = fin["peso_muestreo"].to_numpy()
score = maestra.set_index("id_par").loc[feat.index, "score_similitud_global"].to_numpy()

filas = []
for grupo, cols in GRUPOS_FEATURES.items():
    for c in cols["num"] + cols["cat"]:
        filas.append({"grupo": grupo, "variable": c, "% faltante": round(100 * feat[c].isna().mean(), 1),
                      "qué es": DESCRIPCIONES[c]})
display(pd.DataFrame(filas))
""")

md("""
### Cómo se separan entrenamiento y prueba

Los avisos de un mismo **grupo de propiedad** deben quedar del mismo lado. Si un aviso está en entrenamiento y su copia en la prueba, el modelo "ve la respuesta". Por eso se arman grupos de pares que comparten aviso o grupo de propiedad y la validación cruzada nunca los separa.
Con tan pocos pares no se aparta un conjunto de prueba: cada par se predice con un modelo que **no lo vio** (predicción fuera de muestra) y se repite 5 veces con particiones distintas.
""")

code("""
grupos = grupos_de_pares(feat)
tam = pd.Series(grupos).value_counts()
print(f"{len(tam)} grupos de validación; el más grande tiene {tam.max()} pares ({100 * tam.max() / len(feat):.0f} % de la muestra).")
""")

md("""
## 3. Línea base

La regla más simple que existe hoy: **"es duplicado si el puntaje de similitud pasa de X"**, sin aprender nada. Todo lo que sigue tiene que superar esto.
Las columnas `_pond` pesan cada par por cuántos pares de la población representa: hablan de los 3,9 millones y no de la muestra.
""")

code("""
lb = linea_base(score, y, w, umbrales=(0.8, 0.9, 1.0))
tabla_lb = pd.DataFrame(lb["por_umbral"]).T[["precision", "recall", "precision_pond", "recall_pond"]]
tabla_lb.index.name = "puntaje >="
display(tabla_lb.round(3))
print(f"AP del puntaje como ranking: {lb['puntaje_como_ranking']['AP']:.3f}  |  ponderado: {lb['puntaje_como_ranking']['AP_pond']:.3f}")
print(f"Prevalencia de 'misma propiedad' en la muestra: {y.mean():.2f}  |  estimada en la población: {lb['puntaje_como_ranking']['prevalencia_pond']:.3f}")
""")

md("""
**Cómo leer las métricas**
- **Precisión:** de los pares que el método dice "misma propiedad", cuántos lo son de verdad. Es la que más cuida al negocio.
- **Recall:** de las propiedades repetidas que hay, cuántas encuentra. Solo vale sobre los candidatos de la muestra, no sobre todo el catálogo.
- **AP** (precisión promedio): resume qué tan bien ordena los pares de más a menos probable duplicado, sin elegir un umbral.
- **recall@P90 / recall@P95:** cuánto recall se logra si se exige 90 % o 95 % de precisión.
""")

md("""
## 4. Bitácora de experimentos

Cada experimento es una **hipótesis**, cambia **una sola cosa** respecto de otro y se mide contra la línea base (E00). Se guarda en `docs/E2-features-modelos/bitacora_experimentos.csv`.
El veredicto automático usa una regla de ruido: una diferencia de AP menor a 0,02 se considera "sin cambio apreciable", porque con una muestra chica las diferencias pequeñas no se distinguen del azar.
""")

code("""
bit, oof = correr_experimentos(feat, y, w, grupos, score, DOCS / "bitacora_experimentos.csv", repeticiones=5)
vista = bit[["id", "modelo", "grupos", "referencia", "AP_media", "AP_desvio", "AP_pond_media", "recall@P90_media",
             "recall@P95_media", "delta_AP_vs_linea_base", "delta_AP_vs_referencia", "veredicto_vs_referencia"]]
display(vista.round(3))
""")

code("""
fig, ax = plt.subplots(figsize=(9, 4.5))
b = bit.set_index("id")
colores = ["#7f7f7f" if m == "regla" else "#1f77b4" if m == "logistica" else "#d62728" for m in b["modelo"]]
ax.barh(b.index[::-1], b["AP_media"][::-1], xerr=b["AP_desvio"].fillna(0)[::-1], color=colores[::-1])
ax.axvline(b.loc["E00", "AP_media"], color="k", ls="--", lw=1)
ax.set_xlabel("AP (precisión promedio), fuera de muestra")
ax.set_title("Experimentos vs línea base (gris = regla, azul = logística, rojo = boosting)")
plt.tight_layout(); plt.show()
""")

md("""
### Resultados negativos

La consigna pide **al menos un resultado negativo explicado**: un experimento que no mejoró (o empeoró) y la razón. Abajo se listan los candidatos.
Cuando entiendan por qué pasó, lo escriben en la bitácora con `guardar_explicacion("E0X", "texto")`.
""")

code("""
neg = bit[bit["veredicto_vs_referencia"].isin(["empeora", "sin_cambio_apreciable"])][
    ["id", "hipotesis", "cambio", "delta_AP_vs_referencia", "veredicto_vs_referencia", "explicacion"]]
display(neg.round(3))
""")

code("""
# COMPLETAR (ejemplo): explicar con datos por qué un experimento no ayudó y guardarlo en la bitácora.
# guardar_explicacion(DOCS / "bitacora_experimentos.csv", "E0X", "Texto: qué esperábamos, qué pasó y por qué creemos que pasó.")
""")

md("""
**Explicación del resultado negativo (completar a mano con lo que muestren los datos):**

- Experimento: _completar_
- Qué esperábamos: _completar_
- Qué pasó: _completar_
- Por qué creemos que pasó: _completar_
""")

md("""
## 5. Dos familias de modelos

Se comparan **regresión logística** (suma ponderada de variables, simple de explicar) y **árboles con boosting** (reglas encadenadas, capturan combinaciones). La comparación justa es con **las mismas variables**.
""")

code("""
lin = bit[bit["modelo"] == "logistica"].sort_values("AP_media").iloc[-1]
arb = bit[bit["modelo"] == "boosting"].sort_values("AP_media").iloc[-1]
display(pd.DataFrame({"mejor logística": lin, "mejor boosting": arb}).loc[
    ["id", "grupos", "AP_media", "AP_desvio", "AP_pond_media", "recall@P90_media", "recall@P95_media"]])
print("Con las mismas variables básicas (E01 vs E10) y con todas (E09 vs E11):")
display(bit[bit["id"].isin(["E01", "E10", "E09", "E11"])][["id", "modelo", "grupos", "AP_media", "AP_desvio", "recall@P90_media"]].round(3))
""")

md("""
## 6. El mejor modelo y las zonas de decisión

El modelo da una **probabilidad** de que el par sea la misma propiedad. El negocio necesita tres zonas: **unificar solo** (probabilidad muy alta), **revisión humana** y **no unificar**.
El umbral de "unificar solo" se elige para que la precisión sea alta. **Ojo:** el mejor modelo se eligió mirando estos mismos datos, así que las cifras son algo optimistas y con 400 pares son inestables.
""")

code("""
MEJOR_ID = None  # poner "E09", etc. para forzar otro; si es None se usa el de mayor AP (sin contar la línea base)
if MEJOR_ID is None:
    MEJOR_ID = bit[bit["id"] != "E00"].sort_values("AP_media", ascending=False).iloc[0]["id"]
print("Modelo elegido:", MEJOR_ID, "-", bit.set_index("id").loc[MEJOR_ID, "grupos"])
p = oof[MEJOR_ID].to_numpy()

fig, ax = plt.subplots(figsize=(6, 4.5))
for nombre, pred in ((f"{MEJOR_ID} (modelo)", p), ("E00 (puntaje)", score)):
    prec, rec, _ = precision_recall_curve(y, pred)
    ax.plot(rec, prec, label=nombre)
ax.axhline(0.95, color="gray", ls=":", lw=1)
ax.set_xlabel("recall"); ax.set_ylabel("precisión"); ax.set_ylim(0, 1.02); ax.legend(); ax.set_title("Precisión vs recall (fuera de muestra)")
plt.tight_layout(); plt.show()

display(tabla_umbrales(y, p, w).round(3))
""")

code("""
# Umbral de "unificación automática": el más bajo que logra precisión >= 95 % con al menos 5 pares por encima.
grilla = np.round(np.arange(0.05, 1.0, 0.01), 2)
t = tabla_umbrales(y, p, w, umbrales=grilla)
ok = t[(t["precision"] >= 0.95) & (t["pares_sobre_umbral"] >= 5)]
if len(ok):
    U_AUTO = float(ok["umbral"].iloc[0])
    fila = ok.iloc[0]
    print(f"Unificación automática: probabilidad >= {U_AUTO:.2f}. En la muestra: {int(fila['pares_sobre_umbral'])} pares, "
          f"precisión {fila['precision']:.2f}, recall {fila['recall']:.2f}.")
else:
    U_AUTO = None
    print("Ningún umbral logra 95 % de precisión con al menos 5 pares: por ahora NO se debería unificar automáticamente.")
""")

md("""
## 7. Análisis de errores

Dónde se equivoca el mejor modelo y por qué. Un **falso positivo** (el modelo dice "misma" pero son distintas) es el error caro: sería unificar mal. Un **falso negativo** deja un duplicado sin resolver.
""")

code("""
UMBRAL_ERRORES = U_AUTO if U_AUTO is not None else 0.5
res = feat.assign(y=y, p=p, estrato=fin["estrato"].to_numpy(), etiqueta=fin["etiqueta"].to_numpy(), score=score)
res["resultado"] = np.where((res["p"] >= UMBRAL_ERRORES) & (res["y"] == 0), "falso_positivo",
                    np.where((res["p"] < UMBRAL_ERRORES) & (res["y"] == 1), "falso_negativo",
                    np.where(res["p"] >= UMBRAL_ERRORES, "verdadero_positivo", "verdadero_negativo")))
print(f"Umbral usado: {UMBRAL_ERRORES:.2f}")
display(res["resultado"].value_counts().rename("pares").to_frame())

det = maestra.set_index("id_par")[["A_titulo_limpio", "B_titulo_limpio", "A_precio_usd_normalizado", "B_precio_usd_normalizado",
                                   "A_superficie_total_m2", "B_superficie_total_m2", "A_ambientes", "B_ambientes"]]
cols_ver = ["resultado", "etiqueta", "p", "score", "estrato", "A_titulo_limpio", "B_titulo_limpio", "A_precio_usd_normalizado",
            "B_precio_usd_normalizado", "A_superficie_total_m2", "B_superficie_total_m2"]
completo = res.join(det)
display(Markdown("**Falsos positivos con mayor probabilidad (los más peligrosos):**"))
display(completo[completo["resultado"] == "falso_positivo"].sort_values("p", ascending=False)[cols_ver].head(10).round(3))
display(Markdown("**Falsos negativos con menor probabilidad:**"))
display(completo[completo["resultado"] == "falso_negativo"].sort_values("p")[cols_ver].head(10).round(3))
""")

code("""
display(Markdown("**Errores por estrato de la muestra y por combinación de fuentes:**"))
display(pd.crosstab(res["estrato"], res["resultado"]))
display(pd.crosstab(res["par_fuentes"], res["resultado"]))
display(pd.crosstab(res["es_terreno_lote"], res["resultado"], rownames=["es_terreno_lote"]))
completo.to_csv(ART / "errores_mejor_modelo.csv")
""")

md("""
**Qué patrón vemos en los errores (completar a mano mirando las tablas de arriba):**

- Falsos positivos: _completar (por ejemplo: ¿son unidades distintas de un mismo proyecto? ¿les faltan datos?)_
- Falsos negativos: _completar_
- Qué haría falta para corregirlos (más variables, texto en la entrega 3, más etiquetas): _completar_
""")

md("""
### Qué pesa en cada variable (descriptivo)

Coeficientes de la mejor regresión logística ajustada con **todos** los pares. Sirve para **entender**, no para evaluar (no es una medición fuera de muestra). Los coeficientes están sobre variables estandarizadas: más grande en valor absoluto = pesa más; el signo dice si sube o baja la probabilidad de "misma propiedad".
""")

code("""
from src.ml.modelado import armar_pipeline, preparar_matriz
from src.ml.features import columnas_de

exp_lin = next(e for e in EXPERIMENTOS if e.id == lin["id"])
num, cat = columnas_de(exp_lin.grupos)
num = [c for c in num if feat[c].notna().any()]
X = preparar_matriz(feat, num, cat)
modelo = armar_pipeline(exp_lin, num, cat).fit(X, y.astype(int))
nombres = modelo[:-1].transform(X).columns
coef = pd.Series(modelo[-1].coef_[0], index=nombres).sort_values(key=abs, ascending=False)
display(coef.head(15).round(3).to_frame("coeficiente"))
""")

code("""
oof.assign(y=y, peso_muestreo=w).to_csv(ART / "predicciones_fuera_de_muestra.csv")
feat.to_parquet(ART / "features_pares_etiquetados.parquet")
print("Guardado en", ART)
""")

md("""
## 8. Conclusiones y límites (completar)

**Qué logramos:** _completar con los números de la bitácora (línea base vs mejor modelo, en AP, precisión y recall)._

**Qué no podemos afirmar:**
- El recall es sobre los **candidatos que propuso el bloqueo de la entrega 1**; los duplicados que el bloqueo nunca propuso no se ven.
- 400 pares (y menos con etiqueta final) dan métricas inestables: mirar el desvío entre repeticiones y no sobreinterpretar diferencias chicas.
- El mejor modelo se eligió con los mismos datos con que se mide: las cifras son algo optimistas.
- Las etiquetas las puso el equipo, la mayoría por una sola persona; el kappa de los pares dobles da una idea del error.
- Que un par sea "misma propiedad" no prueba una infracción ni justifica sancionar a nadie.

**Qué sigue (entrega 3):** sumar variables de texto (descripción) y medir cuánto mejora el modelo frente a este, sin texto.

## 9. Uso de IA

- **En qué usamos IA:** _completar_
- **Qué verificamos por nuestra cuenta:** _completar_
- **Práctica o método que seguimos:** _completar_
""")

nb = nbf.v4.new_notebook()
nb["cells"] = celdas
nb["metadata"] = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                  "language_info": {"name": "python"}}
DESTINO.parent.mkdir(parents=True, exist_ok=True)
nbf.write(nb, DESTINO)
print("Notebook escrito en", DESTINO)
