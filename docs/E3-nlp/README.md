# Entrega 3 · NLP

**Pregunta:** ¿cuánto mejora el modelo de E2 (¿son la misma unidad física?) si además lee el título y la descripción?

## Estado

| Pieza | Estado |
|---|---|
| Ocultado de datos personales | Listo, por reglas (`src/nlp/privacidad.py`); no es completo |
| Representaciones: básicas, TF-IDF y pistas con reglas | Listas (`src/nlp/variables.py`) |
| 10 experimentos (T00 a T09) y [bitácora](bitacora_experimentos.csv) | Ejecutado el 28/11/2026 |
| Conclusiones, resultado negativo (T03) y análisis de errores | Escritos en el [notebook](../../notebooks/E3-nlp/05_texto.ipynb); pendientes de revisión del equipo |
| Embeddings | No se hicieron: requieren descargar librerías y un modelo |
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

## Reproducir

Requiere Gold generado (`python main.py`). Abrir `notebooks/E3-nlp/05_texto.ipynb` con el kernel `.venv` y ejecutar todo (unos minutos). Pruebas: `python -m unittest discover -s tests`. No agrega dependencias.

## Decisiones

- **Sin IA externa al correr:** reglas y TF-IDF, que se pueden explicar, dan siempre el mismo resultado, no mandan textos con datos personales afuera y se pueden aplicar a los 3,9 millones de pares sin cupos. La alternativa descartada fue usar un modelo de lenguaje por API (Gemini o Groq). Los embeddings locales quedan como mejora posible.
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
3. Tres formas de convertir texto en variables, con un ejemplo de cada una (60 s).
4. Tabla de experimentos: sin texto contra con texto en la misma familia (T09 y T08), y E2 (60 s).
5. Un resultado negativo (T03) y el error de las descripciones genéricas, corregido solo en parte (60 s).
6. Qué sigue fallando (con el umbral elegido aparte encuentra más, pero también se equivoca más) y por qué la revisión sigue siendo humana (30 s).

## Uso de IA

- **En qué se usó** (asistente de IA: Claude):
  - El 28/11/2026 escribió `src/nlp/`, las pruebas, los experimentos y el notebook, los ejecutó y redactó las conclusiones.
  - Para diseñar el ocultado, leyó fragmentos de descripciones del dataset con las cifras y los mails reemplazados; **algunos fragmentos incluían nombres de personas**.
  - En una revisión posterior, el mismo día, reejecutó el notebook (la bitácora y las predicciones salieron iguales), reemplazó por ejemplos inventados un nombre completo y un nombre de pila que habían quedado en comentarios del código, agregó el control T09 y el umbral elegido aparte, y corrigió las conclusiones.
  - El proyecto no llama a ningún servicio de IA cuando se ejecuta.
- **Qué verificó el equipo por su cuenta:** _completar_
- **Práctica o método seguido:** _completar_
