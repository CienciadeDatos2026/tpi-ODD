# E1 · Ingeniería de datos

- [Análisis y diccionario de las fuentes reales](analisis-fuentes.md): contenido, grano, claves, completitud, fechas, categorías, problemas y utilidad para la situación 9.
- [Ejecución de capas](ejecucion-capas.md): resultados locales, controles y limitaciones.
- [Notebooks por capa](../../notebooks/README.md).
- [Contrato Gold](../contrato_datos_gold.md).
- [Modelo estrella sobre Gold](modelo-estrella.md): hechos y dimensiones de consumo (patrón Denormalizer, Konieczny cap. 8).

Los documentos `diccionario_bronce.md` y `modelo_gold.md` suministrados como referencia describen otro recorte (reclamos y consultas). Se aprovecha su forma de documentar claves, granularidad y límites; no se adopta ese esquema de hechos como reemplazo de Gold de la situación 9. En cambio, sobre Gold se publica un [modelo estrella propio](modelo-estrella.md) para consultar, sin reemplazar las tablas Gold.
