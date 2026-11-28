# Notebooks por entrega

Seleccionar el entorno `.venv` como kernel. La raíz del proyecto se busca en los directorios superiores, por lo que los notebooks funcionan desde sus nuevas subcarpetas.

```text
notebooks/
├── E1-ingenieria-datos/
│   ├── 00_reconocimiento_fuentes.ipynb
│   ├── bronze/01_ingesta_bronze.ipynb
│   ├── silver/02_normalizacion_silver.ipynb
│   └── gold/03_modelado_gold.ipynb
├── E2-features-modelos/
│   └── 04_features_modelos.ipynb
├── E3-nlp/
│   └── 05_texto.ipynb
├── E4-text-to-sql-rag/
└── E5-agentes/
```

## E1: orden de lectura y ejecución

1. [Reconocimiento de fuentes](E1-ingenieria-datos/00_reconocimiento_fuentes.ipynb): inventario, diccionario, completitud y relaciones.
2. [Bronze](E1-ingenieria-datos/bronze/01_ingesta_bronze.ipynb): ingesta, metadatos, conteos y manifiesto.
3. [Silver](E1-ingenieria-datos/silver/02_normalizacion_silver.ipynb): tipos, cotizaciones, cuarentena, reclamos y calidad.
4. [Gold](E1-ingenieria-datos/gold/03_modelado_gold.ipynb): candidatos, alertas, consultas y límites del prototipo.

Antes de ejecutar desde una copia nueva, generar los datos locales:

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe scripts/profile_sources.py
.\.venv\Scripts\python.exe scripts/execute_notebooks.py
```

Los notebooks guardan sus resultados de ejecución y reutilizan los Parquet disponibles. Bronze permite regenerarlos explícitamente con `REGENERAR_BRONZE = True`; con nuevos originales, volver a ejecutar las capas y el perfil. Los notebooks E4–E5 se incorporarán cuando se implemente cada etapa.

El [análisis E1](../docs/E1-ingenieria-datos/analisis-fuentes.md) contiene las métricas completas. Los datasets, los temporales y los reportes JSON quedan fuera de Git; el código, la documentación y los notebooks se versionan.
