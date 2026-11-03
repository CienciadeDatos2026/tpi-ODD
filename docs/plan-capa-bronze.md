# Plan de Ingesta y Arquitectura · Capa Bronze (V1)

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del catálogo
- **Rama de Trabajo:** `feat/capa-bronze`
- **Estado:** Planificación formal · Pendiente de confirmación para implementación

---

## 1. Objetivo y Filosofía del Nivel Bronze

El nivel **Bronze** constituye la base fundacional de la arquitectura de datos. Su propósito exclusivo es la **ingesta fidedigna, inmutable y auditable** de los datos dispersos provenientes de `data/0-raw/`, sin modificar ni alterar el contenido original de las fuentes.

```mermaid
flowchart LR
    subgraph Raw ["data/0-raw/ (Inmutable)"]
        R1["catalogo_avisos.csv (~900 MB)"]
        R2["feed_inmobiliarias/ (*.json)"]
        R3["red_nea/ (*.xlsx)"]
        R4["historial_publicacion.csv"]
        R5["crm_properati.sqlite"]
    end

    subgraph Engine ["Motor de Ingesta Bronze"]
        D1["DuckDB (Vectorizado en memoria)"]
        P1["Python / OpenPyXL (Lector Excel)"]
        M1["Audit & Lineage Injector (SHA-256)"]
    end

    subgraph Bronze ["data/1-bronze/ (Apache Parquet)"]
        B1["bronze_catalogo_avisos.parquet"]
        B2["bronze_feed_inmobiliarias.parquet"]
        B3["bronze_red_nea.parquet"]
        B4["bronze_historial_publicacion.parquet"]
        B5["bronze_crm_inmobiliarias.parquet"]
        B6["bronze_crm_publicaciones.parquet"]
        MF["ingestion_manifest.json"]
    end

    R1 --> D1
    R2 --> D1
    R3 --> P1
    R4 --> D1
    R5 --> D1

    D1 & P1 --> M1
    M1 --> B1 & B2 & B3 & B4 & B5 & B6 & MF
```

### 1.1. Principios Rectores
1. **Fidelidad Absoluta (As-Is):** No se realiza limpieza, conversión de tipos de negocio, imputación de nulos ni filtrado de anomalías. Los datos se capturan tal cual llegan.
2. **Formato Estándar de Almacenamiento (Apache Parquet):** Se unifica el almacenamiento a nivel físico en archivos Parquet (compresión ZSTD o Snappy). Esto reduce el espacio en disco, permite lecturas columnares de altísima velocidad y facilita la inspección de esquemas sin re-parsear archivos de texto o binarios propietarios.
3. **Trazabilidad y Linaje Técnico:** Cada fila ingestada incorpora metadatos de auditoría que garantizan reproducibilidad e identifican con precisión su archivo de origen.
4. **Idempotencia:** Re-ejecutar el proceso de ingesta sobre los mismos datos en crudo debe producir exactamente el mismo resultado y los mismos hashes de verificación.

### 1.2. Delimitación Estricta: Qué NO Pertenece a Bronze
Para evitar sobrepasar las responsabilidades de la capa Bronze (las cuales serán abordadas en la rama posterior de la capa Silver):
- **NO** se armonizan esquemas entre fuentes (el catálogo, el feed y el NEA mantienen sus propias estructuras y nombres de columna originales).
- **NO** se eliminan ni agrupan avisos duplicados.
- **NO** se normalizan nombres de barrios, calles ni coordenadas geográficas.
- **NO** se convierten monedas ni se recalculan precios.
- **NO** se sanitizan etiquetas HTML ni se extrae texto con expresiones regulares.
- **NO** se descartan registros que presenten inconsistencias o valores faltantes.

---

## 2. Fuentes a Incorporar y Estrategia de Ingesta

Conforme a lo especificado en la [ficha técnica](ficha.md) y las directivas del área, se incorporan cinco fuentes principales desde `data/0-raw/`:

### 2.1. `catalogo_avisos.csv` (~900 MB)
- **Naturaleza:** Archivo masivo plano delimitado por comas con el histórico nacional de publicaciones de Properati.
- **Herramienta de Ingesta:** **DuckDB**.
- **Estrategia Técnica:**
  - Uso del lector multihilo optimizado `read_csv_auto()` de DuckDB, permitiendo procesar los ~900 MB con bajo consumo de memoria RAM mediante *streaming* directo.
  - Inyección de columnas de auditoría técnica en la consulta de extracción.
  - Exportación directa a Parquet:
    ```sql
    COPY (
        SELECT 
            *,
            'catalogo_avisos.csv' AS _source_file,
            'catalogo' AS _source_system,
            CURRENT_TIMESTAMP AS _ingestion_timestamp,
            uuid() AS _batch_id
        FROM read_csv_auto('data/0-raw/catalogo_avisos.csv', all_varchar=false, ignore_errors=false)
    ) TO 'data/1-bronze/bronze_catalogo_avisos.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);
    ```
- **Salida:** `data/1-bronze/bronze_catalogo_avisos.parquet`.

---

### 2.2. `feed_inmobiliarias/` (JSON Mensuales)
- **Naturaleza:** Archivos mensuales (desde abril de 2026 en adelante) correspondientes a las publicaciones enviadas por integración automática por grandes inmobiliarias clientes.
- **Herramienta de Ingesta:** DuckDB (`read_json_auto`) complementado con Python para preservación de estructuras anidadas.
- **Estrategia Técnica:**
  - Lectura de todos los archivos `feed_inmobiliarias/*.json`.
  - Para asegurar que no se pierdan atributos ante cambios imprevistos de esquema entre inmobiliarias o meses, se preservan las columnas reconocidas junto con una columna `_raw_payload_json` (con el texto original del objeto JSON).
  - Estampado del nombre del archivo mensual (`_source_file`) para preservar la dimensión temporal del feed.
- **Salida:** `data/1-bronze/bronze_feed_inmobiliarias.parquet`.

---

### 2.3. `red_nea/` (Planillas Excel de Resistencia y Corrientes)
- **Naturaleza:** Archivos Excel (`.xlsx`) con múltiples hojas, cargados manualmente por la red regional del Nordeste Argentino.
- **Herramienta de Ingesta:** Python (`openpyxl` / `polars`).
- **Estrategia Técnica:**
  - Iteración sistemática sobre los libros de trabajo y la totalidad de sus hojas (sin asumir nombres de solapas fijos ni estructuras preestablecidas).
  - Captura del contenido en formato tabular preservando los tipos implícitos de celda.
  - Normalización técnica de encabezados: eliminación de espacios en blanco al inicio/final o saltos de línea en los nombres de columnas para permitir persistencia en Parquet (sin alterar los datos de las celdas).
  - Adición de metadatos de contexto: `_source_file`, `_sheet_name` y `_ciudad_origen` (derivada de la ruta o nombre del archivo/hoja).
- **Salida:** `data/1-bronze/bronze_red_nea.parquet`.

---

### 2.4. `historial_publicacion.csv`
- **Naturaleza:** Archivo CSV que registra los eventos del ciclo de vida de los avisos (altas, bajas, reactivaciones y modificaciones de precio).
- **Herramienta de Ingesta:** DuckDB.
- **Estrategia Técnica:**
  - Ingesta rápida mediante DuckDB preservando el orden secuencial de los eventos y tipos de datos numéricos y de fechas.
  - Inyección de metadatos de linaje (`_source_file`, `_source_system`, `_ingestion_timestamp`).
- **Salida:** `data/1-bronze/bronze_historial_publicacion.parquet`.

---

### 2.5. `crm_properati.sqlite` (Tablas: Inmobiliarias y Publicaciones)
- **Naturaleza:** Base de datos relacional interna SQLite con el registro de inmobiliarias clientes, sus planes contratados y las publicaciones asociadas.
- **Herramienta de Ingesta:** DuckDB (extensión SQLite) o conector `sqlite3` de Python en modo estricto de solo lectura (`mode=ro`).
- **Estrategia Técnica:**
  - Conexión no invasiva que garantiza que la base original en `0-raw` permanezca intacta:
    ```sql
    INSTALL sqlite;
    LOAD sqlite;
    ATTACH 'data/0-raw/crm_properati.sqlite' AS crm_db (TYPE SQLITE, READ_ONLY);
    ```
  - Extracción individual de las dos tablas solicitadas:
    1. Tabla `inmobiliarias` $\rightarrow$ `data/1-bronze/bronze_crm_inmobiliarias.parquet`.
    2. Tabla `publicaciones` $\rightarrow$ `data/1-bronze/bronze_crm_publicaciones.parquet`.
  - Agregado de metadatos técnicos de auditoría en ambas tablas.

---

## 3. Metadatos de Auditoría y Manifiesto de Ingesta

### 3.1. Esquema de Metadatos Obligatorios (en cada tabla Bronze)

| Metadato | Tipo | Descripción |
| --- | --- | --- |
| `_source_file` | VARCHAR | Ruta relativa del archivo fuente original en `data/0-raw/`. |
| `_source_system` | VARCHAR | Identificador del sistema de origen (`catalogo`, `feed`, `red_nea`, `historial`, `crm`). |
| `_ingestion_timestamp` | TIMESTAMP | Marca temporal exacta UTC en la que se ejecutó la ingesta. |
| `_batch_id` | VARCHAR | Identificador único de ejecución o lote (UUID v4). |
| `_record_hash` | VARCHAR | Hash criptográfico SHA-256 generado sobre la tupla cruda para garantizar idempotencia técnica. |

### 3.2. Manifiesto de Ingesta (`data/1-bronze/ingestion_manifest.json`)
Al concluir la ingesta de todas las fuentes, se generará de manera automatizada un archivo de manifiesto técnico con la siguiente estructura:

```json
{
  "batch_id": "c1f7b2e4-9876-4d2a-b0c1-8f5b4a3d2e10",
  "execution_timestamp": "2026-11-03T12:00:00Z",
  "status": "COMPLETED",
  "sources_summary": [
    {
      "source_name": "catalogo_avisos",
      "raw_path": "data/0-raw/catalogo_avisos.csv",
      "bronze_path": "data/1-bronze/bronze_catalogo_avisos.parquet",
      "raw_size_bytes": 943718400,
      "bronze_size_bytes": 145000000,
      "row_count": 850000,
      "column_count": 28,
      "raw_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    },
    {
      "source_name": "feed_inmobiliarias",
      "raw_path": "data/0-raw/feed_inmobiliarias/",
      "bronze_path": "data/1-bronze/bronze_feed_inmobiliarias.parquet",
      "files_ingested": 4,
      "row_count": 120000,
      "column_count": 22
    },
    {
      "source_name": "red_nea",
      "raw_path": "data/0-raw/red_nea/",
      "bronze_path": "data/1-bronze/bronze_red_nea.parquet",
      "sheets_ingested": ["Resistencia", "Corrientes"],
      "row_count": 15000,
      "column_count": 18
    },
    {
      "source_name": "historial_publicacion",
      "raw_path": "data/0-raw/historial_publicacion.csv",
      "bronze_path": "data/1-bronze/bronze_historial_publicacion.parquet",
      "row_count": 1200000,
      "column_count": 6
    },
    {
      "source_name": "crm_properati",
      "raw_path": "data/0-raw/crm_properati.sqlite",
      "tables_ingested": [
        {
          "table": "inmobiliarias",
          "bronze_path": "data/1-bronze/bronze_crm_inmobiliarias.parquet",
          "row_count": 2500
        },
        {
          "table": "publicaciones",
          "bronze_path": "data/1-bronze/bronze_crm_publicaciones.parquet",
          "row_count": 350000
        }
      ]
    }
  ]
}
```

---

## 4. Control de Calidad e Integridad en Bronze

El control de calidad en Bronze no evalúa reglas de negocio (eso corresponde a Silver), sino **integridad física y técnica**:
1. **Verificación de Conteo de Filas (Row Count Check):** Las filas persistidas en cada archivo Parquet deben coincidir exactamente con las filas leídas de la fuente cruda original.
2. **Chequeo de No Corrupción:** Verificación de que los archivos Parquet resultantes se leen correctamente sin excepciones de puntero ni bytes truncados.
3. **Chequeo de No Modificación en 0-raw:** Validación de que los permisos de lectura fueron no destructivos y no se creó ni modificó ningún archivo dentro de `data/0-raw/`.

---

## 5. Diseño Modular de Código (`src/`) y Notebook de Ingesta

### 5.1. Módulos Específicos para Bronze en `src/`

```text
src/
├── io/
│   ├── catalog_reader.py      # Lector DuckDB para CSV de 900 MB
│   ├── feed_reader.py         # Lector de JSONs de feed_inmobiliarias
│   ├── nea_reader.py          # Lector de planillas Excel de Resistencia y Corrientes
│   ├── crm_reader.py          # Lector SQLite de solo lectura (inmobiliarias / publicaciones)
│   └── events_reader.py       # Lector DuckDB para historial_publicacion.csv
├── bronze/
│   ├── ingest_manager.py      # Orquestador general de ingesta a Parquet y metadatos
│   └── manifest.py            # Generación y validación del ingestion_manifest.json
└── utils/
    ├── paths.py               # Configuración centralizada de rutas data/0-raw y data/1-bronze
    └── hashing.py             # Funciones de hash SHA-256 para auditoría e idempotencia
```

### 5.2. Notebook de Ejecución (`notebooks/01_ingesta_bronze.ipynb`)
El notebook tendrá un flujo de trabajo estructurado en 6 pasos interactivos:
1. **Configuración y Chequeo del Entorno:** Verificación de versiones de DuckDB, PyArrow, OpenPyXL y Polars.
2. **Inspección Previa de Fuentes Raw:** Detección de existencia de archivos en `data/0-raw/`, tamaño en disco y muestra rápida.
3. **Ejecución de la Ingesta por Fuente:** Llamada ordenada a cada módulo de `src/io/` y `src/bronze/`.
4. **Validación de Volumetría y Linaje:** Impresión de tablas con conteos de filas raw vs. bronze y verificación de las columnas de auditoría (`_source_file`, `_ingestion_timestamp`, `_record_hash`).
5. **Inspección de Esquemas Raw Preservados:** Visualización de columnas y tipos originales de cada fuente.
6. **Emisión del Manifiesto de Ingesta:** Generación de `data/1-bronze/ingestion_manifest.json`.

---

## 6. Hoja de Ruta de Implementación (Solo tras Confirmación)

1. Configurar los módulos en `src/io/` y `src/bronze/`.
2. Probar la lectura en streaming con DuckDB sobre `catalogo_avisos.csv` para garantizar consumo de memoria óptimo.
3. Procesar las fuentes auxiliares (`feed_inmobiliarias/`, `red_nea/`, `historial_publicacion.csv`, `crm_properati.sqlite`).
4. Generar el `ingestion_manifest.json` y certificar la capa Bronze antes de crear la rama para la capa Silver.

---

> [!IMPORTANT]
> **Compromiso de No Modificación:**
> En estricto cumplimiento de la consigna recibida, **no se ha modificado ningún dato ni ejecutado código de ingesta**. La planificación para la capa Bronze queda documentada y comprometida en la rama `feat/capa-bronze` a la espera de tu aprobación.
