# E4 · Text-to-SQL

Responde preguntas en español con una consulta SQL sobre el [modelo estrella](../E1-ingenieria-datos/modelo-estrella.md) (`data/3-gold/gold_estrella.duckdb`).

## Cómo funciona

1. Se arma el prompt con el esquema (tablas, columnas, valores posibles y relaciones), reglas y tres ejemplos de pregunta → SQL.
2. El LLM devuelve una consulta. Se usa **Gemini** (plan gratis de Google AI Studio). Si se agota el cupo, el servicio está saturado o falta la clave, se pasa a **Groq** (gratis) o a **xAI/Grok** (pago), según `LLM_RESPALDO`.
3. Antes de ejecutar, se valida que sea **una sola sentencia SELECT** y que no lea archivos (`read_csv`, `FROM 'archivo'`, `ATTACH`, `PRAGMA`, etc.). La base se abre en **solo lectura**, con tope de filas (200) y de tiempo (60 s).
4. Si DuckDB devuelve un error, se le muestra al modelo para que corrija la consulta, hasta 3 intentos.
5. Si la pregunta no se puede responder con estos datos, el modelo responde `NO_RESPONDIBLE`, en lugar de inventar.

Las respuestas del LLM se guardan en `artifacts/e4_cache/llm_cache.json` (local, ignorado por Git). Repetir una pregunta no gasta cupo. Para forzar una respuesta nueva se usa `--sin-cache`.

## Preparación

1. Copiar `.env.example` como `.env` en la raíz del repo. `.env` está ignorado por Git: nunca subir claves.
2. Clave de Gemini: [aistudio.google.com](https://aistudio.google.com) → *Get API key*. Completar `GEMINI_API_KEY`.
3. Clave de respaldo de Groq: [console.groq.com/keys](https://console.groq.com/keys). Completar `GROQ_API_KEY`.
4. Instalar dependencias: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` (agrega `google-genai`).
5. Tener la estrella generada: `.\.venv\Scripts\python.exe main.py --layer estrella`.

**Cupo gratis.** El límite es por proyecto de Google, se reinicia a medianoche hora del Pacífico y cambia seguido: verlo en AI Studio. Si el modelo configurado tiene poco cupo, cambiar `GEMINI_MODEL` (por ejemplo, a una versión *Flash-Lite*). Los nombres de modelo también cambian: si uno deja de existir, se reemplaza en `.env`.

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

| Archivo | Qué hace |
|---|---|
| [`src/e4/llm.py`](../../src/e4/llm.py) | Proveedores (Gemini y compatibles con OpenAI), respaldo automático y caché |
| [`src/e4/esquema.py`](../../src/e4/esquema.py) | Descripción del esquema estrella para el prompt |
| [`src/e4/text_to_sql.py`](../../src/e4/text_to_sql.py) | Prompt, validación, ejecución con reintentos y consola |
| [`tests/test_text_to_sql.py`](../../tests/test_text_to_sql.py) | Pruebas con proveedores falsos: no usan red ni cupo |

## Pendiente

- Conjunto de evaluación (15–20 preguntas con su resultado esperado) y métrica de exactitud por resultado.
- Notebook de la entrega en `notebooks/E4-text-to-sql-rag/`.
- Parte RAG.
