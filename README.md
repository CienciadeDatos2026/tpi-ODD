# Laboratorio Integrador · TPI · ODD

- **Cátedra:** Ciencia de Datos 2026.
- **Equipo 9:** ODD · O'Reilly-Driven Decision.
- **Situación 9:** Avisos a unificar o corregir · Calidad del catálogo de Properati.
- **Alcance:** nacional, integrando catálogo, feed de inmobiliarias y red del NEA.

Identificar posibles avisos de la misma propiedad, secuencias de republicación y contradicciones, conservando evidencia para revisión. El prototipo E1 propone candidatos: la identidad física y los umbrales requieren evaluación antes de automatizar decisiones.

## Equipo

1. Araujo, Sabrina.
2. Ferrazzano, Máximo Agustín.
3. Kozak Riehme, Paula.
4. Leconte, Santiago.
5. Rodríguez Scornik, Matías.

## Entregas y evidencia

| Entrega | Estado y alcance | Documentación |
|---|---|---|
| E0 · Problema y fuentes | Planteo y selección inicial | [Ficha](ficha.md) |
| E1 · Ingeniería de datos | Fuentes inspeccionadas y capas ejecutadas localmente; controles técnicos aprobados, evaluación de negocio pendiente | [Índice E1](docs/E1-ingenieria-datos/README.md) · [Análisis y diccionario](docs/E1-ingenieria-datos/analisis-fuentes.md) · [Ejecución y límites](docs/E1-ingenieria-datos/ejecucion-capas.md) |
| E2 · Features y modelos | 400 pares etiquetados, línea base, bitácora, dos familias de modelos, análisis de errores y conclusiones; modelo final E11 (AP 0,91 contra 0,71) | [Guía E2](docs/E2-features-modelos/README.md) · [Etiquetado](etiquetas/README.md) · `notebooks/E2-features-modelos/` |
| E3 · NLP | Ocultado de datos personales, TF-IDF, pistas con reglas y embeddings; con texto, AP 0,96 contra 0,90 sin texto (misma familia) y 0,91 de E2; encuentra más duplicados, con algo más de falsos positivos si el umbral se elige aparte. Los embeddings se probaron y no mejoran el modelo propuesto | [Guía E3](docs/E3-nlp/README.md) · `notebooks/E3-nlp/` |
| E4 · Text-to-SQL y RAG | Se eligió solo Text-to-SQL. Asistente sobre el modelo estrella con Gemini y respaldo Groq; 26 preguntas de prueba, entre 96 % y 100 % correctas | [Guía E4](docs/E4-text-to-sql/README.md) · [Informe](docs/E4-text-to-sql/asistente.md) · [Notebook de demo](notebooks/E4-text-to-sql-rag/demo_text_to_sql.ipynb) |
| E5 · Agentes | Agente que, ante un pedido o un evento (cierre de mes, avisos nuevos), usa el Text-to-SQL de E4 o el modelo de E3 y propone tareas o alertas según una matriz de criterios con dos líneas: sanción por republicaciones (C0 a C4) y calidad de datos por contradicciones (D0 a D2), que solo pide correcciones. Las alertas esperan aprobación humana y abren el plazo de descargo. Al ingresar avisos nuevos retiene los posibles duplicados, que decide una persona. Página web con Streamlit que elige sola entre reglas fijas y agente. En 31 casos: automático 31/31 con 44 llamadas al modelo en lugar de 80, reglas solas 16/31 | [Guía E5](docs/E5-agentes/README.md) · `streamlit run src/e5/app.py` |

## Datos y arquitectura

```text
data/0-raw/ → Bronze (Parquet y trazabilidad)
           → Silver (tipos, calidad, cuarentena y reclamos)
           → Gold (candidatos, alertas y agregaciones)
```

Los datos y resultados quedan locales e ignorados por Git. Descargar las fuentes en `data/0-raw/` conservando esta estructura:

```text
catalogo_avisos.csv
historial_publicacion.csv
crm_properati.sqlite
reclamos.csv
feed_inmobiliarias/feed_AAAA_MM.json
red_nea/avisos_red_nea.xlsx
_archives/                         # respaldo ZIP; no se ingiere otra vez
```

El [análisis E1](docs/E1-ingenieria-datos/analisis-fuentes.md) registra conteos, fechas, tipos, faltantes, claves y relaciones de los archivos realmente disponibles. El CSV de cotizaciones se obtiene de ArgentinaDatos y se conserva como caché local con manifiesto; no se utiliza una tasa fija inventada.

## Preparar y ejecutar en Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe scripts/profile_sources.py
.\.venv\Scripts\python.exe scripts/execute_notebooks.py
```

Para ejecutar una capa: `main.py --layer bronze`, `--layer silver` o `--layer gold`. Silver necesita Bronze; Gold necesita Silver. Las salidas se reemplazan al regenerar una capa. Los notebooks por defecto inspeccionan los resultados existentes; abrirlos con el kernel `.venv`.

DuckDB usa por defecto 1 GB de memoria y dos hilos por conexión, con temporales en `artifacts/duckdb_tmp/`. Se puede ajustar mediante `ODD_MEMORY_LIMIT` y `ODD_THREADS` según los recursos disponibles. El uso total de Python también consume memoria; la configuración de DuckDB no limita todos los procesos del sistema.

## Notebooks y código

- [Guía de notebooks](notebooks/README.md): uno o más por entrega, de E1 a E5.
- [Código reutilizable](src/README.md): pipeline de capas, modelos (E2 y E3), Text-to-SQL (E4) y agente (E5).
- [Uso de IA](docs/uso-de-ia.md): cómo se usó en cada entrega y qué verificó el equipo.
- [Contrato Gold](docs/contrato_datos_gold.md): grano y campos de las salidas, con límites del prototipo.
- [Modelo estrella](docs/E1-ingenieria-datos/modelo-estrella.md): hechos y dimensiones sobre Gold para análisis y Text-to-SQL (`main.py --layer estrella`).
- `scripts/profile_sources.py`: reproduce el perfil y el documento de análisis.
- `scripts/generate_silver_notebook.py`: regenera la plantilla Silver en su nueva ubicación.
- `scripts/execute_notebooks.py`: ejecuta las celdas y guarda outputs con el entorno invocante.
