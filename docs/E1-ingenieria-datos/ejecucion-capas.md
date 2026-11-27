# E1 · Ejecución local de Bronze, Silver y Gold

Fecha: 9 de noviembre de 2026. Entorno: Python 3.13 en `.venv`, DuckDB 2.0.0. Memoria DuckDB configurada en 1 GB y dos hilos por conexión; temporales en `artifacts/duckdb_tmp/`. Estos tiempos pertenecen a esta máquina y corrida, no son una garantía general.

## Ejecución de las capas

| Capa | Tiempo observado | Resultado |
|---|---:|---|
| Bronze | 77,24 s | 12 tablas Parquet del paquete; incluye siete tablas CRM y reclamos. |
| Silver | 51,32 s | Seis tablas Parquet, incluida cuarentena y reclamos. |
| Gold | 114,39 s | Cinco tablas de candidatos, alertas y agregaciones. |

La cotización externa agrega `bronze_tipo_cambio.parquet` y su manifiesto a Bronze. Los tiempos son de las ejecuciones por capa; no se ejecutó un benchmark de escalabilidad a 100×.

## Salidas Silver

| Tabla | Filas |
|---|---:|
| `silver_avisos` | 1,186,296 |
| `silver_avisos_quarantine` | 18,949 |
| `silver_captaciones` | 476,175 |
| `silver_historial_eventos` | 2,170,172 |
| `silver_inmobiliarias` | 2,516 |
| `silver_reclamos` | 5,285 |

### Cuarentena

| Motivo | Filas |
|---|---:|
| FUERA_ALCANCE_NACIONAL | 18,949 |

Se verificó: 1.205.245 filas de avisos Bronze = 1.186.296 aceptadas + 18.949 en cuarentena. No hay IDs nulos o repetidos en Silver ni inmobiliarias informadas sin correspondencia. La categoría país de los originales se conserva; los avisos extranjeros se apartan del alcance nacional.

## Salidas Gold

| Tabla | Filas |
|---|---:|
| `avisos_unificados` | 1,186,296 |
| `pares_candidatos` | 3,940,820 (antes del cambio de score: 6,721,148) |
| `eventos_republicacion` | 5,453 |
| `flags_contradiccion` | 16,599 |
| `resumen_inmobiliaria_mes` | 31,805 |

**Nota sobre `pares_candidatos` (score v1.2.0).** El score anterior trataba los datos faltantes como coincidencia (superficie sin dato contaba como diferencia 0). Ahora se promedia solo sobre los campos comparables y se exige `peso_evidencia >= 0.50`. Con la corrida completa el conjunto pasó de 6.721.148 a 3.940.820 pares (-41 %). En una muestra de 1 de cada 25 bloques espaciales la reducción fue de -31 % y el 98 % de los pares descartados tenía la superficie sin dato.

Se comprobaron claves primarias no nulas y únicas en las cinco tablas, las ocho relaciones de claves foráneas programadas, orden temporal de las republicaciones y consistencia del indicador mensual. Todas las sugerencias de pares requieren revisión humana. La validación técnica no mide precisión, recall ni infracciones.

## Cambios necesarios para esta ejecución

- Se ubicó el Excel original en `data/0-raw/red_nea/avisos_red_nea.xlsx`, sin cambiar sus bytes, y se leyó con encabezados en la tercera fila. Silver consume su copia Bronze.
- Se corrigió la huella por fila: la expresión anterior con `COLUMNS(*)` generaba varias columnas de hash. Ahora se calcula una sola sobre el contenido completo.
- Se extrajo SQLite por bloques con `sqlite3` y PyArrow, en modo de solo lectura, sin instalar extensiones externas.
- Se conservaron decimales originales de historial y captaciones antes de aplicar formatos latinos alternativos.
- Se separaron países fuera de Argentina y precios negativos en cuarentena, manteniendo los originales en Bronze.
- Se incorporó `silver_reclamos`: texto original, categorías, fechas, tiempo hasta resolución y procedencia. No alimenta el detector al alta.
- Se eliminaron tasas cambiarias ficticias. Se utiliza la caché real de ArgentinaDatos para dólar oficial de venta (no MEP), con hashes y manifiesto; si no hay una tasa verificable, el proceso falla explícitamente.
- No se imputan ambientes NEA sumando uno a los dormitorios. El estado activo se calcula al corte del 31 de julio de 2026.
- **Corrección de republicaciones (10 de noviembre de 2026).** Las republicaciones se reconstruyen desde el historial (baja seguida de alta del mismo aviso) y ya no por similitud entre avisos distintos: pasaron de 1.022.181 eventos a 5.453, todos del feed. En Silver, los eventos de avisos `FI-` ahora se enlazan con su aviso (antes 265.476 quedaban huérfanos) y se descartan 20.303 altas/bajas duplicadas el mismo día (4.109 con precios en distinta escala, marcadas con `precio_conflicto_flag`). Quedan 44.868 eventos sin aviso conformado (códigos `UNI-` y avisos fuera de alcance).
- Se corrigieron las bajas por mes de baja, el stock activo mensual y el conteo de avisos nuevos distintos con alertas de republicación.
- Se corrigieron rutas de notebooks, métricas Silver inexistentes y consultas que confundían pares con avisos activos. Se quitó la política de sanciones sin respaldo del notebook Gold.

## Correcciones del 27 de noviembre de 2026

Se regeneraron Silver y Gold sobre el mismo Bronze. Las tablas de arriba conservan los conteos de la corrida del 9 y 10 de noviembre; abajo figura lo que cambió.

| Error corregido | Antes | Ahora |
|---|---:|---:|
| Precios del historial con punto de miles leídos como decimales (`370.000` → 370) | 332.014 eventos mal leídos | 0 |
| Altas o bajas duplicadas con precio conflictivo (consecuencia del error anterior) | 4.109 | 0 |
| `fecha_captacion` interpretada | 0 de 476.175 | 476.175 |
| Fecha de reclamo interpretada | 3.927 de 5.285 | 5.285 |
| Fecha de alta de inmobiliarias del CRM interpretada | 1.765 de 2.508 | 2.508 |
| Alertas de ambientes, dormitorios y operación sin fragmento de evidencia | 8.136 | 0 |
| Alertas `PRECIO_TEXTUAL_FALTANTE` (el detector no funcionaba) | 0 | 3.408 |
| Avisos en el grupo `id_grupo_propiedad` más grande | 16.612 | 345 |
| Avisos en zona `revision_humana` en `avisos_unificados` | 837.956 | 231.542 |

Otros cambios:

- Las descripciones decodifican entidades HTML, incluso repetidas (101.280 avisos cambiaron).
- Los nueve nombres de inmobiliarias de la Red NEA se vinculan con su ID del CRM cuando el nombre coincide (sin distinguir mayúsculas ni espacios) con una única inmobiliaria de Chaco o Corrientes. `silver_inmobiliarias` pasa de 2.516 a 2.508 filas. **Es un supuesto por nombre:** la planilla no trae CUIT ni otro identificador para confirmarlo.
- Totales actuales: `flags_contradiccion` 20.007 y `resumen_inmobiliaria_mes` 31.715. `pares_candidatos` (3.940.820) y `eventos_republicacion` (5.453) conservan sus filas e identificadores; en 469 pares de la Red NEA cambia `misma_inmobiliaria_flag`.
- Los 400 pares etiquetados siguen existiendo. Cambian variables de E2 en 41 de ellos (los 40 de la Red NEA y uno de cruce), además de los grupos de validación.

Siguen sin corregir (cambian los pares candidatos): coordenadas invertidas en 6.278 avisos del sur, localidad `NaN` en 10.545 avisos del feed, comillas en los títulos del feed, similitud de títulos calculada por letras y falta de cruces catálogo–feed en CABA y de la Red NEA con las otras fuentes. Los grupos de propiedad siguen siendo heurísticos: el mayor junta 345 avisos de 206 inmobiliarias.

## Uso de IA

- **En qué se usó:** el 27/11/2026 un asistente de IA (Claude) revisó E1, detectó los errores de la sección anterior, escribió las correcciones y sus pruebas, regeneró Silver y Gold y comparó las salidas con las previas.
- **Uso anterior en E1:** _completar_
- **Qué verificó el equipo por su cuenta:** _completar_
- **Práctica o método seguido:** _completar_

## Límites de negocio todavía pendientes

- Los bloques espaciales y `id_grupo_propiedad` son heurísticos. Pueden omitir cruces entre fuentes con distintas jerarquías geográficas o agrupar unidades distintas. Falta evaluar candidatos y cobertura con una muestra etiquetada.
- Las 5.453 republicaciones son un hecho registrado en el historial, no una infracción. Solo cubren avisos del feed; el historial no trae el precio previo a la baja, así que no se puede evaluar cambio de precio ni legitimidad por ese camino. Falta detectar la misma propiedad republicada con otro código, que depende de corregir los pares candidatos. Esos avisos conservan `es_activo = FALSE` y `fecha_dudosa_flag` en Silver aunque hayan vuelto a publicarse.
- Las alertas textuales actuales son reglas principalmente sobre el título y controles estructurados. Falta comparar descripción y superficies extraídas del texto en E3.
- Falta conservar y normalizar la periodicidad del alquiler en el modelo conformado antes de usar diferencias de precio como evidencia fuerte. Las categorías geográficas también requieren armonización adicional.
- El país ausente, coordenadas inválidas, nulos de características y categorías poco precisas siguen requiriendo tratamiento explícito. Que una fecha de baja sea posterior al corte no implica que ya hubiese ocurrido al momento del análisis.
- La política oficial de publicación, sanciones y descargo no está disponible entre los insumos; la pregunta 5 queda pendiente para E4.

## Evidencia reproducible

- `data/1-bronze/ingestion_manifest.json`.
- `data/1-bronze/tipo_cambio_manifest.json`.
- `data/2-silver/silver_quality_report.json`.
- `data/3-gold/gold_quality_report.json`.
- `artifacts/E1/perfil_fuentes.json`.
- `artifacts/E1/ejecucion_notebooks.json` (ejecución de celdas).
- `artifacts/E1/entorno.txt` (dependencias instaladas).

Los archivos anteriores son locales e ignorados por Git. El análisis y este resumen se versionan. Los originales se comprueban nuevamente por SHA-256 desde el notebook de reconocimiento.

## Verificación final

Se ejecutaron los cuatro notebooks en orden de reconocimiento, Bronze, Silver y Gold: **33 celdas de código completadas sin errores**. Las cuatro pruebas de regresión de ingesta aprobaron y las dependencias pasaron pip check. Los notebooks guardan los resultados y la ejecución detallada queda en el JSON local.
