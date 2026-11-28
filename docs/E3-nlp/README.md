# Entrega 3 · NLP

**Pregunta:** ¿cuánto mejora el modelo de E2 (¿son la misma unidad física?) si además lee el título y la descripción?

## Estado

| Pieza | Estado |
|---|---|
| Ocultado de datos personales | Listo, por reglas (`src/nlp/privacidad.py`); no es completo |
| Representaciones: básicas, TF-IDF y pistas con reglas | Listas (`src/nlp/variables.py`) |
| 12 experimentos (T00 a T11) y [bitácora](bitacora_experimentos.csv) | Ejecutado el 28/11/2026 |
| Conclusiones, resultados negativos (T03 y T11) y análisis de errores | Escritos en el [notebook](../../notebooks/E3-nlp/05_texto.ipynb); pendientes de revisión del equipo |
| Embeddings | Probados con un modelo local (`src/nlp/embeddings.py`): suman poco sobre E2 y nada sobre el modelo propuesto |
| Video demo de 3 a 5 minutos | Pendiente (guion abajo) |

## Resultado

| Modelo | AP | Duplicados encontrados con ≥ 95 % de precisión | Falsos positivos |
|---|---:|---:|---:|
| Sin texto, boosting (T00) | 0,908 | 49 de 87 | 1 |
| Sin texto, regresión logística (T09) | 0,902 | 49 de 87 | 1 |
| E2 (T01) | 0,910 | 64 de 87 | 3 |
| **Con texto, regresión logística (T08, propuesto)** | **0,964** | **75 de 87** | **3** |

T08 es una regresión logística con las variables de E2 más las de texto; umbral 0,73. T09 es la comparación dentro de la misma familia (se agregó en una revisión, ya vistos los resultados). Todo con predicciones fuera de muestra sobre 314 pares, y en esta tabla con el umbral elegido en esos mismos datos.

**Eligiendo el umbral sin mirar los pares donde se mide** (promedio de 20 particiones) se sostiene la ventaja en duplicados encontrados, no la de precisión:

| Modelo | Precisión | Duplicados encontrados | Falsos positivos | Precisión ponderada |
|---|---:|---:|---:|---:|
| E2 (T01) | 0,94 | 55,5 | 3,7 | 0,94 |
| Con texto (T08) | 0,94 | 75,2 | 5,1 | 0,89 |

Ninguno llega al 95 % pedido. Frente a E2, ponderando a la población la mejora de AP no está asegurada (ver notebook, secciones 5, 7 y 8).

**Embeddings**

| Comparación | AP | Lectura |
|---|---|---|
| E2 con embeddings (T10) contra E2 (T01) | 0,937 contra 0,910 | Mejora con poco margen: el intervalo bootstrap (-0,007 a +0,081) incluye el cero |
| Modelo propuesto con embeddings (T11) contra T08 | 0,963 contra 0,964 | No aportan: casi todo se parece para ese modelo (0,92 de similitud entre unidades distintas de un mismo edificio contra 0,96 entre duplicados) |

Se mantiene T08: rinde igual y no necesita descargar un modelo.

## Reproducir

Requiere Gold generado (`python main.py`) y las dependencias de `requirements.txt` (E3 agrega `fastembed`). Abrir `notebooks/E3-nlp/05_texto.ipynb` con el kernel `.venv` y ejecutar todo (unos 10 minutos). La primera vez se descarga el modelo de embeddings (0,22 GB, de Hugging Face) a `artifacts/modelos/`; después no hace falta red para él. Pruebas: `python -m unittest discover -s tests` (no descargan el modelo).

## Decisiones

- **Sin IA externa al correr:** reglas, TF-IDF y un modelo de embeddings local no mandan textos afuera ni dependen de cupos. La alternativa descartada fue usar un modelo de lenguaje por API (Gemini o Groq).
- **Embeddings:** `paraphrase-multilingual-MiniLM-L12-v2` (multilingüe, licencia Apache 2.0, 384 dimensiones), en la versión ONNX de Qdrant (revisión `faf4aa42`) con `fastembed` 0.9.1, sin PyTorch. Se descartaron modelos de 1 y 2,2 GB por peso. Como lee hasta 128 tokens, los textos se parten en tramos de 70 palabras (hasta 8) y se promedian; ninguna descripción evaluada supera ese tope.
- **Ocultar antes de usar:** mails, enlaces, documentos, matrículas, teléfonos y nombres anunciados por una palabra. Se conservan calles, precios, superficies, lotes y códigos. Para contar descripciones repetidas se comparan huellas (hash) dentro de la base.
- **Faltante no es igual:** si un aviso no nombra el piso, la pista queda vacía.
- **TF-IDF** se ajusta con 60.000 avisos del catálogo, sin etiquetas y sin los avisos evaluados.
- **Mismos pares, grupos y particiones que E2**, y la misma regla de ruido (0,02 de AP).
- En `evaluar_experimento`, una columna sin dos valores distintos en una partición se deja afuera de esa partición. Se comprobó que los resultados de E2 no cambian.

## Límite del ocultado

En muestras de 40.000 descripciones quedan teléfonos en formatos poco comunes y nombres sin una palabra que los anuncie. No se midió la proporción que se escapa. Además, **las planillas de `etiquetas/` versionadas en Git conservan los textos originales**, con datos de contacto: se generaron en E2, antes de este paso.

## Guion para el video (3 a 5 minutos)

1. El problema: el mismo departamento publicado varias veces; unificar mal es el error caro (30 s).
2. Ocultado de datos personales, con el ejemplo inventado de la sección 1 (40 s).
3. Cuatro formas de convertir texto en variables, con un ejemplo de cada una (60 s).
4. Tabla de experimentos: sin texto contra con texto en la misma familia (T09 y T08), y E2 (60 s).
5. Dos resultados negativos (TF-IDF, T03; embeddings, T11) y el error de las descripciones genéricas, corregido solo en parte (60 s).
6. Qué sigue fallando (con el umbral elegido aparte encuentra más, pero también se equivoca más) y por qué la revisión sigue siendo humana (30 s).

## Uso de IA

- **En qué se usó** (asistente de IA: Claude):
  - El 28/11/2026 escribió `src/nlp/`, las pruebas, los experimentos y el notebook, los ejecutó y redactó las conclusiones.
  - Para diseñar el ocultado, leyó fragmentos de descripciones del dataset con las cifras y los mails reemplazados; **algunos fragmentos incluían nombres de personas**.
  - En una revisión posterior, el mismo día, reejecutó el notebook (la bitácora y las predicciones salieron iguales), reemplazó por ejemplos inventados un nombre completo y un nombre de pila que habían quedado en comentarios del código, agregó el control T09 y el umbral elegido aparte, y corrigió las conclusiones.
  - Después, con permiso previo, instaló `fastembed`, descargó el modelo de embeddings, escribió `src/nlp/embeddings.py` y sus pruebas, agregó T10 y T11 y actualizó las conclusiones.
  - El proyecto no llama a ningún servicio de IA cuando se ejecuta: el modelo de embeddings corre en la computadora.
- **Qué verificó el equipo por su cuenta:** _completar_
- **Práctica o método seguido:** _completar_
