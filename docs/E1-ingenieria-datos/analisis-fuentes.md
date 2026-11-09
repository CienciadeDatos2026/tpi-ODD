# E1 · Reconocimiento y diccionario de fuentes reales

Inspección UTC: `2026-11-09T14:22:26.118212+00:00`. Batch Bronze: `499789c9-510b-4013-9c22-66e3d204d8b1`.

## Alcance y método

Perfil completo de los archivos descargados en `data/0-raw/` y de las siete tablas del CRM, usando sus copias Bronze. Los conteos recorren las tablas completas; no son estimaciones de muestras. Los hashes permiten comprobar que los originales no cambian. Los nulos, vacíos y marcadores textuales se informan por separado según su representación en Bronze: el lector CSV interpreta los campos vacíos como NULL. Los tipos del diccionario son los de lectura Bronze, no un contrato de negocio ya validado.

Las descripciones de campos son interpretaciones del esquema y del caso 9. Los documentos de referencia `diccionario_bronce.md` y `modelo_gold.md` ayudan a presentar grano, claves y usos, pero su modelo de reclamos/consultas no sustituye el modelo Gold de ODD. No se publican textos, contactos ni identificadores de registros como ejemplos.

Reproducción: `.venv\Scripts\python.exe main.py --layer bronze` y luego `.venv\Scripts\python.exe scripts/profile_sources.py`. Métricas detalladas locales: `artifacts/E1/perfil_fuentes.json`.

## Fuentes y utilidad para la situación 9

| Fuente | Filas | Columnas | Grano | Utilidad |
|---|---:|---:|---|---|
| catalogo_avisos | 992,192 | 25 | Un aviso del catálogo de origen. | Principal para duplicados, atributos, texto y vigencia; no contiene identidad física validada. |
| crm_asesores | 9,451 | 4 | Un asesor registrado. | Contexto relacional; sin uso directo como predictor de duplicados. |
| crm_captaciones | 476,175 | 8 | Una captación de una inmobiliaria. | Complementaria para contexto y contraste; no demuestra que dos avisos sean la misma unidad física. |
| crm_inmobiliarias | 2,508 | 9 | Una inmobiliaria registrada en CRM. | Padrón principal para asociar publicaciones, reclamos y resúmenes mensuales. |
| crm_operaciones | 40,739 | 9 | Una operación registrada. | Resultado comercial posterior; excluir como variable de entrada al publicar. |
| crm_publicaciones | 992,192 | 5 | Una publicación registrada en CRM. | Puente principal entre ID del catálogo e inmobiliaria; validar cardinalidad y cobertura. |
| crm_reservas | 46,886 | 8 | Una reserva registrada. | Resultado comercial posterior; excluir de las variables del detector al publicar. |
| crm_visitas | 158,164 | 6 | Una visita registrada. | Auditoría o evaluación posterior; excluir del modelo que decide al publicar por fuga temporal. |
| feed_inmobiliarias | 210,553 | 20 | Un aviso del feed con su archivo mensual. | Principal para coincidencias dentro del feed y entre vías de ingreso; verificar si los meses son cohortes o versiones. |
| historial_publicacion | 2,190,475 | 8 | Un evento de un aviso. | Principal para reconstruir ciclos baja/alta y cambios; usar solo los eventos conocidos al momento de decisión. |
| reclamos | 5,285 | 8 | Un reclamo de soporte. | Complementaria para análisis de errores e impacto; no usar como entrada del detector al publicar ni como verdad de infracción. |
| red_nea / Corrientes | 1,016 | 11 | Una fila de propiedad de una hoja regional. | Principal para cobertura NEA; conservar direcciones, contactos y textos, sin inventar coordenadas ni ambientes. |
| red_nea / Resistencia | 1,484 | 11 | Una fila de propiedad de una hoja regional. | Principal para cobertura NEA; conservar direcciones, contactos y textos, sin inventar coordenadas ni ambientes. |
| tipo_cambio | 678 | 2 | Una cotización diaria de venta del dólar oficial. | Fuente externa para comparar precios ARS/USD por fecha con ASOF; conservar caché y procedencia, sin tasas ficticias. |

## Archivos originales y huellas

El ZIP archivado es respaldo y no se ingiere otra vez. Su contenido coincide con los JSON extraídos cuando `zip_crc_ok` es verdadero.

| Archivo relativo a raw | Bytes | SHA-256 |
|---|---:|---|
| `_archives/feed_inmobiliarias-20261109T134100Z-1-001.zip` | 65,353,221 | `ec0850cf7e0bfd049e0c0b6152f19989f2c39605e2953dcf88d110159d0e886f` |
| `catalogo_avisos.csv` | 904,379,912 | `b4cf7b00dd3719f12fc3431c072079d04772d939c0443001a872d0da1a36d4db` |
| `crm_properati.sqlite` | 99,758,080 | `caeb0352f46c5e3817fe4b4553410d63acc71ee778f15a7069313fd071da584a` |
| `feed_inmobiliarias/feed_2025_06.json` | 61,306 | `198edcb1fd385e50a5636a3fe942b3b901fe17d2da2ed6863ffa7e7536781531` |
| `feed_inmobiliarias/feed_2025_07.json` | 704,425 | `eae29672c5b857cdac80a110a3a713b8fc03bc8533d4ce8d1ad2c8dfdb8329c5` |
| `feed_inmobiliarias/feed_2025_08.json` | 1,328,334 | `e205852a5a9a3846c6893e983c1e6fb8f9d37d49f4c0ad3ac72506b29eaced31` |
| `feed_inmobiliarias/feed_2025_09.json` | 1,533,366 | `ab172d8d58554274bc9f4eb3c38e5ec481b448ca9ca48c780ae570b971a7b65c` |
| `feed_inmobiliarias/feed_2025_10.json` | 1,801,590 | `a07f8b5675d547a4bd59653ef6810e561f472a82042a109212614b349da6c5bb` |
| `feed_inmobiliarias/feed_2025_11.json` | 1,850,510 | `cb2fffa64637aa005d649597f574b48c521bd79974ea2e88bbbdb87c055a9faa` |
| `feed_inmobiliarias/feed_2025_12.json` | 1,992,604 | `f0ebd3b226ba7778512b39777f0b38348664670607135a0dc67e67cff1860bb9` |
| `feed_inmobiliarias/feed_2026_01.json` | 2,558,453 | `adfb71c8ea66797553b4ab81010d07dba803ee88a4dc72e8433d4de6fe0b295d` |
| `feed_inmobiliarias/feed_2026_02.json` | 2,898,193 | `a7c1b5d88fb7e6c197763589fc72f52c100a0d492ccbc50df5e8bcb078674bd7` |
| `feed_inmobiliarias/feed_2026_03.json` | 4,421,388 | `5bae053c536208fa39f3cc9bd7b6d8353cf98a962a8121d359f254de46887eba` |
| `feed_inmobiliarias/feed_2026_04.json` | 24,844,287 | `f1772d40cc227ba1030a03b21e99dadc3f54ddc366ec0cfca9667285db4d6693` |
| `feed_inmobiliarias/feed_2026_05.json` | 62,922,073 | `0877f952b637aff230d840ee4d3024518c32254d4d294a0d187838f0a508c5e9` |
| `feed_inmobiliarias/feed_2026_06.json` | 75,410,335 | `cdad664263fb6b369f3820d2a7c3d88d3b53d4a2adf65c03eb7abd85e1865c17` |
| `feed_inmobiliarias/feed_2026_07.json` | 79,144,690 | `479ebed5ef610ef77445b9db3e7b759892353867467997eef61638c2058e20f4` |
| `historial_publicacion.csv` | 121,500,167 | `746df80427206a6151fd50be93df3e374f231f1f0372f21ff942c320ab6c4321` |
| `reclamos.csv` | 752,859 | `c5021ebd9a497cf147e01b1cd6789a6c6c5368a24200c72a037f156b0a944705` |
| `red_nea/avisos_red_nea.xlsx` | 154,444 | `8ddd4f80fcdd5bb513ee6beededbcc76d28aa875d3c39af2e688982cb3735003` |
| `tipo_cambio_fallback.csv` | 12,941 | `adbf42495f4e006136e25d281c5687823ead254edc60e15217f45b169b3787af` |

## Relaciones comprobadas por identificador

Cobertura sobre filas de la tabla izquierda; la tabla derecha se reduce a claves distintas para evitar multiplicación. Coincidir por ID valida una referencia de registro, no que dos avisos representen la misma propiedad física.

| Relación | Filas izquierda | Clave informada | Coinciden | Sin coincidencia | Cobertura |
|---|---:|---:|---:|---:|---:|
| Catálogo → CRM publicaciones | 992,192 | 992,192 | 992,192 | 0 | 100.0% |
| Feed → CRM inmobiliarias | 210,553 | 210,553 | 210,553 | 0 | 100.0% |
| Reclamos → CRM inmobiliarias | 5,285 | 5,285 | 5,285 | 0 | 100.0% |
| Captaciones → catálogo | 476,175 | 476,175 | 476,175 | 0 | 100.0% |
| Historial → catálogo | 2,190,475 | 2,190,475 | 1,860,765 | 329,710 | 84.95% |
| Historial → feed | 2,190,475 | 2,190,475 | 310,514 | 1,879,961 | 14.18% |

## catalogo_avisos

**Contenido y grano:** Un aviso del catálogo de origen. **Uso:** Principal para duplicados, atributos, texto y vigencia; no contiene identidad física validada.

Filas: **992,192**. Copias exactas adicionales: **0**. Clave candidata `id`: **992,192** informadas y **992,192** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id` | VARCHAR | 0 | 0 | 0 | Identificador del aviso en el catálogo; no identifica una propiedad física. |
| `ad_type` | VARCHAR | 0 | 0 | 0 | Clase de registro publicitario declarada. |
| `start_date` | VARCHAR | 0 | 0 | 0 | Inicio de publicación informado por el catálogo. |
| `end_date` | VARCHAR | 0 | 0 | 0 | Fin de publicación; 9999-12-31 es un centinela, no una baja real. |
| `created_on` | VARCHAR | 0 | 0 | 0 | Fecha de creación informada; no equivale necesariamente al inicio de publicación. |
| `lat` | VARCHAR | 153,198 | 0 | 0 | Componente denominado lat en origen; contrastar sus rangos por posible inversión. |
| `lon` | VARCHAR | 152,263 | 0 | 0 | Componente denominado lon en origen; contrastar sus rangos por posible inversión. |
| `l1` | VARCHAR | 0 | 0 | 0 | País declarado. |
| `l2` | VARCHAR | 0 | 0 | 0 | Provincia o subdivisión comercial declarada. |
| `l3` | VARCHAR | 57,455 | 0 | 0 | Partido/departamento o barrio de CABA; nivel territorial heterogéneo. |
| `l4` | VARCHAR | 766,797 | 0 | 0 | Localidad declarada cuando está disponible. |
| `l5` | VARCHAR | 987,481 | 0 | 0 | Barrio declarado cuando está disponible. |
| `l6` | VARCHAR | 992,192 | 0 | 0 | Nivel geográfico adicional de origen; verificar su completitud. |
| `rooms` | VARCHAR | 489,147 | 0 | 0 | Cantidad de ambientes declarados. |
| `bedrooms` | VARCHAR | 601,493 | 0 | 0 | Cantidad de dormitorios declarados. |
| `bathrooms` | VARCHAR | 219,171 | 0 | 0 | Cantidad de baños declarados. |
| `surface_total` | VARCHAR | 544,028 | 0 | 0 | Superficie total declarada en m². |
| `surface_covered` | VARCHAR | 555,231 | 0 | 0 | Superficie cubierta declarada en m². |
| `currency` | VARCHAR | 47,251 | 0 | 0 | Moneda del precio. |
| `price_period` | VARCHAR | 622,253 | 0 | 0 | Período del precio; necesario para comparar alquileres. |
| `title` | VARCHAR | 28 | 0 | 0 | Título original del aviso; evidencia para NLP y contradicciones. |
| `description` | VARCHAR | 22 | 0 | 0 | Descripción original; preservar como evidencia textual. |
| `property_type` | VARCHAR | 0 | 0 | 0 | Tipo de propiedad declarado. |
| `operation_type` | VARCHAR | 0 | 0 | 0 | Tipo de operación declarado. |
| `price` | VARCHAR | 44,381 | 0 | 0 | Precio en la moneda y periodicidad declaradas. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `start_date` | 2025-07-04 | 2026-07-27 | 0 | 0 |
| `end_date` | 2025-07-04 | 2026-09-25 | 0 | 191,147 |
| `created_on` | 2025-07-04 | 2026-07-27 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `lat` | -180.0 | -35.045025 | 0 | 838,994 | 0 | 0 |
| `lon` | -54.8424641 | 85.0511287798 | 0 | 839,137 | 0 | 0 |
| `rooms` | 1.0 | 40.0 | 0 | 0 | 0 | 0 |
| `bedrooms` | -13.0 | 900.0 | 0 | 10 | 21,588 | 0 |
| `bathrooms` | 1.0 | 20.0 | 0 | 0 | 0 | 0 |
| `surface_total` | -200.0 | 200000.0 | 0 | 6 | 220 | 0 |
| `surface_covered` | -170.0 | 27000000.0 | 0 | 11 | 0 | 0 |
| `price` | 0.0 | 3100000000.0 | 0 | 0 | 2,981 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **ad_type:** Propiedad: 992,192
- **l1:** Argentina: 973,422; Uruguay: 17,929; Estados Unidos: 783; Brasil: 58
- **l2:** Capital Federal: 249,738; Buenos Aires Costa Atlántica: 178,712; Bs.As. G.B.A. Zona Norte: 127,510; Bs.As. G.B.A. Zona Sur: 112,975; Santa Fe: 93,111; Bs.As. G.B.A. Zona Oeste: 73,172; Córdoba: 60,877; Buenos Aires Interior: 22,280; Mendoza: 11,558; Neuquén: 10,642; Maldonado: 10,101; Montevideo: 6,318; Río Negro: 5,507; Tucumán: 5,425; Entre Ríos: 5,113
- **currency:** USD: 722,707; ARS: 220,109; (nulo): 47,251; UYU: 2,085; PEN: 40
- **price_period:** (nulo): 622,253; Mensual: 369,836; Semanal: 87; Diario: 16
- **property_type:** Departamento: 375,203; Otro: 239,725; Casa: 179,720; Lote: 80,772; PH: 35,868; Local comercial: 35,638; Oficina: 26,616; Cochera: 9,464; Depósito: 7,499; Casa de campo: 1,687
- **operation_type:** Venta: 762,318; Alquiler: 199,399; Alquiler temporal: 30,475

## crm_asesores

**Contenido y grano:** Un asesor registrado. **Uso:** Contexto relacional; sin uso directo como predictor de duplicados.

Filas: **9,451**. Copias exactas adicionales: **0**. Clave candidata `id_asesor`: **9,451** informadas y **9,451** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_asesor` | VARCHAR | 0 | 0 | 0 | Identificador de asesor. |
| `id_inmobiliaria` | VARCHAR | 0 | 0 | 0 | Identificador declarado de inmobiliaria. |
| `nombre` | VARCHAR | 0 | 0 | 0 | Nombre registrado de la entidad. |
| `email` | VARCHAR | 0 | 0 | 0 | Correo registrado; no aporta identidad de la propiedad física. |

## crm_captaciones

**Contenido y grano:** Una captación de una inmobiliaria. **Uso:** Complementaria para contexto y contraste; no demuestra que dos avisos sean la misma unidad física.

Filas: **476,175**. Copias exactas adicionales: **0**. Clave candidata `id_captacion`: **476,175** informadas y **476,175** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_captacion` | VARCHAR | 0 | 0 | 0 | Identificador del registro de captación. |
| `id_aviso` | BIGINT | 0 | 0 | 0 | Referencia al aviso; conservar el sistema de origen. |
| `id_inmobiliaria` | VARCHAR | 0 | 0 | 0 | Identificador declarado de inmobiliaria. |
| `fecha_captacion` | VARCHAR | 0 | 0 | 0 | Fecha de captación de la propiedad. |
| `precio_pedido_dueno` | VARCHAR | 0 | 0 | 21,224 | Precio solicitado por el propietario, como texto original. |
| `tasacion` | VARCHAR | 28,710 | 0 | 0 | Tasación registrada; verificar formato y moneda. |
| `moneda` | VARCHAR | 0 | 0 | 0 | Código o denominación de moneda original. |
| `tipo_contrato` | VARCHAR | 0 | 0 | 0 | Tipo de contrato de captación. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_captacion` | 2025-06-15 | 2026-07-25 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **moneda:** USD: 476,175
- **tipo_contrato:** no exclusiva: 262,344; exclusiva: 213,831

## crm_inmobiliarias

**Contenido y grano:** Una inmobiliaria registrada en CRM. **Uso:** Padrón principal para asociar publicaciones, reclamos y resúmenes mensuales.

Filas: **2,508**. Copias exactas adicionales: **0**. Clave candidata `id_inmobiliaria`: **2,508** informadas y **2,508** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_inmobiliaria` | VARCHAR | 0 | 0 | 0 | Identificador declarado de inmobiliaria. |
| `razon_social` | VARCHAR | 0 | 0 | 0 | Nombre o razón social de la inmobiliaria. |
| `cuit` | VARCHAR | 0 | 0 | 0 | Identificación tributaria informada. |
| `provincia` | VARCHAR | 0 | 0 | 0 | Provincia registrada para la cuenta. |
| `zona` | VARCHAR | 0 | 0 | 0 | Zona comercial registrada. |
| `plan` | VARCHAR | 0 | 0 | 0 | Plan observado en la exportación; no es historial de cambios. |
| `tarifa_mensual_ars` | BIGINT | 0 | 0 | 0 | Tarifa mensual informada en ARS. |
| `fecha_alta` | VARCHAR | 0 | 0 | 0 | Fecha de alta de la cuenta. |
| `fecha_baja` | VARCHAR | 1,927 | 0 | 0 | Fecha de baja informada; su ausencia depende de la fuente. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_alta` | 2016-01-04 | 2026-07-15 | 0 | 0 |
| `fecha_baja` | 2025-07-01 | 2026-07-30 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `tarifa_mensual_ars` | 95000.0 | 330000.0 | 0 | 0 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **provincia:** Capital Federal: 667; Buenos Aires Costa Atlántica: 442; Bs.As. G.B.A. Zona Norte: 315; Bs.As. G.B.A. Zona Sur: 312; Santa Fe: 256; Bs.As. G.B.A. Zona Oeste: 176; Córdoba: 155; Buenos Aires Interior: 51; Neuquén: 34; Mendoza: 23; Tucumán: 15; Río Negro: 14; Misiones: 10; Entre Ríos: 9; Salta: 8
- **plan:** Básico: 1,344; Profesional: 925; Premium: 239

## crm_operaciones

**Contenido y grano:** Una operación registrada. **Uso:** Resultado comercial posterior; excluir como variable de entrada al publicar.

Filas: **40,739**. Copias exactas adicionales: **0**. Clave candidata `id_operacion`: **40,739** informadas y **40,739** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_operacion` | VARCHAR | 0 | 0 | 0 | Identificador de operación comercial. |
| `id_aviso` | VARCHAR | 0 | 0 | 0 | Referencia al aviso; conservar el sistema de origen. |
| `fecha_cierre` | VARCHAR | 0 | 0 | 0 | Fecha de cierre de la operación. |
| `precio_publicado_usd` | DOUBLE | 0 | 0 | 0 | Precio publicado registrado en USD. |
| `forma_pago` | VARCHAR | 0 | 0 | 0 | Forma de pago de la operación. |
| `banco` | VARCHAR | 34,082 | 0 | 0 | Banco registrado. |
| `comision_pct` | DOUBLE | 0 | 0 | 0 | Porcentaje de comisión informado. |
| `id_reserva` | VARCHAR | 0 | 0 | 0 | Identificador de reserva. |
| `precio_cierre` | VARCHAR | 827 | 0 | 0 | Precio de cierre como texto; ocurre después de publicar. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_cierre` | 2025-10-17 | 2026-07-31 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `precio_publicado_usd` | 1.0 | 5000000.0 | 0 | 0 | 0 | 0 |
| `comision_pct` | 2.0 | 4.0 | 0 | 0 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **forma_pago:** contado: 25,505; mixto: 8,577; crédito hipotecario: 4,699; Crédito: 665; HIPOTECARIO: 657; credito hipotecario: 636
- **banco:** (nulo): 34,082; Hipotecario: 859; Macro: 855; Banco Nación: 838; BBVA: 837; Santander: 833; Banco Ciudad: 831; Banco Provincia: 822; Galicia: 782

## crm_publicaciones

**Contenido y grano:** Una publicación registrada en CRM. **Uso:** Puente principal entre ID del catálogo e inmobiliaria; validar cardinalidad y cobertura.

Filas: **992,192**. Copias exactas adicionales: **0**. Clave candidata `id_aviso`: **992,192** informadas y **992,192** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_aviso` | BIGINT | 0 | 0 | 0 | Referencia al aviso; conservar el sistema de origen. |
| `id_inmobiliaria` | VARCHAR | 29,697 | 0 | 0 | Identificador declarado de inmobiliaria. |
| `fecha_carga` | VARCHAR | 0 | 0 | 0 | Fecha de carga de la publicación en CRM. |
| `cantidad_fotos` | BIGINT | 0 | 0 | 0 | Cantidad de fotos registrada. |
| `apto_credito` | VARCHAR | 397,058 | 0 | 0 | Condición crediticia declarada. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_carga` | 2025-07-01 | 2026-07-27 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `cantidad_fotos` | 0.0 | 40.0 | 0 | 0 | 53,932 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **apto_credito:** NO: 408,389; (nulo): 397,058; SI: 127,217; N: 45,287; S: 14,241

## crm_reservas

**Contenido y grano:** Una reserva registrada. **Uso:** Resultado comercial posterior; excluir de las variables del detector al publicar.

Filas: **46,886**. Copias exactas adicionales: **0**. Clave candidata `id_reserva`: **46,886** informadas y **46,886** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_reserva` | VARCHAR | 0 | 0 | 0 | Identificador de reserva. |
| `id_aviso` | VARCHAR | 0 | 0 | 0 | Referencia al aviso; conservar el sistema de origen. |
| `id_consulta` | VARCHAR | 0 | 0 | 0 | Referencia a consulta, cuya fuente no está descargada. |
| `id_usuario` | VARCHAR | 0 | 0 | 0 | Referencia a usuario; fuente usuarios no descargada. |
| `fecha_reserva` | VARCHAR | 0 | 0 | 0 | Fecha de reserva; evento posterior a la publicación. |
| `monto_sena_usd` | DOUBLE | 0 | 0 | 0 | Seña informada en USD. |
| `estado` | VARCHAR | 0 | 0 | 0 | Estado registrado del evento. |
| `motivo_caida` | VARCHAR | 40,739 | 0 | 0 | Motivo declarado de caída de la reserva. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_reserva` | 2025-10-04 | 2026-07-31 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `monto_sena_usd` | 0.0 | 108800.0 | 0 | 0 | 1,253 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **estado:** concretada: 40,739; caída: 6,147

## crm_visitas

**Contenido y grano:** Una visita registrada. **Uso:** Auditoría o evaluación posterior; excluir del modelo que decide al publicar por fuga temporal.

Filas: **158,164**. Copias exactas adicionales: **0**. Clave candidata `id_visita`: **158,164** informadas y **158,164** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_visita` | VARCHAR | 0 | 0 | 0 | Identificador de visita. |
| `id_consulta` | VARCHAR | 0 | 0 | 0 | Referencia a consulta, cuya fuente no está descargada. |
| `id_aviso` | VARCHAR | 0 | 0 | 0 | Referencia al aviso; conservar el sistema de origen. |
| `id_asesor` | VARCHAR | 0 | 0 | 0 | Identificador de asesor. |
| `fecha_visita` | VARCHAR | 0 | 0 | 0 | Fecha de visita; evento posterior a la publicación. |
| `estado` | VARCHAR | 0 | 0 | 0 | Estado registrado del evento. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_visita` | 2025-10-02 | 2026-07-31 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **estado:** realizada: 125,501; cancelada: 10,578; REALIZADA: 7,021; Realizada: 6,994; ausente: 6,231; Cancelada: 592; CANCELADA: 567; AUSENTE: 350; Ausente: 330

## feed_inmobiliarias

**Contenido y grano:** Un aviso del feed con su archivo mensual. **Uso:** Principal para coincidencias dentro del feed y entre vías de ingreso; verificar si los meses son cohortes o versiones.

Filas: **210,553**. Copias exactas adicionales: **0**. Clave candidata `codigo_feed`: **210,553** informadas y **210,553** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `codigo_feed` | VARCHAR | 0 | 0 | 0 | Identificador del aviso en el feed; su relación con catálogo requiere evidencia. |
| `fecha_publicacion` | TIMESTAMP | 0 | 0 | 0 | Fecha de alta declarada por el feed. |
| `fecha_baja` | DATE | 133,012 | 0 | 0 | Fecha de baja informada; su ausencia depende de la fuente. |
| `operacion` | VARCHAR | 0 | 0 | 0 | Tipo de operación declarado. |
| `tipo` | VARCHAR | 0 | 0 | 0 | Tipo de propiedad declarado. |
| `titulo` | JSON | 0 | 0 | 2 | Título original del aviso. |
| `descripcion` | VARCHAR | 0 | 0 | 0 | Descripción original del aviso. |
| `fotos` | BIGINT | 0 | 0 | 0 | Cantidad de fotos informada; no contiene las imágenes. |
| `precio.valor` | DOUBLE | 8,505 | 0 | 0 | Importe declarado, sin conversión cambiaria. |
| `precio.moneda` | VARCHAR | 8,579 | 0 | 0 | Moneda declarada. |
| `caracteristicas.ambientes` | BIGINT | 121,433 | 0 | 0 | Ambientes declarados. |
| `caracteristicas.dormitorios` | DOUBLE | 144,503 | 0 | 0 | Dormitorios declarados. |
| `caracteristicas.m2_totales` | DOUBLE | 139,702 | 0 | 0 | Superficie total declarada en m². |
| `caracteristicas.m2_cubiertos` | DOUBLE | 139,829 | 0 | 0 | Superficie cubierta declarada en m². |
| `inmobiliaria.id` | VARCHAR | 0 | 0 | 0 | ID declarado de la inmobiliaria del feed. |
| `inmobiliaria.nombre` | VARCHAR | 0 | 0 | 0 | Nombre declarado de la inmobiliaria. |
| `ubicacion.pais` | VARCHAR | 0 | 0 | 0 | País declarado. |
| `ubicacion.provincia` | VARCHAR | 0 | 0 | 0 | Provincia o región comercial declarada. |
| `ubicacion.localidad` | JSON | 0 | 0 | 10,616 | Localidad declarada; no asumir un nivel administrativo uniforme. |
| `ubicacion.coordenadas` | DOUBLE[] | 28,401 | 0 | 0 | Array de coordenadas; contrastar orden, tamaño y valores no finitos. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha_publicacion` | 2025-06-19 | 2026-07-31 | 0 | 0 |
| `fecha_baja` | 2025-07-05 | 2026-07-31 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `precio.valor` | 0.0 | 1630260000.0 | 0 | 0 | 23,400 | 0 |
| `caracteristicas.ambientes` | 1.0 | 40.0 | 0 | 0 | 0 | 0 |
| `caracteristicas.dormitorios` | -2.0 | 250.0 | 0 | 1 | 3,016 | 0 |
| `caracteristicas.m2_totales` | -1.0 | 199274.0 | 0 | 1 | 37 | 0 |
| `caracteristicas.m2_cubiertos` | -3.0 | 24100000.0 | 0 | 4 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **operacion:** Venta: 172,709; Alquiler: 32,994; Alquiler temporal: 4,850
- **tipo:** Otro: 76,875; Departamento: 71,001; Casa: 29,493; Lote: 12,662; PH: 7,731; Local comercial: 5,716; Oficina: 4,181; Cochera: 1,604; Depósito: 1,030; Casa de campo: 260
- **precio.moneda:** USD: 164,238; ARS: 37,735; (nulo): 8,579; PEN: 1
- **ubicacion.pais:** Argentina: 210,374; Uruguay: 174; Estados Unidos: 5
- **ubicacion.provincia:** Buenos Aires Costa Atlántica: 85,633; Capital Federal: 46,922; Córdoba: 20,229; Bs.As. G.B.A. Zona Oeste: 17,819; Santa Fe: 11,583; Bs.As. G.B.A. Zona Sur: 10,171; Bs.As. G.B.A. Zona Norte: 7,771; Buenos Aires Interior: 2,967; Mendoza: 1,648; Misiones: 1,495; Entre Ríos: 1,072; Tucumán: 525; Salta: 485; Río Negro: 452; San Luis: 366

### Archivos mensuales del feed

| Archivo | Filas | Códigos distintos |
|---|---:|---:|
| `feed_2025_06.json` | 43 | 43 |
| `feed_2025_07.json` | 480 | 480 |
| `feed_2025_08.json` | 951 | 951 |
| `feed_2025_09.json` | 1,048 | 1,048 |
| `feed_2025_10.json` | 1,219 | 1,219 |
| `feed_2025_11.json` | 1,293 | 1,293 |
| `feed_2025_12.json` | 1,377 | 1,377 |
| `feed_2026_01.json` | 1,807 | 1,807 |
| `feed_2026_02.json` | 2,219 | 2,219 |
| `feed_2026_03.json` | 3,526 | 3,526 |
| `feed_2026_04.json` | 18,016 | 18,016 |
| `feed_2026_05.json` | 51,998 | 51,998 |
| `feed_2026_06.json` | 62,055 | 62,055 |
| `feed_2026_07.json` | 64,521 | 64,521 |

## historial_publicacion

**Contenido y grano:** Un evento de un aviso. **Uso:** Principal para reconstruir ciclos baja/alta y cambios; usar solo los eventos conocidos al momento de decisión.

Filas: **2,190,475**. Copias exactas adicionales: **0**. Clave candidata `id_evento`: **2,190,475** informadas y **2,190,475** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_evento` | VARCHAR | 0 | 0 | 0 | Identificador del evento de publicación. |
| `id_aviso` | VARCHAR | 0 | 0 | 0 | Referencia al aviso; conservar el sistema de origen. |
| `fecha` | VARCHAR | 0 | 0 | 0 | Fecha de registro del evento o reclamo, según la fuente. |
| `tipo_evento` | VARCHAR | 0 | 0 | 0 | Acción del historial: alta, baja o cambio registrado. |
| `precio_anterior` | VARCHAR | 1,255,343 | 0 | 0 | Importe anterior al evento, en la moneda informada. |
| `precio_nuevo` | VARCHAR | 892,678 | 0 | 0 | Importe posterior al evento, en la moneda informada. |
| `motivo_baja` | VARCHAR | 1,356,330 | 0 | 0 | Motivo registrado; no demuestra por sí solo la intención de republicar. |
| `moneda` | VARCHAR | 0 | 0 | 0 | Código o denominación de moneda original. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha` | 2025-06-19 | 2026-07-31 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `precio_anterior` | 0.0 | 46192000.0 | 0 | 0 | 7,519 | 0 |
| `precio_nuevo` | 0.0 | 51667000.0 | 7,526 | 0 | 159,122 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **tipo_evento:** alta: 1,219,538; baja: 834,145; cambio de precio: 136,792
- **motivo_baja:** (nulo): 1,356,330; retirada por el dueño: 353,725; vendida: 303,163; alquilada: 121,171; baja de la inmobiliaria: 23,645; vencida: 19,847; retirada por la inmobiliaria: 12,594
- **moneda:** USD: 2,190,475

## reclamos

**Contenido y grano:** Un reclamo de soporte. **Uso:** Complementaria para análisis de errores e impacto; no usar como entrada del detector al publicar ni como verdad de infracción.

Filas: **5,285**. Copias exactas adicionales: **0**. Clave candidata `id_reclamo`: **5,285** informadas y **5,285** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `id_reclamo` | VARCHAR | 0 | 0 | 0 | Identificador del reclamo de soporte. |
| `id_inmobiliaria` | VARCHAR | 0 | 0 | 0 | Identificador declarado de inmobiliaria. |
| `fecha` | VARCHAR | 0 | 0 | 0 | Fecha de registro del evento o reclamo, según la fuente. |
| `canal` | VARCHAR | 0 | 0 | 0 | Medio de recepción del reclamo. |
| `categoria` | VARCHAR | 559 | 0 | 0 | Categoría asignada al reclamo. |
| `texto` | VARCHAR | 0 | 0 | 0 | Texto original del reclamo; evidencia posterior, no variable disponible al publicar. |
| `prioridad_asignada` | VARCHAR | 0 | 0 | 0 | Prioridad de Soporte; no es una etiqueta validada de urgencia o infracción. |
| `fecha_resolucion` | VARCHAR | 6 | 0 | 0 | Resolución informada; el vacío no prueba falta de atención. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha` | 2025-04-10 | 2026-07-30 | 0 | 0 |
| `fecha_resolucion` | 2025-04-10 | 2026-07-31 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **canal:** email: 2,149; chat: 1,575; teléfono: 783; formulario: 778
- **categoria:** facturación: 1,127; técnico: 1,018; calidad de consultas: 916; catálogo: 563; (nulo): 559; atención: 556; baja: 422; otros: 124
- **prioridad_asignada:** media: 2,255; alta: 1,552; baja: 1,478

## red_nea / Corrientes

**Contenido y grano:** Una fila de propiedad de una hoja regional. **Uso:** Principal para cobertura NEA; conservar direcciones, contactos y textos, sin inventar coordenadas ni ambientes.

Filas: **1,016**. Copias exactas adicionales: **0**. Clave candidata `Código`: **1,016** informadas y **1,016** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `Código` | VARCHAR | 0 | 0 | 0 | Identificador local del aviso NEA. |
| `Fecha publicación` | VARCHAR | 0 | 0 | 0 | Fecha declarada, con formatos heterogéneos. |
| `Tipo` | VARCHAR | 0 | 0 | 0 | Tipo de propiedad declarado. |
| `Barrio o zona` | VARCHAR | 0 | 0 | 0 | Ubicación textual local. |
| `Dirección` | VARCHAR | 0 | 0 | 0 | Dirección declarada; útil para identificar propiedades sin coordenadas. |
| `Dormitorios` | VARCHAR | 0 | 0 | 0 | Dormitorios declarados; no equivale a ambientes. |
| `Superficie` | VARCHAR | 0 | 0 | 0 | Superficie textual; verificar unidad y separadores. |
| `Precio` | VARCHAR | 0 | 0 | 0 | Importe textual que puede incluir símbolos y moneda. |
| `Moneda` | VARCHAR | 0 | 0 | 0 | Moneda declarada. |
| `Contacto` | VARCHAR | 0 | 0 | 0 | Contacto o inmobiliaria declarada; vinculación con CRM no validada. |
| `Observaciones` | VARCHAR | 350 | 0 | 0 | Texto libre original; útil para atributos y contradicciones. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `Fecha publicación` | 2025-08-01 | 2026-07-26 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **Tipo:** Departamento: 692; Casa: 249; PH: 75
- **Moneda:** ARS: 813; USD: 203

## red_nea / Resistencia

**Contenido y grano:** Una fila de propiedad de una hoja regional. **Uso:** Principal para cobertura NEA; conservar direcciones, contactos y textos, sin inventar coordenadas ni ambientes.

Filas: **1,484**. Copias exactas adicionales: **0**. Clave candidata `Código`: **1,484** informadas y **1,484** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `Código` | VARCHAR | 0 | 0 | 0 | Identificador local del aviso NEA. |
| `Fecha publicación` | VARCHAR | 0 | 0 | 0 | Fecha declarada, con formatos heterogéneos. |
| `Tipo` | VARCHAR | 0 | 0 | 0 | Tipo de propiedad declarado. |
| `Barrio o zona` | VARCHAR | 0 | 0 | 0 | Ubicación textual local. |
| `Dirección` | VARCHAR | 0 | 0 | 0 | Dirección declarada; útil para identificar propiedades sin coordenadas. |
| `Dormitorios` | VARCHAR | 0 | 0 | 0 | Dormitorios declarados; no equivale a ambientes. |
| `Superficie` | VARCHAR | 0 | 0 | 0 | Superficie textual; verificar unidad y separadores. |
| `Precio` | VARCHAR | 0 | 0 | 0 | Importe textual que puede incluir símbolos y moneda. |
| `Moneda` | VARCHAR | 0 | 0 | 0 | Moneda declarada. |
| `Contacto` | VARCHAR | 0 | 0 | 0 | Contacto o inmobiliaria declarada; vinculación con CRM no validada. |
| `Observaciones` | VARCHAR | 528 | 0 | 0 | Texto libre original; útil para atributos y contradicciones. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `Fecha publicación` | 2025-08-01 | 2026-07-26 | 0 | 0 |

### Categorías observadas

Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.

- **Tipo:** Casa: 753; Departamento: 660; PH: 71
- **Moneda:** ARS: 1,194; USD: 290

## tipo_cambio

**Contenido y grano:** Una cotización diaria de venta del dólar oficial. **Uso:** Fuente externa para comparar precios ARS/USD por fecha con ASOF; conservar caché y procedencia, sin tasas ficticias.

Filas: **678**. Copias exactas adicionales: **0**. Clave candidata `fecha`: **678** informadas y **678** distintas.

| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |
|---|---|---:|---:|---:|---|
| `fecha` | DATE | 0 | 0 | 0 | Fecha de registro del evento o reclamo, según la fuente. |
| `tipo_cambio_usd` | DOUBLE | 0 | 0 | 0 | Cotización de venta del dólar oficial, en ARS por USD; serie de ArgentinaDatos, no MEP. |

### Cobertura temporal

Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.

| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |
|---|---|---|---:|---:|
| `fecha` | 2025-01-01 | 2026-11-09 | 0 | 0 |

### Diagnóstico numérico

Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.

| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |
|---|---:|---:|---:|---:|---:|---:|
| `tipo_cambio_usd` | 1052.5 | 1570.0 | 0 | 0 | 0 | 0 |

## Decisiones y trabajo posterior

- **E1:** conservar originales, verificar formatos por fuente, documentar claves y separar corrupción técnica de anomalías de negocio. El Excel tiene título y fila vacía antes de los encabezados (fila 3).
- **E2:** catálogo, feed y NEA son las fuentes de pares; los IDs de aviso identifican registros y no propiedades. Crear una muestra etiquetada y evaluar precisión/recall antes de habilitar unificación automática. Separar grupos de una propiedad entre entrenamiento y prueba.
- **Republicaciones:** reconstruir eventos con el historial y conservar motivos reales. La ventana de 30 días y los umbrales de precio son hipótesis a calibrar, no política oficial ni prueba de intención.
- **E3:** preservar título, descripción, observaciones NEA y texto de reclamos. No eliminar las contradicciones que se busca estudiar. Reclamos sirven para análisis posterior y no como predictor disponible al alta.
- **E4:** Gold puede soportar consultas SQL. La política de publicación debe incorporarse cuando exista el documento oficial; no inventar sanciones ni plazos de descargo.
- **E5:** una cola de revisión necesita evidencia, procedencia y validación humana. La ejecución exitosa de código no certifica exactitud del detector.

## Fuentes anunciadas todavía no descargadas

`consultas/`, `usuarios.csv`, `navegacion/`, `campanias.csv`, `emprendimientos/` y `plan_obras_nea.csv` no forman parte de esta inspección local. Su inclusión o descarte se mantiene en el inventario general; no se presentan conteos copiados de otros equipos como resultados propios.
