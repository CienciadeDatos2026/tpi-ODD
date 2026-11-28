# Entrega 2 · Variables y modelos

**Pregunta que resuelve el modelo:** dado un par de avisos candidatos, ¿son la misma unidad física? Es el problema principal de la ficha (duplicados); republicaciones y contradicciones dependen de él.

## Estado

| Pieza | Estado |
|---|---|
| Muestra de 400 pares y planillas de etiquetado | Lista (`etiquetas/`) |
| Etiquetado del equipo | Completo: 400 pares con etiqueta final (10 desacuerdos resueltos); 314 utilizables y 86 `no_se` |
| Variables, línea base, 11 experimentos, dos familias de modelos | Ejecutado el 27/11/2026: AP 0,71 en la línea base, 0,91 en E11 y 0,90 en E09, con predicciones fuera de muestra |
| Modelo final | **E11** (boosting con todas las variables): con probabilidad ≥ 0,78, precisión 0,96 y recall 0,74. Sin unificación automática |
| Bitácora ([CSV](bitacora_experimentos.csv)), resultado negativo (E07), análisis de errores y conclusiones | Escritos en el notebook; pendientes de revisión del equipo |

## Cómo se conecta con la consigna

| La consigna pide | Dónde está |
|---|---|
| Variables tabulares y agregadas, recetas de Galli | `src/ml/features.py` (variables) y `src/ml/modelado.py` (imputación, indicadores de faltantes, logaritmo, recorte de extremos, codificación con Feature-engine) |
| Línea base medida antes de mejorar | Experimento E00: regla "puntaje >= umbral" |
| Bitácora de experimentos, con al menos un resultado negativo explicado | `docs/E2-features-modelos/bitacora_experimentos.csv` (la crea el notebook); la columna `explicacion` se completa a mano |
| Dos familias de modelos | Regresión logística y boosting de árboles (`HistGradientBoostingClassifier`) |
| Análisis de errores | Sección 7 del notebook |

## Orden de trabajo

1. Etiquetar (`etiquetas/README.md`) y consolidar: `python scripts/e2_consolidar_etiquetas.py`.
2. Abrir `notebooks/E2-features-modelos/04_features_modelos.ipynb` con el kernel `.venv` y ejecutar todo (tarda un par de minutos).
3. Revisar los textos del resultado negativo, los patrones de error y las conclusiones, y completar el uso de IA.
4. Revisar la sección "Qué aprendimos" de la [ficha](../../ficha.md) y marcar la versión `E2`.

Volver a ejecutar el notebook conserva los textos. **Ejecutar `scripts/generate_e2_notebook.py` los borra.**

## Decisiones de método

- **Sin el puntaje como variable.** `score_similitud_global` es una fórmula fija de las mismas columnas; es la línea base. Si entrara al modelo, este sería una copia de la regla.
- **Sin texto libre.** Las variables de descripción son la entrega 3, para medir cuánto aporta el texto. Solo queda `similitud_titulo_jaccard`, que ya venía de Gold.
- **Agregados "a la fecha".** Volumen de la inmobiliaria, republicaciones previas, densidad de la zona y cantidad de candidatos se calculan hasta la fecha del alta más reciente del par: nunca usan información posterior.
- **Sin duración de las publicaciones.** Se quitó `dias_solape` (días que ambos avisos estuvieron publicados a la vez) porque dependía de bajas posteriores a esa fecha. Una prueba comprueba que cambiar bajas futuras no modifica ninguna variable. Sin ella, el AP de E11 pasó de 0,898 a 0,910 y E11 contra E10 pasó de "sin cambio apreciable" a "mejora" (0,021, apenas sobre la regla de ruido).
- **Validación por grupos.** Los avisos del mismo grupo de propiedad quedan del mismo lado en la validación cruzada.
- **Métrica principal: precisión.** Unificar avisos distintos es el error caro. Se informa también el recall que se logra al exigir 90 % y 95 % de precisión.
- **Pesos de muestreo solo al medir.** El modelo se entrena sin pesos; las métricas `_pond` representan la población de 3,9 millones de pares.
- **Regla de ruido.** Una diferencia de AP menor a 0,02 se considera "sin cambio apreciable".

## Hallazgos sobre los datos (útiles para la memoria)

- Todos los pares de `pares_candidatos` tienen puntaje entre 0,70 y 1,00: no hay pares claramente distintos. Los 166.577 pares con puntaje 1,00 tienen título casi idéntico, mismo precio y distancia 0 (más del 99,9 % en los tres casos) y solo el 2 % son de la misma inmobiliaria; pueden ser duplicados reales o unidades iguales de un mismo proyecto, y eso solo lo decide el etiquetado a mano.
- En los pares de menor puntaje es común que falten superficie y ambientes; el 31 % de los pares no tiene distancia y el 46 % no tiene diferencia de superficie.
- `direccion_limpia` está vacía en catálogo y feed; solo la red NEA la trae. Por eso la dirección no ayuda a distinguir unidades del mismo edificio.
- `mismo_edificio_distinto_depto` vale siempre `FALSO` en Gold: la regla de mismo edificio de la entrega 1 todavía no detecta ningún caso. Los "pares trampa" de la ficha se cubren en el etiquetado a mano con la opción `distinta_mismo_edificio`.
- No hay pares entre la red NEA y las otras fuentes: la red NEA solo se compara consigo misma.

## Límites

- El recall se mide sobre candidatos que propuso el bloqueo de la entrega 1, no sobre todos los duplicados del catálogo.
- Con 314 pares utilizables las métricas son inestables; el modelo y los umbrales se eligen con los mismos datos con que se miden.
- Quedan afuera 86 pares `no_se` (21,5 % de la muestra), que son casos difíciles. Los 40 pares de la red NEA son todos "distinta".
- `similitud_titulo_jaccard` compara letras y no palabras.
- La muestra se armó sobre la versión de Gold del 15/11/2026 (12:02 UTC). Gold se regeneró el 27/11/2026 y los 400 `id_par` siguen existiendo (cambian variables en 41 pares y los grupos de validación; ver [ejecución E1](../E1-ingenieria-datos/ejecucion-capas.md)). Si se vuelve a regenerar hay que comprobarlo; `construir_features` avisa si faltan.
- No se probó nada sobre los 3,9 millones de pares: la entrega no incluye puntuar todo el catálogo.
- Las copias fabricadas y los pares trampa automáticos de la ficha **no se implementaron** en esta entrega; la evidencia es solo el etiquetado a mano.

## Uso de IA

- **En qué se usó** (asistente de IA: Claude):
  - Exploró los datos de Gold, diseñó la muestra de etiquetado y escribió el código de `src/ml/`, los scripts `e2_*`, las pruebas y el notebook.
  - Ejecutó el notebook con las etiquetas finales el 27/11/2026 y revisó la solidez de los resultados.
  - En una revisión posterior, el mismo día, detectó que `dias_solape` usaba información futura, la quitó, agregó la prueba, volvió a ejecutar el notebook y actualizó las cifras y los textos.
- **Qué se probó:** pruebas automáticas (`python -m unittest discover -s tests`; las 48 pasan al 27/11/2026). Se comparó el resultado con la resolución propuesta por la IA (314 pares) y sin esos 10 pares (307): el AP de la línea base y de los modelos cambia en 0,010 o menos y ningún veredicto cambia.
