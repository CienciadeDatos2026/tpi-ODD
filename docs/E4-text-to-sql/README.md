# E4 · Text-to-SQL

**Video explicación:** _(https://youtu.be/5EzpR2cLrbA)_

Responde preguntas en español con una consulta SQL sobre el [modelo estrella](../E1-ingenieria-datos/modelo-estrella.md) (`data/3-gold/gold_estrella.duckdb`).

## Cómo funciona

1. Se arma el prompt con el contexto, reglas y tres ejemplos de pregunta → SQL. El contexto sale del **[contrato de datos](../contrato_datos_gold.md#5-capa-de-consumo-esquema-estrella)** de E1, sección 5: significado de cada tabla y columna, **glosario del negocio** y convenciones ("este mes", `SIN_DATO`, fechas). Se completa con lo que se lee de la base: columnas, tipos y valores de ejemplo. Para corregir una interpretación del asistente se edita el contrato, no el código. Una prueba falla si una columna de la estrella no está descrita en el contrato.
2. El LLM devuelve una consulta. Se usa **Gemini** (plan gratis de Google AI Studio). Si se agota el cupo, el servicio está saturado o falta la clave, se pasa a **Groq** (gratis) o a **xAI/Grok** (pago), según `LLM_RESPALDO`.
3. Antes de ejecutar, se valida que sea **una sola sentencia SELECT** y que no lea archivos (`read_csv`, `FROM 'archivo'`, `ATTACH`, `PRAGMA`, etc.). La base se abre en **solo lectura**, con tope de filas (200) y de tiempo (60 s).
4. Si DuckDB devuelve un error, se le muestra al modelo para que corrija la consulta, hasta 3 intentos.
5. Si la pregunta no se puede responder con estos datos, el modelo responde `NO_RESPONDIBLE`, en lugar de inventar.

Las respuestas del LLM se guardan en `artifacts/e4_cache/llm_cache.json` (local, ignorado por Git). Repetir una pregunta no gasta cupo. Para forzar una respuesta nueva se usa `--sin-cache`.

## Preparación

1. Copiar `.env.example` como `.env` en la raíz del repo. `.env` está ignorado por Git: nunca subir claves.
2. Clave de Gemini: [aistudio.google.com](https://aistudio.google.com) → _Get API key_. Completar `GEMINI_API_KEY`.
3. Clave de respaldo de Groq: [console.groq.com/keys](https://console.groq.com/keys). Completar `GROQ_API_KEY`.
4. Instalar dependencias: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` (agrega `google-genai`).
5. Tener la estrella generada: `.\.venv\Scripts\python.exe main.py --layer estrella`.

**Cupo gratis.** El límite es por proyecto de Google, se reinicia a medianoche hora del Pacífico y cambia seguido: verlo en AI Studio. Si el modelo configurado tiene poco cupo, cambiar `GEMINI_MODEL` (por ejemplo, a una versión _Flash-Lite_). Los nombres de modelo también cambian: si uno deja de existir, se reemplaza en `.env`.

## Uso

```powershell
.\.venv\Scripts\python.exe -m src.e4.text_to_sql "¿Cuántas contradicciones de severidad alta hay por región?"
```

Desde Python o un notebook:

```python
from src.e4.text_to_sql import TextToSQL
motor = TextToSQL()
r = motor.preguntar("¿Qué inmobiliarias republicaron más de 5 avisos en abril de 2026?")
print(r.sql)
r.dataframe()
```

`r.intentos` registra el proveedor y el modelo de cada intento, si vino de la caché y el error si lo hubo.

## Código

| Archivo                                                        | Qué hace                                                                                |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| [`src/e4/llm.py`](../../src/e4/llm.py)                         | Proveedores (Gemini y compatibles con OpenAI), respaldo automático y caché              |
| [`src/e4/contrato.py`](../../src/e4/contrato.py)               | Lee del contrato de datos el glosario, las convenciones y el diccionario de la estrella |
| [`src/e4/esquema.py`](../../src/e4/esquema.py)                 | Arma el contexto del prompt: contrato + columnas y valores de la base + relaciones      |
| [`src/e4/evaluar.py`](../../src/e4/evaluar.py)                 | Evaluación por resultado de ejecución                                                   |
| [`src/e4/text_to_sql.py`](../../src/e4/text_to_sql.py)         | Prompt, validación, ejecución con reintentos y consola                                  |
| [`tests/test_text_to_sql.py`](../../tests/test_text_to_sql.py) | Pruebas con proveedores falsos: no usan red ni cupo                                     |

## Evaluación

Hay 26 preguntas en [`src/e4/preguntas_evaluacion.json`](../../src/e4/preguntas_evaluacion.json), cada una con su SQL de referencia:

| Categoría      | Preguntas | Qué prueba                                                                                                                                                                                                                                                                 |
| -------------- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| gerencia       | 5         | Las cinco preguntas de la [ficha](../../ficha.md), tal como están escritas. G1: "este mes" (julio de 2026); la respuesta correcta es vacía. G3 y G4: listados de miles de avisos. G5: inmobiliarias con riesgo de sanción alto y sus republicaciones dentro de los 30 días |
| simple         | 5         | Una tabla, filtros, uso del miembro `SIN_DATO`                                                                                                                                                                                                                             |
| agregación     | 1         | Agrupar por dos dimensiones                                                                                                                                                                                                                                                |
| join           | 4         | Hecho con una o dos dimensiones, incluido el rol del aviso A                                                                                                                                                                                                               |
| temporal       | 4         | Uso de `dim_fecha` (mes, día de la semana)                                                                                                                                                                                                                                 |
| ranking        | 4         | Top N, porcentajes y promedios                                                                                                                                                                                                                                             |
| no respondible | 3         | Datos que no existen (teléfono, visitas) y una pregunta de documentos (política de publicación): se espera `NO_RESPONDIBLE`                                                                                                                                                |

Ninguna pregunta repite los ejemplos del prompt, y hay una prueba que lo verifica.

**Métrica: exactitud por resultado** (_execution accuracy_). Se ejecutan el SQL generado y el de referencia, y se comparan los resultados, no el texto del SQL:

- Los números se redondean a 2 decimales.
- El orden de las filas solo cuenta en los top N, y las filas empatadas pueden venir en cualquier orden.
- Se aceptan columnas de más.
- Algunas preguntas tienen referencias alternativas equivalentes. Por ejemplo, la fuente puede venir como código (`catalogo`) o como nombre (`Catálogo de avisos`).
- Listados largos (G3, G4): el asistente muestra hasta 50 avisos de miles. Es correcta si todos los avisos mostrados están en la referencia.

Antes de evaluar los modelos, se probó el evaluador con un "oráculo" que devuelve el SQL de referencia: obtuvo 26/26.

```powershell
.\.venv\Scripts\python.exe -m src.e4.evaluar                    # Gemini con respaldo Groq
.\.venv\Scripts\python.exe -m src.e4.evaluar --proveedor groq   # un solo proveedor
```

Los resultados por pregunta (SQL generado, proveedor, intentos, error) quedan en `artifacts/e4_eval/`.

### Resultados (27 y 28/11/2026)

**Antes y después de tomar el contexto del contrato.** La primera versión usaba descripciones escritas en el código y 20 preguntas. La segunda toma el contexto del contrato, que suma el glosario y las convenciones, y agrega las 5 preguntas de la gerencia.

| Corrida                                | Contexto                  | Preguntas | Correctas  | Exactas   | Al primer intento |
| -------------------------------------- | ------------------------- | --------- | ---------- | --------- | ----------------- |
| Gemini con respaldo Groq ¹             | Código                    | 20        | 18 (90 %)  | 18 (90 %) | 18                |
| Groq `openai/gpt-oss-120b`             | Código                    | 20        | 18 (90 %)  | 16 (80 %) | 18                |
| Groq con Gemini primero ²              | Contrato                  | 25        | 25 (100 %) | 22 (88 %) | 25                |
| Groq `openai/gpt-oss-120b`             | Contrato                  | 25        | 24 (96 %)  | 21 (84 %) | 24                |
| Gemini `gemini-3.5-flash-lite` (28/11) | Contrato con G2 precisado | 26        | 26 (100 %) | 24 (92 %) | 25                |
| Groq `openai/gpt-oss-120b` (28/11)     | Contrato con G2 precisado | 26        | 25 (96 %)  | 21 (81 %) | 25                |

¹ En la primera corrida, S1 a S4 las respondió Groq porque Gemini estaba saturado. Las otras 16 las respondió Gemini (`gemini-3.5-flash`).
² Gemini agotó su cupo diario después de la primera pregunta: 24 de las 25 las respondió Groq. La corrida del 28/11 con Gemini Flash-Lite completa la comparación.

"Exactas" exige además la misma cantidad de columnas. Las diferencias con "correctas" son respuestas con columnas de más, por ejemplo el total junto al día pedido.

**Qué cambió con el contrato:**

- **R2** (ranking de alertas) pasó de mal a bien en las dos corridas. El glosario dice que `SIN_DATO` no es una inmobiliaria, y ahora el modelo filtra `id_inmobiliaria <> 'SIN_DATO'`. Ojo: esta regla se escribió después de ver el error, así que la mejora en estas mismas preguntas es optimista.
- **J4** (total de republicaciones Premium) y **T2** (día de la semana) también salieron bien, pero con un solo modelo y una sola corrida no alcanza para atribuirlo al contrato.
- Las **5 preguntas de la gerencia** son nuevas para el modelo: salieron 5/5 en una corrida y 4/5 en la otra.

**Errores (para el informe):**

1. **`SIN_DATO` tomado como inmobiliaria** (R2, primera versión, los dos modelos). Causa: el contexto no definía el miembro desconocido. Se corrigió en el glosario del contrato.
2. **Definición de negocio ambigua** (G2, segunda corrida de Groq). A "¿cuántos avisos activos son la misma propiedad publicada más de una vez?", el modelo contó los grupos con más de un aviso en cualquier momento (157.116 del catálogo). La referencia cuenta los grupos con más de un aviso **activo** (138.489). Las dos lecturas son defendibles: el glosario no decía si la repetición se mira entre avisos activos o en toda la historia. En la otra corrida, el mismo modelo con el mismo prompt eligió la lectura de la referencia. Se corrigió en el glosario del contrato: si se piden activos, la repetición se cuenta entre activos.
3. **Respuesta que no es la pedida** (T2 con Gemini, J4 con Groq, primera versión). Devolvieron los 7 días en lugar del día con más republicaciones, y el detalle por inmobiliaria en lugar del total. Causa: no hay convención sobre la forma de la respuesta ("¿qué día…?" pide una fila).

Los modelos reconocieron siempre las preguntas no respondibles: teléfono, visitas y la política de publicación. Solo una vez hizo falta corregir una consulta por error de ejecución: G3 con Gemini Flash-Lite, ver el [informe](asistente.md).

**Variabilidad.** Con temperatura 0, el mismo modelo y el mismo prompt, G2 salió bien en una corrida y mal en la otra. Los porcentajes de una sola corrida tienen ruido: con 25 o 26 preguntas, una pregunta son unos 4 puntos.

## Informe y resultados

- [Informe `asistente.md`](asistente.md): por qué solo Text-to-SQL, decisiones, resultados y errores.
- [`resultados/`](resultados/): copia de cada corrida de evaluación (CSV pregunta por pregunta y resumen JSON). `artifacts/` no se sube a Git.
- No se hace RAG: la consigna permite elegir una sola pieza y los documentos internos no están en el paquete de datos.
