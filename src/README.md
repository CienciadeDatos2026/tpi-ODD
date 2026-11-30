# Código reutilizable

- `io/`: lectores de CSV, JSON, Excel y SQLite en modo de solo lectura.
- `bronze/`: orquestación de ingesta y manifiesto.
- `silver/`: normalización, cuarentena, tablas conformadas y reporte técnico.
- `gold/`: candidatos, secuencias, alertas, agregaciones, validación de claves y esquema estrella de consumo (`star_schema.py`).
- `ml/`: entrega 2 (muestra y planillas de etiquetado, variables, modelos, bitácora de experimentos).
- `nlp/`: entrega 3 (ocultado de datos personales, variables de texto y experimentos).
- `e4/`: entrega 4 (asistente Text-to-SQL: contexto desde el contrato, proveedores de LLM, validación y evaluación).
- `e5/`: entrega 5 (agente: herramientas, matriz de criterios, revisión de duplicados, página web y evaluación).
- `utils/paths.py`: rutas relativas a la raíz del proyecto.
- `utils/database.py`: conexiones DuckDB limitadas en memoria e hilos, con temporales locales.
- `utils/hashing.py`: hashes de archivos y registros completos.

El punto de entrada es `main.py`. El análisis de fuentes se reproduce con `scripts/profile_sources.py`. Los límites de los detectores y la evidencia de la ejecución se registran en [E1](../docs/E1-ingenieria-datos/README.md).
