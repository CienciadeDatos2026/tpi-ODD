# Notebooks

Esta carpeta queda preparada para las etapas de análisis e ingeniería de datos. V0 se documenta en [ficha.md](../ficha.md) y no requiere un notebook.

Cuando comience E1:

- Usar nombres ordenados y descriptivos, por ejemplo `01_reconocimiento_e_integracion.ipynb`.
- Indicar propósito, entradas, salidas y pasos de ejecución al inicio.
- Leer originales desde `data/0-raw/` y guardar ingestas en `data/1-bronze/`, datos normalizados en `data/2-silver/` y tablas del caso en `data/3-gold/`, según [la guía de datos](../data/README.md).
- Mover a `src/` la lógica que deba reutilizarse.
- Ejecutar desde un kernel limpio antes de revisar resultados y evitar versionar salidas masivas que repliquen las fuentes.

El inventario inicial se completa en [docs/inventario-fuentes.md](../docs/inventario-fuentes.md).
