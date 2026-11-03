# Plan de Transformación y Normalización · Capa Silver (V1)

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del catálogo
- **Rama de Trabajo:** `feat/capa-silver`
- **Estado:** Planificación formal · Pendiente de confirmación para implementación

---

## 1. Objetivo y Rol de la Capa Silver

La capa **Silver** (Limpio y Conformado) transforma las tablas crudas y aisladas de la capa Bronze (`data/1-bronze/`) en un **modelo de datos integrado, consistente, tipado y verificado**, aplicable a todo el país.

```mermaid
flowchart TD
    subgraph Bronze ["data/1-bronze/ (Tablas Crudas con Linaje)"]
        B1["bronze_catalogo_avisos (992k filas)"]
        B2["bronze_feed_inmobiliarias (210k filas)"]
        B3["bronze_red_nea (2.5k filas)"]
        B4["bronze_historial_publicacion (2.19M filas)"]
        B5["bronze_crm_* (inmobiliarias, publicaciones, captaciones)"]
    end

    subgraph Normalizers ["Motores de Transformación y Calidad"]
        N1["Normalizador Geográfico (Corrección Lat/Lon Invertidas)"]
        N2["Normalizador de Fechas (ISO, Español, Timestamps)"]
        N3["Normalizador Numérico (Precios, Monedas, m², Ambientes)"]
        N4["Normalizador Taxonómico y Textual (Vocabulario Controlado)"]
        QC["Controles de Calidad y Reglas de Cuarentena"]
    end

    subgraph Silver ["data/2-silver/ (Apache Parquet Conformado)"]
        S1["silver_avisos.parquet (Modelo Unificado Nacional)"]
        S2["silver_historial_eventos.parquet (Eventos Estandarizados)"]
        S3["silver_inmobiliarias.parquet (Padrón Consolidado)"]
        S4["silver_captaciones.parquet (Tasaciones y Contratos)"]
        SQ["silver_avisos_quarantine.parquet (Registros con Desvíos Críticos)"]
        QR["silver_quality_report.json (Métricas de Calidad)"]
    end

    B1 & B2 & B3 --> N1 & N2 & N3 & N4
    B5 --> N4
    B4 --> N2 & N3
    N1 & N2 & N3 & N4 --> QC
    QC --> S1 & S2 & S3 & S4
    QC -.-> SQ
    QC --> QR
```

### 1.1. Principios Rectores
1. **Unificación Semántica:** Integrar las tres vías de entrada de avisos (`catalogo_avisos`, `feed_inmobiliarias` y `red_nea`) en un único esquema canónico nacional (`silver_avisos`), conservando la procedencia y el identificador original de cada registro.
2. **Cruce de Llaves (Key Crossing):** Vincular los avisos del catálogo y del feed con los identificadores de inmobiliarias del CRM (`id_inmobiliaria`), los atributos complementarios de carga (`crm_publicaciones`), y las tasaciones de origen (`crm_captaciones`).
3. **Preservación Bivalente de Textos:** Se generan textos limpios y sanitizados (`titulo_limpio`, `descripcion_limpia`) para búsquedas y normalización léxica, pero **se preserva el texto crudo original intacto** (`titulo_original`, `descripcion_original`) indispensable para los modelos de NLP de la etapa V3.
4. **Controles de Calidad y Cuarentena:** Ningún dato anómalo se descarta en silencio ni se fuerzan imputaciones destructivas. Los registros con anomalías críticas insalvables se enrutan a una tabla de cuarentena (`silver_avisos_quarantine`) con el motivo del fallo (`quarantine_reason`) para permitir auditoría.

---

## 2. Diagnóstico Técnico de Fuentes Bronze y Estrategia de Limpieza

A partir de la inspección directa de los archivos generados en Bronze, se identificaron los siguientes desafíos específicos:

### 2.1. Hallazgo Crítico en Coordenadas (`catalogo_avisos`)
- **Problema Observado:** En el catálogo histórico, las columnas `lat` y `lon` se encuentran invertidas en el origen.
  - La columna `lat` contiene valores cercanos a `-58.44` (correspondientes a la **Longitud** en Argentina).
  - La columna `lon` contiene valores cercanos a `-34.57` (correspondientes a la **Latitud** en Argentina).
  - El rango global en Argentina es: Latitud $[-55.0, -21.0]$ y Longitud $[-73.0, -53.0]$.
- **Estrategia en Silver:**
  - Si `lat < -50` y `lon > -40`, se invierten automáticamente para asignar:
    $$\text{latitud\_real} = \text{lon}, \quad \text{longitud\_real} = \text{lat}$$
  - Si las coordenadas resultantes quedan fuera del bounding box de Argentina o son $(0,0)$, se nulifican (`NULL`) y se marca el registro con `coordenadas_invalidas_flag = True`.

### 2.2. Estandarización de `red_nea` (Planillas Excel con Encabezados Desplazados)
- **Problema Observado:** Las hojas `Resistencia` y `Corrientes` de `avisos_red_nea.xlsx` poseen un encabezado decorativo en la fila 0; los nombres reales de las columnas residen en la fila 1 (`Código`, `Fecha publicación`, `Tipo`, `Barrio o zona`, `Dirección`, `Dormitorios`, `Superficie`, `Precio`, `Moneda`, `Contacto`, `Observaciones`).
  - La columna `Superficie` contiene cadenas de texto como `"134 mts"` o `"53 mts"`.
  - La columna `Precio` mezcla montos y monedas con separadores de miles: `"$ 249.600.000"`, `"USD 80.000"`.
- **Estrategia en Silver:**
  - Promover los nombres reales de columna ignorando la fila decorativa.
  - Limpiar la superficie extrayendo el componente numérico a `DOUBLE`.
  - Descomponer el precio extrayendo el monto a `DOUBLE` y la moneda a un enum (`ARS`, `USD`).
  - Mapear el `Contacto` con la inmobiliaria de la red.

### 2.3. Estructuras Semi-Estructuradas en `feed_inmobiliarias`
- **Problema Observado:** El feed contiene columnas anidadas en structs:
  - `ubicacion`: `STRUCT(pais, provincia, localidad, coordenadas: DOUBLE[])` donde `coordenadas[0]` es Latitud y `coordenadas[1]` es Longitud.
  - `caracteristicas`: `STRUCT(ambientes, dormitorios, m2_totales, m2_cubiertos)`.
  - `precio`: `STRUCT(valor, moneda)`.
  - `inmobiliaria`: `STRUCT(id, nombre)`.
- **Estrategia en Silver:**
  - Aplanar los campos anidados hacia columnas de primer nivel homogéneas en `silver_avisos`.
  - Desempaquetar `coordenadas[0]` a `latitud` y `coordenadas[1]` a `longitud`.

### 2.4. Heterogeneidad en Fechas y Formatos Temporales
- **Problema Observado:**
  - Catálogo: Formato `YYYY-MM-DD` con valores centinela `end_date = '9999-12-31'` que representan publicaciones activas.
  - Historial: Cadenas en español (`19-jun-2025`, `02-jul-2026`).
  - CRM: Cadenas `YYYY-MM-DD HH:MM` y fechas en formato `DD/MM/YYYY`.
- **Estrategia en Silver:**
  - Convertir todas las fechas a tipo `DATE` estándar ISO (`YYYY-MM-DD`).
  - Traducir meses abreviados en español del historial (`ene`, `feb`, ..., `dic`) a formato numérico estándar.
  - Convertir `end_date = '9999-12-31'` en `fecha_baja = NULL` y fijar `es_activo = True`.

---

## 3. Modelo de Datos Canónico de la Capa Silver

### 3.1. Tabla Principal: `silver_avisos`
Es la tabla troncal que consolida todas las publicaciones de la Argentina integrando Catálogo, Feed y Red NEA.

| Campo | Tipo | Origen / Regla de Normalización |
| --- | --- | --- |
| `surrogate_aviso_id` | VARCHAR (PK) | Hash determinístico: `sha256(fuente_origen \|\| ':' \|\| id_origen)`. |
| `id_origen` | VARCHAR | Identificador propio en la fuente de origen (`id` catálogo, `codigo_feed`, `código` NEA). |
| `fuente_origen` | VARCHAR | Enum: `'catalogo'`, `'feed'`, `'red_nea'`. |
| `id_inmobiliaria` | VARCHAR (FK) | Normalizado hacia el CRM (`INM-XXXXX`) vía cruce con `crm_publicaciones` o struct de feed. |
| `nombre_inmobiliaria` | VARCHAR | Razón social o nombre comercial provisto. |
| `tipo_propiedad` | VARCHAR | Vocabulario estandarizado: `'departamento'`, `'casa'`, `'ph'`, `'terreno_lote'`, `'cochera'`, `'local_comercial'`, `'oficina'`, `'otro'`. |
| `tipo_operacion` | VARCHAR | Vocabulario estandarizado: `'venta'`, `'alquiler'`, `'alquiler_temporal'`. |
| `precio` | DOUBLE | Valor numérico limpio del precio. |
| `moneda` | VARCHAR | Enum estandarizado: `'USD'`, `'ARS'`. |
| `precio_usd_normalizado` | DOUBLE | Estimación a USD para comparaciones homogéneas (usando tipo de cambio oficial de referencia en fecha de publicación). |
| `superficie_total_m2` | DOUBLE | Superficie total limpia en metros cuadrados (rango válido: $5$ a $50.000$). |
| `superficie_cubierta_m2` | DOUBLE | Superficie cubierta limpia ($0 \le \text{cubierta} \le \text{total}$). |
| `ambientes` | INTEGER | Cantidad de ambientes informada (rango válido: $1$ a $50$). |
| `dormitorios` | INTEGER | Cantidad de dormitorios informada. |
| `banios` | INTEGER | Cantidad de baños informada. |
| `latitud` | DOUBLE | Latitud real en Argentina $[-55.0, -21.0]$. Invertida y corregida si venía permutada. |
| `longitud` | DOUBLE | Longitud real en Argentina $[-73.0, -53.0]$. Invertida y corregida si venía permutada. |
| `pais` | VARCHAR | Normalizado: `'Argentina'`. |
| `provincia_norm` | VARCHAR | Provincia normalizada según catálogo INDEC / ISO 3166-2:AR. |
| `localidad_norm` | VARCHAR | Localidad o partido/departamento normalizado. |
| `barrio_norm` | VARCHAR | Barrio estandarizado según tesauro de equivalencias (especialmente para Resistencia y Corrientes). |
| `direccion_limpia` | VARCHAR | Dirección física sin abreviaturas anómalas. |
| `titulo_original` | VARCHAR | Título original preservado sin alteraciones (para V3 NLP). |
| `titulo_limpio` | VARCHAR | Título sanitizado (minúsculas, sin HTML, espacios colapsados). |
| `descripcion_original` | VARCHAR | Descripción original completa preservada sin alteraciones. |
| `descripcion_limpia` | VARCHAR | Descripción sanitizada para minería de texto y detección de inconsistencias. |
| `fecha_alta` | DATE | Fecha de inicio de publicación. |
| `fecha_baja` | DATE | Fecha de baja registrada (NULL si sigue activo). |
| `es_activo` | BOOLEAN | `True` si el aviso está vigente al corte del dataset. |
| `cantidad_fotos` | INTEGER | Cantidad de fotografías asociadas (enriquecido desde CRM o Feed). |
| `apto_credito` | BOOLEAN | Flag de apto crédito hipotecario (enriquecido desde CRM cuando esté disponible). |

---

### 3.2. Tabla de Eventos: `silver_historial_eventos`
Consolida la cronología de eventos de publicación a nivel nacional.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `id_evento` | VARCHAR (PK) | Identificador de evento del historial (`EVXXXXXXXX`). |
| `surrogate_aviso_id` | VARCHAR (FK) | Enlace relacional hacia `silver_avisos`. |
| `id_aviso_origen` | VARCHAR | Clave cruda de referencia al aviso. |
| `fecha_evento` | DATE | Fecha normalizada en la que ocurrió el evento. |
| `tipo_evento` | VARCHAR | Enum: `'alta'`, `'baja'`, `'modificacion_precio'`, `'reactivacion'`. |
| `precio_anterior` | DOUBLE | Precio previo limpio. |
| `precio_nuevo` | DOUBLE | Nuevo precio limpio. |
| `moneda` | VARCHAR | Moneda estandarizada (`USD`, `ARS`). |
| `motivo_baja` | VARCHAR | Motivo informado de la baja (ej. venta concretada, vencimiento, retiro voluntario). |

---

### 3.3. Tabla de Padrón: `silver_inmobiliarias`
Padrón maestro de inmobiliarias clientes de Properati.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `id_inmobiliaria` | VARCHAR (PK) | Identificador unificado (`INM-XXXXX`). |
| `razon_social` | VARCHAR | Razón social normalizada. |
| `cuit` | VARCHAR | CUIT validado en formato `XX-XXXXXXXX-X`. |
| `provincia` | VARCHAR | Provincia base de la inmobiliaria. |
| `zona` | VARCHAR | Zona o partido de cobertura. |
| `plan` | VARCHAR | Plan contratado: `'Basico'`, `'Profesional'`, `'Premium'`. |
| `tarifa_mensual_ars` | DOUBLE | Tarifa mensual en pesos según plan. |
| `fecha_alta` | DATE | Fecha de alta de la inmobiliaria en el portal/CRM. |
| `fecha_baja` | DATE | Fecha de cancelación (si dejó de operar). |
| `origen_sistema` | VARCHAR | Sistema de proveniencia (`'CRM'`, `'Feed'`, `'NEA'`). |

---

### 3.4. Tabla Complementaria: `silver_captaciones`
Registro de captaciones y tasaciones provenientes de `crm_properati.sqlite`.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `id_captacion` | VARCHAR (PK) | Identificador de captación (`CAP-XXXXXXX`). |
| `surrogate_aviso_id` | VARCHAR (FK) | Vínculo con el aviso publicado en `silver_avisos`. |
| `id_inmobiliaria` | VARCHAR (FK) | Inmobiliaria que realizó la captación. |
| `fecha_captacion` | DATE | Fecha de captación normalizada. |
| `precio_pedido_dueno` | DOUBLE | Precio pretendido por el propietario. |
| `tasacion` | DOUBLE | Tasación técnica profesional de la inmobiliaria. |
| `moneda` | VARCHAR | Moneda (`USD`, `ARS`). |
| `tipo_contrato` | VARCHAR | `'exclusiva'`, `'no_exclusiva'`. |

---

### 3.5. Tabla de Cuarentena: `silver_avisos_quarantine`
Almacena registros con fallas críticas irrecuperables para no contaminar el modelo de análisis ni perder trazabilidad.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `surrogate_aviso_id` | VARCHAR | Clave subrogada del registro rechazado. |
| `fuente_origen` | VARCHAR | Fuente de origen. |
| `id_origen` | VARCHAR | Identificador de origen. |
| `raw_record_json` | VARCHAR | Contenido crudo de la tupla completa en formato JSON. |
| `quarantine_reason` | VARCHAR | Motivo del rechazo (ej. `PRECIO_NEGATIVO`, `FECHA_CORRUPTA`, `COORDENADAS_IMPOSIBLES`). |
| `quarantine_timestamp` | TIMESTAMP | Marca temporal de la validación. |

---

## 4. Cruce de Llaves entre Sistemas (Entity & Relational Linking)

```mermaid
erDiagram
    SILVER_INMOBILIARIAS ||--o{ SILVER_AVISOS : "publica"
    SILVER_INMOBILIARIAS ||--o{ SILVER_CAPTACIONES : "capta"
    SILVER_AVISOS ||--o{ SILVER_HISTORIAL_EVENTOS : "registra eventos"
    SILVER_AVISOS ||--o| SILVER_CAPTACIONES : "respalda con"

    SILVER_AVISOS {
        string surrogate_aviso_id PK
        string id_origen
        string fuente_origen
        string id_inmobiliaria FK
        string tipo_propiedad
        string tipo_operacion
        double precio
        string moneda
        double superficie_total_m2
        int ambientes
        double latitud
        double longitud
        date fecha_alta
        boolean es_activo
    }

    SILVER_INMOBILIARIAS {
        string id_inmobiliaria PK
        string razon_social
        string cuit
        string plan
        string provincia
    }

    SILVER_HISTORIAL_EVENTOS {
        string id_evento PK
        string surrogate_aviso_id FK
        date fecha_evento
        string tipo_evento
        double precio_nuevo
    }

    SILVER_CAPTACIONES {
        string id_captacion PK
        string surrogate_aviso_id FK
        string id_inmobiliaria FK
        double tasacion
        double precio_pedido_dueno
    }
```

### Reglas de Unión:
1. **Catálogo $\leftrightarrow$ CRM:**
   - `catalogo_avisos.id` $\leftrightarrow$ `crm_publicaciones.id_aviso` ($1:1$ exacto verificado sobre 992.192 registros).
   - Permite vincular cada aviso del catálogo histórico con su `id_inmobiliaria`, `fecha_carga`, `cantidad_fotos` y `apto_credito`.
2. **Feed $\leftrightarrow$ CRM:**
   - `feed_inmobiliarias.inmobiliaria.id` $\leftrightarrow$ `crm_inmobiliarias.id_inmobiliaria`.
3. **Historial $\leftrightarrow$ Avisos:**
   - `historial_publicacion.id_aviso` cruza con `catalogo_avisos.id` (para avisos numéricos) y con `feed_inmobiliarias.codigo_feed` (para avisos `FD-XXXXXXX`).
4. **Captaciones $\leftrightarrow$ Avisos:**
   - `crm_captaciones.id_aviso` $\leftrightarrow$ `catalogo_avisos.id` (476.175 captaciones asociadas a avisos publicados).

---

## 5. Controles Automáticos de Calidad (Data Quality Rules)

Se implementará una suite de validación automatizada mediante expresiones optimizadas en DuckDB y Python:

| Regla de Calidad | Condición Esperada | Acción en Fallo |
| --- | --- | --- |
| **Unicidad de Claves** | `surrogate_aviso_id` único sin duplicados | Falla crítica de pipeline |
| **Validez de Coordenadas** | Latitud $\in [-55.0, -21.0]$ y Longitud $\in [-73.0, -53.0]$ | Inversión si están permutadas; si quedan fuera, se asigna `NULL` |
| **Lógica de Superficie** | $\text{superficie\_cubierta} \le \text{superficie\_total}$ | Flag `superficie_inconsistente = True` |
| **Límites Físicos de Superficie** | $5 \le \text{superficie\_total} \le 50.000$ | Flag `outlier_superficie = True` |
| **Límites de Ambientes** | $1 \le \text{ambientes} \le 50$ | Flag `outlier_ambientes = True` |
| **Positividad de Precios** | $\text{precio} > 0$ | Desvío a `silver_avisos_quarantine` (`PRECIO_INVALIDO`) |
| **Consistencia Temporal** | $\text{fecha\_alta} \le 2026-07-31$ y $\text{fecha\_baja} \ge \text{fecha\_alta}$ | Desvío a `silver_avisos_quarantine` (`FECHA_INCONSISTENTE`) |
| **Vocabulario Controlado** | `tipo_propiedad` y `tipo_operacion` en dominios definidos | Asignación a `'otro'` / log de advertencia |

---

## 6. Diseño Modular en `src/silver/` y Flujo de Notebooks

### 6.1. Módulos Proyectados en `src/silver/`

```text
src/silver/
├── __init__.py
├── contracts.py           # Esquemas formales y tipos de las tablas Silver
├── quality.py             # Reglas de validación, filtros de cuarentena y reporte de calidad
├── normalizers/
│   ├── __init__.py
│   ├── geo.py             # Detección y corrección de lat/lon invertidas, armonización de barrios/provincias
│   ├── dates.py           # Parser universal de fechas (ISO, español '19-jun-2025', DD/MM/YYYY)
│   ├── numeric.py         # Limpieza de precios, monedas ('$ 249.600.000' -> 249600000 ARS) y superficies
│   ├── taxonomy.py        # Mapeo a vocabularios controlados de tipos de propiedad y operaciones
│   └── text.py            # Sanitización de HTML, normalización de espacios y preservación de original
└── transform_manager.py   # Orquestador integral de transformación Bronze -> Silver
```

### 6.2. Notebook de Ejecución (`notebooks/02_normalizacion_silver.ipynb`)
El notebook contendrá un flujo ordenado en 6 etapas:
1. **Carga de Tablas Bronze:** Lectura columnar vectorizada con DuckDB desde `data/1-bronze/`.
2. **Aplicación de Normalizadores:** Limpieza geográfica, temporal, numérica y taxonómica.
3. **Cruce Relacional de Llaves:** Enlace de avisos con `crm_publicaciones`, `crm_inmobiliarias` y `crm_captaciones`.
4. **Ejecución de Controles de Calidad:** Verificación de contratos y desvío de anomalías a cuarentena.
5. **Persistencia en Parquet:** Exportación a `data/2-silver/` con compresión ZSTD.
6. **Métricas de Calidad y Cobertura:** Generación de `silver_quality_report.json` con porcentaje de completitud por columna, cantidad de anomalías corregidas y balance nacional.

---

## 7. Próximos Pasos (Solo tras Confirmación)

1. Crear la estructura de módulos en `src/silver/`.
2. Implementar los normalizadores especializados en `src/silver/normalizers/`.
3. Desarrollar el orquestador `transform_manager.py` y las reglas de validación en `quality.py`.
4. Ejecutar la transformación completa y generar las tablas en `data/2-silver/`.
5. Documentar y verificar el notebook `notebooks/02_normalizacion_silver.ipynb`.

---

> [!IMPORTANT]
> **Compromiso de No Modificación:**
> En estricto cumplimiento de la consigna recibida, **no se ha implementado código ejecutable ni modificado archivos en `data/2-silver/`**. La planificación para la capa Silver queda formalmente documentada en la rama `feat/capa-silver` a la espera de tu aprobación.
