# Plan de Ingeniería de Datos · Arquitectura Medallion (V1)

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del catálogo
- **Rama:** `feat/ingeniería-de-datos`
- **Estado:** Planificación formal · Pendiente de confirmación para implementación

---

## 1. Contexto y Diagnóstico del Escenario 9

El área de **Calidad del Catálogo** de Properati tiene la responsabilidad crítica de velar por la veracidad, confiabilidad y transparencia de las publicaciones en el portal. La presencia de avisos duplicados, republicaciones engañosas e inconsistencias internas degrada la confianza del comprador y perjudica a las inmobiliarias que publican de forma legítima.

### 1.1. Los Tres Problemas Centrales

1. **Duplicados (Resolución de Entidades):**
   - *Definición:* Reconocer cuándo múltiples publicaciones representan la **misma unidad inmobiliaria física individual**, incluso si provienen de fuentes distintas, inmobiliarias competidoras, o con ligeras variaciones de precio, descripción y coordenadas.
   - *Restricción clave:* Compartir edificio, calle o coordenadas geográficas es evidencia parcial, no suficiente: dos departamentos en el mismo edificio son unidades físicas independientes y **bajo ningún concepto deben unificarse por error**.
   - *Costo del error:* Un **falso positivo** (unificar dos propiedades distintas) es el error más costoso y destructivo: la inmobiliaria afectada pierde una publicación paga y presenta reclamos legítimos. Un **falso negativo** (dejar avisos duplicados sin unificar) es un error de menor costo relativo que puede manejarse progresivamente.

2. **Republicaciones (Detección de Secuencias Baja → Alta):**
   - *Definición:* Identificar el comportamiento de dar de baja una publicación y volver a subirla al poco tiempo para aparentar novedad y posicionarse artificialmente en los primeros lugares de búsqueda.
   - *Restricción clave:* Distinguir entre un **intento de manipulación** (baja y alta en pocos días con precio idéntico y sin cambios sustanciales) y una **republicación legítima** (rebaja real de precio, corrección de atributos, reactivación tras una reserva caída).
   - *Costo del error:* Sancionar injustamente a una inmobiliaria genera contingencias legales. Cualquier alerta o sanción requiere trazabilidad y evidencia sólida e inobjetable.

3. **Contradicciones (Inconsistencias Atributo vs. Texto):**
   - *Definición:* Detectar inconsistencias internas dentro de un mismo aviso entre los campos estructurados de la ficha técnica y lo expresado en el título o la descripción (p. ej., ficha con 2 ambientes, título con 3 ambientes, o descripción con 4 ambientes; discrepancias de superficie total vs. cubierta).
   - *Restricción clave:* Conservar el texto original íntegro para minería de texto y modelos de NLP posteriores (V3).

---

## 2. Diagnóstico de Fuentes Dispersas (`data/0-raw/`)

Los datos provienen de sistemas históricos y heterogéneos que nunca fueron integrados ni cuentan con un diccionario de datos formal:

| Fuente en `data/0-raw/` | Formato Original | Volumen y Características | Desafíos de Ingeniería |
| --- | --- | --- | --- |
| `catalogo_avisos.csv` | CSV plano | Archivo nacional masivo; esquema clásico de Properati | Gran dispersión de nulos en columnas numéricas (ambientes, superficies) que con frecuencia se redactan en el texto libre. Fechas y formatos a estandarizar. |
| `feed_inmobiliarias/` | Multi-archivo JSON mensual | Archivos emitidos desde abril de 2026 por inmobiliarias grandes | Esquemas heterogéneos y mutables según la inmobiliaria; sin validación previa en origen; riesgo de códigos duplicados o claves locales no globales. |
| `red_nea/` | Planillas Excel (.xlsx multi-hoja) | Carga manual de Resistencia y Corrientes desde agosto de 2025 | Variaciones ortográficas en calles y barrios; encabezados dispares; tipos de datos implícitos de Excel; formatos no tabulares. |
| `historial_publicacion.csv` | CSV plano | Registro de eventos cronológicos (altas, bajas, cambios de precio) | Fundamental para reconstruir la dimensión temporal y las ventanas de republicación; vinculación con los avisos y las inmobiliarias. |
| `crm_properati.sqlite` | SQLite relacional | Base de datos interna (inmobiliarias, publicaciones, captaciones, asesores) | Creció sin claves foráneas estrictas; requiere extracción cuidadosa sin mutar la base original. |
| Fuentes secundarias (`reclamos.csv`, `emprendimientos/`, etc.) | CSV / Directorios | Datos auxiliares de reclamos y proyectos en pozo | Utilidad para contextualizar desambiguación de unidades de obra y medir impacto en reclamos. |

---

## 3. Arquitectura de Datos Medallion Propuesta

Para transformar fuentes dispersas y heterogéneas en modelos analíticos confiables y reproducibles, se adopta una arquitectura Medallion desacoplada en tres capas (`Bronze` → `Silver` → `Gold`):

```mermaid
flowchart TD
    subgraph Raw ["0-raw · Fuentes Originales (Inmutables)"]
        R1["catalogo_avisos.csv"]
        R2["feed_inmobiliarias/ (*.json)"]
        R3["red_nea/ (*.xlsx)"]
        R4["historial_publicacion.csv"]
        R5["crm_properati.sqlite"]
    end

    subgraph Bronze ["1-bronze · Ingesta Cruda con Linaje"]
        B1["bronze_catalogo (Parquet)"]
        B2["bronze_feed (Parquet)"]
        B3["bronze_red_nea (Parquet)"]
        B4["bronze_historial (Parquet)"]
        B5["bronze_crm_* (Parquet)"]
    end

    subgraph Silver ["2-silver · Datos Limpios, Tipados y Conformes"]
        S1["silver_avisos (Unificado Nacional)"]
        S2["silver_historial_eventos"]
        S3["silver_inmobiliarias"]
        SQ["silver_avisos_quarantine (Anomalías)"]
    end

    subgraph Gold ["3-gold · Modelos Analíticos y Casos de Decisión"]
        G1["gold_avisos_unificados"]
        G2["gold_pares_candidatos (Blocking & Similitud p/ V2 ML)"]
        G3["gold_eventos_republicacion (Secuencias Baja-Alta)"]
        G4["gold_flags_contradiccion (Texto vs Ficha p/ V3 NLP)"]
        G5["gold_resumen_inmobiliaria_mes (Reporte Gerencial)"]
        G6["gold_cola_revision_humana (Priorización de Casos)"]
    end

    R1 --> B1
    R2 --> B2
    R3 --> B3
    R4 --> B4
    R5 --> B5

    B1 --> S1
    B2 --> S1
    B3 --> S1
    B4 --> S2
    B5 --> S3
    S1 -.-> SQ

    S1 --> G1
    S1 --> G2
    S1 & S2 --> G3
    S1 --> G4
    G1 & G3 & G4 & S3 --> G5
    G2 & G3 & G4 --> G6
```

---

### 3.1. Capa Bronze (`data/1-bronze/`) · Ingesta Cruda y Linaje

#### Propósito y Principios
- **Inmutabilidad y Fidelidad:** Se captura el contenido de cada fuente tal como se extrae de `0-raw`, sin alterar la semántica original.
- **Formato Estándar:** Persistencia en archivos **Apache Parquet**, lo que garantiza alta compresión, tipado binario rápido y lectura eficiente sin depender de re-parsear CSVs gigantes o JSONs anidados.
- **Idempotencia:** Cada ejecución de ingesta es determinística; registros repetidos generan el mismo identificador de registro.

#### Metadatos Técnicos Obligatorios (Auditoría y Linaje)
Cada fila persistida en Bronze incorporará obligatoriamente los siguientes metadatos:
- `_source_file`: Ruta relativa del archivo fuente de origen (ej. `feed_inmobiliarias/2026-05.json`).
- `_source_system`: Identificador del sistema de ingreso (`'catalogo'`, `'feed'`, `'red_nea'`, `'historial'`, `'crm'`).
- `_ingestion_timestamp`: Marca temporal UTC exacta del momento de ingesta.
- `_batch_id`: Identificador único del lote o ejecución del pipeline.
- `_record_hash`: Hash criptográfico SHA-256 generado sobre el contenido crudo para control de cambios e integridad.

#### Tablas Bronze Proyectadas
1. `bronze_catalogo`: Avisos del catálogo histórico.
2. `bronze_feed`: Avisos mensuales normalizados a formato tabular plano, preservando el campo `raw_payload_json`.
3. `bronze_red_nea`: Extracción de todas las hojas de las planillas de Resistencia y Corrientes, preservando el nombre de hoja y archivo.
4. `bronze_historial`: Registro cronológico íntegro de eventos de publicación y cambios de precio.
5. `bronze_crm_*`: Tablas relacionales de SQLite (`inmobiliarias`, `publicaciones`, `captaciones`) volcadas a Parquet de solo lectura.

---

### 3.2. Capa Silver (`data/2-silver/`) · Normalización, Contratos de Datos y Calidad

#### Propósito y Principios
- **Homogeneización Semántica:** Transformar las distintas representaciones de avisos de las 3 vías de ingreso en un **Esquema Único Nacional de Avisos Inmobiliarios**.
- **Contratos de Datos:** Definición formal de tipos, rangos lógicos y reglas de consistencia de negocio mediante validadores automatizados (Pydantic / Polars).
- **Preservación Bivalente:** Se limpian los textos para búsqueda y matching, pero **se conserva el texto crudo original** (`titulo_original`, `descripcion_original`) indispensable para los análisis lingüísticos de la etapa V3 (NLP).
- **Manejo de Errores (Cuarentena):** Registros con datos imposibles o corruptos no se descartan silenciosamente: se enrutan a una tabla de cuarentena (`silver_avisos_quarantine`) con el motivo exacto del fallo para auditoría y corrección.

#### Esquema Unificado de `silver_avisos`

| Campo | Tipo | Descripción y Reglas de Normalización |
| --- | --- | --- |
| `surrogate_aviso_id` | String / UUID | Clave subrogada única calculada como hash determinístico de `_source_system` + `id_origen`. |
| `id_origen` | String | Identificador tal como figuraba en la fuente original. |
| `fuente_origen` | String (Enum) | Vía de ingreso: `'catalogo'`, `'feed'`, `'red_nea'`. |
| `id_inmobiliaria` | String / Int | Identificador estandarizado de la inmobiliaria (vinculado con CRM/Feed). |
| `tipo_propiedad` | String (Enum) | Vocabulario controlado: `'departamento'`, `'casa'`, `'ph'`, `'terreno_lote'`, `'cochera'`, `'local_comercial'`, `'oficina'`, `'otro'`. |
| `tipo_operacion` | String (Enum) | Vocabulario controlado: `'venta'`, `'alquiler'`, `'alquiler_temporal'`. |
| `precio` | Float64 | Valor numérico limpio del precio publicado. |
| `moneda` | String (Enum) | Moneda estandarizada: `'USD'`, `'ARS'`. |
| `precio_usd_normalizado` | Float64 | Precio convertido a USD de referencia (cuando aplique tasa de cambio fechada) para comparaciones homogéneas. |
| `superficie_total_m2` | Float64 | Superficie total informada (rango válido: 5 a 100.000 m²). |
| `superficie_cubierta_m2` | Float64 | Superficie cubierta (regla de validación: `superficie_cubierta_m2 <= superficie_total_m2`). |
| `ambientes` | Int32 | Cantidad de ambientes informada (rango válido: 1 a 50). |
| `dormitorios` | Int32 | Cantidad de dormitorios informada. |
| `banios` | Int32 | Cantidad de baños informada. |
| `cocheras` | Int32 | Cantidad de cocheras (0 si no posee, o valor numérico positivo). |
| `latitud` | Float64 | Coordenada geográfica validada dentro de la caja de Argentina: [-55.0, -21.0]. |
| `longitud` | Float64 | Coordenada geográfica validada dentro de la caja de Argentina: [-74.0, -53.0]. |
| `provincia_norm` | String | Nombre de provincia normalizado (estándar ISO/INDEC). |
| `localidad_norm` | String | Localidad normalizada. |
| `barrio_norm` | String | Barrio estandarizado según tesauro de equivalencias (especialmente crítico para Resistencia y Corrientes). |
| `direccion_limpia` | String | Calle y altura normalizadas (eliminando abreviaturas erráticas). |
| `titulo_original` | String | Título sin alteraciones. |
| `titulo_limpio` | String | Título sanitizado (sin etiquetas HTML, espacios colapsados, minúsculas). |
| `descripcion_original` | String | Descripción íntegra original sin alteraciones. |
| `descripcion_limpia` | String | Descripción sanitizada para análisis y extracción de atributos. |
| `fecha_alta_aviso` | Date / DateTime | Fecha de creación/publicación del aviso. |
| `fecha_baja_aviso` | Date / DateTime | Fecha de baja registrada (si está inactivo). |
| `es_activo_flag` | Boolean | Indicador de aviso vigente (`True`) o dado de baja (`False`). |

#### Tablas Complementarias Silver
- `silver_historial_eventos`: Eventos normalizados (`surrogate_evento_id`, `surrogate_aviso_id`, `tipo_evento` ['ALTA', 'BAJA', 'CAMBIO_PRECIO'], `fecha_evento`, `precio`, `moneda`).
- `silver_inmobiliarias`: Padrón consolidado de inmobiliarias (`id_inmobiliaria`, `nombre_normalizado`, `plan_crm`, `provincia_base`, `sistema_origen`).
- `silver_avisos_quarantine`: Registros descartados con `quarantine_reason` (ej. coordenadas en el océano, valores negativos de superficie, texto corrupto).

---

### 3.3. Capa Gold (`data/3-gold/`) · Modelos Analíticos y Soporte de Decisiones

La capa Gold organiza la información específicamente estructurada para dar respuesta a los tres problemas del caso 9, alimentar las etapas posteriores del proyecto y contestar las consultas de la gerencia.

#### 1. `gold_avisos_unificados`
- **Granularidad:** 1 fila por aviso normalizado.
- **Propósito:** Catálogo maestro con asignación de grupo provisional de propiedad (`entity_group_id`), procedencia clara y atributos canónicos para consulta y visualización.

#### 2. `gold_pares_candidatos` (Preparación para V2: Machine Learning & Duplicados)
- **Granularidad:** 1 fila por par de avisos (`surrogate_aviso_id_1`, `surrogate_aviso_id_2`).
- **Lógica de Generación (Blocking Inteligente):** Para evitar la explosión combinatoria de $O(N^2)$ sobre cientos de miles de avisos, se aplica una técnica de particionamiento estricto:
  - Mismo tipo de operación (`venta` con `venta`, `alquiler` con `alquiler`).
  - Mismo tipo de propiedad (`departamento` con `departamento`, etc.).
  - Mismo bloque geoespacial (radio de cercanía < 300 metros o misma localidad/barrio).
  - Tolerancia de superficie total (± 20%).
- **Features Precalculadas:**
  - `distancia_metros`: Distancia geodésica exacta entre coordenadas.
  - `ratio_precio`: Cociente entre el menor y mayor precio.
  - `diferencia_ambientes`: Diferencia absoluta de ambientes.
  - `diferencia_superficie_m2`: Diferencia absoluta de m².
  - `similitud_titulo_jaccard`: Similitud léxica superficial en títulos.
  - `mismo_edificio_flag`: Coincidencia en calle y altura aproximada.
- **Zonas de Decisión:**
  - `auto_unificar`: Score de similitud extremadamente alto y evidencia inequívoca (solo prototipo futuro).
  - `revision_humana`: Casos dudosos para la cola de calidad (foco de V1/V2).
  - `descarte`: Pares con discrepancias que impiden considerarlos la misma unidad física.

#### 3. `gold_eventos_republicacion` (Preparación para Detección de Republicaciones)
- **Granularidad:** 1 fila por secuencia detectada de `BAJA` seguida de `ALTA`.
- **Lógica:**
  - Mismo `id_inmobiliaria` y misma unidad física / aviso coincidente.
  - Ventana temporal móvil: tiempo transcurrido entre la fecha de baja y la nueva fecha de alta ($\le 30$ días y $\le 60$ días).
- **Métricas y Evidencia:**
  - `dias_entre_baja_y_alta`: Cantidad de días de inactividad.
  - `diferencia_precio_pct`: Variación porcentual de precio.
  - `categoria_sospecha`:
    - `'sospechosa_novedad_artificial'`: Re-alta en $\le 30$ días con variación de precio $< 1\%$ y descripción idéntica.
    - `'modificacion_legitima'`: Re-alta con rebaja de precio significativa ($> 5\%$) o cambio de condiciones.

#### 4. `gold_flags_contradiccion` (Preparación para V3: NLP y Validación Textual)
- **Granularidad:** 1 fila por contradicción detectada en un aviso.
- **Lógica:**
  - Cruce de campos estructurados de la ficha técnica contra patrones textuales regulares extraídos del `titulo_limpio` y `descripcion_limpia`.
- **Campos:**
  - `surrogate_aviso_id`, `atributo_afectado` (`'ambientes'`, `'superficie'`, `'precio'`).
  - `valor_estructurado`: Valor en la columna formal.
  - `valor_en_texto`: Valor numérico extraído del texto.
  - `fragmento_evidencia`: Fragmento de texto (± 40 caracteres alrededor del valor) para justificación ante el usuario.
  - `severidad`: `'alta'` (ej. ficha dice 2 ambientes, texto dice 4), `'media'` (ambientes vs dormitorios), `'baja'`.

#### 5. `gold_resumen_inmobiliaria_mes` (Respuesta a la Gerencia)
- **Granularidad:** 1 fila por `id_inmobiliaria` y `mes_anio`.
- **Propósito:** Responder inmediatamente a la pregunta 1 de la gerencia: *«¿Qué inmobiliarias republicaron más de cinco avisos este mes?»*.
- **Métricas:**
  - `total_avisos_activos`
  - `total_altas_mes`
  - `total_bajas_mes`
  - `republicaciones_sospechosas_mes`
  - `avisos_en_duplicados_mes`
  - `avisos_con_contradicciones_mes`
  - `flag_alerta_republicacion`: Booleano en `True` si `republicaciones_sospechosas_mes > 5`.

#### 6. `gold_cola_revision_humana`
- **Granularidad:** 1 fila por caso asignado al equipo de Calidad del Catálogo.
- **Propósito:** Tablero de trabajo para el equipo humano, priorizando los casos según el riesgo y el costo del error, acompañados de su procedencia, evidencia e incertidumbre.

---

## 4. Estructura de Código Modular (`src/`) y Notebooks (`notebooks/`)

Para mantener el proyecto desacoplado, testeable y profesional, organizaremos el código en módulos reutilizables dentro de `src/`, manteniendo los notebooks exclusivamente para orquestación, validación interactiva y visualización.

### 4.1. Estructura Modular en `src/`

```text
src/
├── __init__.py
├── README.md
├── io/                             # Lectores especializados por fuente
│   ├── __init__.py
│   ├── catalog_reader.py           # Lectura eficiente en chunks de catalogo_avisos.csv
│   ├── feed_reader.py              # Parser y aplanador de feed_inmobiliarias/*.json
│   ├── nea_reader.py               # Lector multi-hoja de red_nea/*.xlsx
│   ├── crm_reader.py               # Conector SQLite de solo lectura para crm_properati.sqlite
│   └── events_reader.py            # Parser y ordenamiento de historial_publicacion.csv
├── bronze/                         # Ingesta cruda y estandarización a Parquet
│   ├── __init__.py
│   └── ingest_manager.py           # Cálculo de hashes SHA-256, metadatos y volcado Parquet
├── silver/                         # Limpieza, conformación y validación
│   ├── __init__.py
│   ├── contracts.py                # Contratos de datos (esquemas y tipos tipados)
│   ├── quality.py                  # Reglas de validación y enrutamiento a cuarentena
│   └── normalizers/                # Normalizadores de dominio
│       ├── __init__.py
│       ├── geo.py                  # Normalización de coordenadas, provincias, localidades y barrios
│       ├── taxonomy.py             # Estandarización de tipo de propiedad y operación
│       ├── numeric.py              # Conversión y limpieza de precios, monedas y superficies
│       └── text.py                 # Sanitización HTML y normalización de textos
├── gold/                           # Modelado analítico y reglas de negocio
│   ├── __init__.py
│   ├── blocking.py                 # Generación eficiente de pares candidatos (duplicados)
│   ├── republication.py            # Detección de secuencias baja-alta y ventanas temporales
│   ├── contradictions.py           # Motor de contraste ficha vs. regex textual
│   └── aggregations.py             # Resúmenes mensuales y métricas por inmobiliaria
└── utils/                          # Utilidades transversales
    ├── __init__.py
    ├── paths.py                    # Gestión de paths absolutos y relativos
    └── logger.py                   # Logger estructurado de auditoría de ejecución
```

### 4.2. Secuencia de Notebooks en `notebooks/`

Los notebooks seguirán una secuencia numerada, autoportante y reproducible desde un entorno limpio:

1. `notebooks/01_ingesta_bronze.ipynb`:
   - Lee las fuentes desde `data/0-raw/`.
   - Verifica formatos, encodings y cantidades de registros.
   - Aplica linaje (`_source_file`, `_source_system`, `_ingestion_timestamp`, `_record_hash`).
   - Persiste en `data/1-bronze/` en formato Parquet y valida tamaños/tiempos de lectura.

2. `notebooks/02_normalizacion_silver.ipynb`:
   - Carga las tablas Bronze.
   - Aplica las reglas de limpieza, normalización léxica y estandarización geográfica y de dominio.
   - Ejecuta los contratos de datos y genera el reporte de calidad.
   - Separa anomalías a `silver_avisos_quarantine` y exporta `data/2-silver/silver_avisos.parquet`.

3. `notebooks/03_modelado_gold.ipynb`:
   - Genera `gold_avisos_unificados`.
   - Aplica el algoritmo de *blocking* geoespacial y tipológico para construir `gold_pares_candidatos`.
   - Reconstruye secuencias cronológicas para `gold_eventos_republicacion`.
   - Ejecuta reglas de inconsistencia para `gold_flags_contradiccion`.
   - Agrega el resumen mensual en `gold_resumen_inmobiliaria_mes`.

4. `notebooks/04_calidad_y_respuestas_gerenciales.ipynb`:
   - Validación integral del pipeline.
   - Demostración de respuesta directa a las 5 preguntas gerenciales de `ficha.md`.
   - Evaluación de cobertura nacional y reporte de balance entre fuentes (Catálogo vs. Feed vs. NEA).

---

## 5. Respuestas a las 5 Preguntas de la Gerencia mediante la Capa Gold

El diseño de ingeniería de datos garantiza que las 5 preguntas planteadas por la gerencia en la [Ficha](ficha.md) tengan un origen de datos directo y trazable:

| Pregunta Gerencial | Tabla / Vista en Capa Gold | Consulta o Lógica de Resolución |
| --- | --- | --- |
| **1. ¿Qué inmobiliarias republicaron más de cinco avisos este mes?** | `gold_resumen_inmobiliaria_mes` | Filtro: `WHERE mes_anio = '2026-07' AND republicaciones_sospechosas_mes > 5`. Retorna identificador, nombre de la inmobiliaria, plan y conteo exacto de republicaciones. |
| **2. ¿Cuántos avisos activos son la misma propiedad publicada más de una vez, y de qué fuente vienen?** | `gold_avisos_unificados` cruzado con `gold_pares_candidatos` | Conteo de avisos activos (`es_activo_flag = True`) agrupados por `entity_group_id` con cardinalidad $> 1$, desglosando por `fuente_origen` (`catalogo`, `feed`, `red_nea`). |
| **3. ¿Qué avisos tienen cantidades de ambientes o superficies contradictorias entre el título, la ficha y la descripción?** | `gold_flags_contradiccion` | Listado de avisos con `severidad IN ('alta', 'media')`, mostrando el campo formal, el valor detectado en el texto y el fragmento de evidencia textual. |
| **4. ¿Qué avisos de esta semana necesitan que los revise una persona?** | `gold_cola_revision_humana` | Filtro por fecha de ingreso dentro de los últimos 7 días y estado de decisión `'revision_humana'`, ordenado por score de sospecha descendente. |
| **5. ¿Qué dice la política de publicación sobre las sanciones y el derecho a descargo para una inmobiliaria que republica?** | Preparada para V4/V5 (RAG) | Estructura de auditoría y evidencia en `gold_eventos_republicacion` y `gold_resumen_inmobiliaria_mes`, lista para integrarse con la base de conocimiento de normativas internas. |

---

## 6. Fases de Ejecución Propuestas (Plan Paso a Paso)

La implementación se llevará a cabo en fases secuenciales, **únicamente tras la aprobación explícita de este plan**:

```mermaid
flowchart LR
    Fase1["Fase 1: Preparación y Entorno"] --> Fase2["Fase 2: Conectores y Capa Bronze"]
    Fase2 --> Fase3["Fase 3: Normalización y Capa Silver"]
    Fase3 --> Fase4["Fase 4: Modelos Analíticos en Capa Gold"]
    Fase4 --> Fase5["Fase 5: Verificación y Reportes"]
```

1. **Fase 1 · Entorno, Estructura de Directorios y Dependencias:**
   - Creación de la estructura de paquetes en `src/` (`io/`, `bronze/`, `silver/`, `gold/`, `utils/`).
   - Configuración de dependencias clave (`polars`, `duckdb`, `pyarrow`, `pydantic`, `openpyxl`).

2. **Fase 2 · Lectores de Fuentes y Pipeline a Bronze:**
   - Implementación de lectores desacoplados en `src/io/`.
   - Ingesta de `0-raw` hacia `1-bronze/` en formato Parquet con inyección de metadatos de linaje.
   - Creación y prueba de `notebooks/01_ingesta_bronze.ipynb`.

3. **Fase 3 · Normalización, Contratos de Calidad y Cuarentena en Silver:**
   - Implementación de normalizadores geográficos, taxonómicos y numéricos en `src/silver/normalizers/`.
   - Definición de contratos de datos y reglas de calidad en `src/silver/contracts.py` y `quality.py`.
   - Generación de `data/2-silver/silver_avisos.parquet` y tabla de cuarentena.
   - Creación y prueba de `notebooks/02_normalizacion_silver.ipynb`.

4. **Fase 4 · Modelado de Solución y Capa Gold:**
   - Algoritmo de *blocking* para generación de pares candidatos a duplicados en `src/gold/blocking.py`.
   - Reconstrucción de secuencias de republicación baja-alta en `src/gold/republication.py`.
   - Extracción de inconsistencias textuales preliminares en `src/gold/contradictions.py`.
   - Construcción de `gold_resumen_inmobiliaria_mes.parquet`.
   - Creación y prueba de `notebooks/03_modelado_gold.ipynb`.

5. **Fase 5 · Validación Integral y Respuestas Gerenciales:**
   - Ejecución de `notebooks/04_calidad_y_respuestas_gerenciales.ipynb`.
   - Verificación de métricas de cobertura nacional (Catálogo + Feed + NEA).
   - Generación de informe de cierre de la etapa V1.

---

> [!IMPORTANT]
> **Compromiso de No Modificación:**
> En estricto cumplimiento de la consigna recibida, **no se ha implementado código ejecutable ni modificado archivos de datos** en el repositorio. Toda la ingeniería de datos permanece en estado de diseño y planificación en la rama `feat/ingeniería-de-datos`, a la espera de la confirmación y feedback del usuario.
