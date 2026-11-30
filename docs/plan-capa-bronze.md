# Plan de Ingesta y Arquitectura · Capa Bronze (V1)

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del catálogo
- **Rama de Trabajo:** `feat/capa-bronze`
- **Estado:** Planificación formal · Ajustada con recomendaciones técnicas de ingesta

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
        R5["crm_properati.sqlite (inmobiliarias, publicaciones, captaciones)"]
        R6["reclamos.csv (A evaluar)"]
        R7["avisos_historicos.csv (si existe)"]
    end

    subgraph Engine ["Motor de Ingesta Bronze"]
        D1["DuckDB (Vectorizado, all_varchar=true)"]
        P1["Python / OpenPyXL (Lector Excel)"]
        M1["Audit & Lineage (batch_id único, SHA-256 nativo)"]
    end

    subgraph Bronze ["data/1-bronze/ (Apache Parquet)"]
        B1["bronze_catalogo_avisos.parquet"]
        B2["bronze_feed_inmobiliarias.parquet"]
        B3["bronze_red_nea.parquet"]
        B4["bronze_historial_publicacion.parquet"]
        B5["bronze_crm_inmobiliarias.parquet"]
        B6["bronze_crm_publicaciones.parquet"]
        B7["bronze_crm_captaciones.parquet"]
        B8["bronze_reclamos.parquet (si existe)"]
        B9["bronze_avisos_historicos.parquet (si existe)"]
        MF["ingestion_manifest.json"]
    end

    R1 --> D1
    R2 --> D1
    R3 --> P1
    R4 --> D1
    R5 --> D1
    R6 --> D1
    R7 --> D1

    D1 & P1 --> M1
    M1 --> B1 & B2 & B3 & B4 & B5 & B6 & B7 & B8 & B9 & MF
```

### 1.1. Principios Rectores
1. **Fidelidad Absoluta (As-Is):** No se realiza limpieza, conversión de tipos de negocio, imputación de nulos ni filtrado de anomalías. Los datos se capturan tal cual llegan.
2. **Preservación Robusta de Tipos Crudos (`all_varchar=true`):** Para evitar fallos en archivos masivos con calidad irregular (como `catalogo_avisos.csv` de ~900 MB), la lectura en Bronze se efectúa con `all_varchar=true`. Esto garantiza que **el 100% de las filas se ingesten sin romperse por inferencias fallidas** (ej. textos como `"Consultar"` o `"120m2"` en columnas inicialmente numéricas). El casteo seguro (`TRY_CAST`) y la tipificación estricta corresponden a la capa Silver.
3. **Formato Estándar de Almacenamiento (Apache Parquet):** Se unifica el almacenamiento a nivel físico en archivos Parquet (compresión ZSTD o Snappy). Esto reduce el espacio en disco, permite lecturas columnares de altísima velocidad y facilita la inspección de esquemas sin re-parsear archivos de texto o binarios propietarios.
4. **Trazabilidad y Linaje Técnico:** Cada fila ingestada incorpora metadatos de auditoría que garantizan reproducibilidad e identifican con precisión su archivo de origen.
5. **Idempotencia y Eficiencia:** Re-ejecutar el proceso de ingesta sobre los mismos datos en crudo produce exactamente el mismo resultado y hashes de verificación, calculados de forma vectorial sin degradar la memoria ni el tiempo de CPU.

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

### 2.1. `catalogo_avisos.csv` (~900 MB)
- **Naturaleza:** Archivo masivo plano delimitado por comas con el histórico nacional de publicaciones de Properati.
- **Herramienta de Ingesta:** **DuckDB**.
- **Ajustes Técnicos Clave:**
  1. **`all_varchar=true`:** DuckDB infiere tipos leyendo las primeras filas; si en filas avanzadas aparecen cadenas de texto en columnas supuestamente numéricas, la ingesta falla. Con `all_varchar=true`, el 100% de las filas ingresa intacto.
  2. **`_batch_id` como constante inyectada:** Se genera `batch_id = str(uuid.uuid4())` una sola vez en Python al iniciar la corrida y se inyecta como constante literal en el query. Esto evita que `uuid()` genere 850.000 identificadores distintos que arruinen la compresión por diccionario en Parquet.
  3. **`_record_hash` nativo en DuckDB:** Se calcula sobre la fila completa con `sha256(to_json(source))`. La expresión anterior con `COLUMNS(*)` expandía una columna de hash por campo y fue corregida durante la ejecución E1.
- **Consulta de Extracción:**
  ```sql
  COPY (
      SELECT 
          *,
          'catalogo_avisos.csv' AS _source_file,
          'catalogo' AS _source_system,
          CURRENT_TIMESTAMP AS _ingestion_timestamp,
          '{batch_id}' AS _batch_id,
          sha256(to_json(source)) AS _record_hash
      FROM read_csv_auto('data/0-raw/catalogo_avisos.csv', all_varchar=true, ignore_errors=false) AS source
  ) TO 'data/1-bronze/bronze_catalogo_avisos.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);
  ```
- **Salida:** `data/1-bronze/bronze_catalogo_avisos.parquet`.

---

### 2.2. `feed_inmobiliarias/` (JSON Mensuales)
- **Naturaleza:** Archivos mensuales (desde abril de 2026 en adelante) correspondientes a las publicaciones enviadas por integración automática por grandes inmobiliarias clientes.
- **Herramienta de Ingesta:** DuckDB (`read_json_auto`) complementado con Python para preservación de estructuras anidadas.
- **Estrategia Técnica:**
  - Lectura de todos los archivos `feed_inmobiliarias/*.json`.
  - Se preservan las columnas extraídas junto con `_raw_payload_json` (payload crudo completo) para no perder atributos anidados ante cambios de esquema entre inmobiliarias o meses.
  - Inyección del `_batch_id` constante de la corrida y `_source_file` con el archivo mensual correspondiente.
- **Salida:** `data/1-bronze/bronze_feed_inmobiliarias.parquet`.

---

### 2.3. `red_nea/` (Planillas Excel de Resistencia y Corrientes)
- **Naturaleza:** Archivos Excel (`.xlsx`) con múltiples hojas, cargados manualmente por la red regional del Nordeste Argentino.
- **Herramienta de Ingesta:** Python (`openpyxl` / `polars`).
- **Estrategia Técnica:**
  - Iteración sistemática sobre los libros de trabajo y la totalidad de sus hojas.
  - Captura del contenido en formato tabular preservando tipos de celda e ingesta en modo texto seguro.
  - Normalización técnica exclusiva de nombres de columnas (eliminación de espacios en blanco al inicio/final o saltos de línea para compatibilidad con Parquet).
  - Adición de metadatos de contexto: `_source_file`, `_sheet_name`, `_ciudad_origen`, `_batch_id` y `_record_hash`.
- **Salida:** `data/1-bronze/bronze_red_nea.parquet`.

---

### 2.4. `historial_publicacion.csv`
- **Naturaleza:** Archivo CSV que registra los eventos del ciclo de vida de los avisos (altas, bajas, reactivaciones y modificaciones de precio).
- **Herramienta de Ingesta:** DuckDB.
- **Estrategia Técnica:**
  - Ingesta mediante DuckDB con `all_varchar=true` para garantizar lectura completa sin riesgo de fallas por formatos de fecha o identificadores alfanuméricos inconsistentes.
  - Inyección de metadatos de linaje (`_source_file`, `_source_system`, `_ingestion_timestamp`, `_batch_id`, `_record_hash`).
- **Salida:** `data/1-bronze/bronze_historial_publicacion.parquet`.

---

### 2.5. `crm_properati.sqlite` (Inmobiliarias, Publicaciones y Captaciones)
- **Naturaleza:** Base de datos relacional interna SQLite con inmobiliarias clientes, planes contratados, publicaciones y captaciones.
- **Herramienta de Ingesta:** DuckDB (extensión SQLite) o conector `sqlite3` de Python en modo estricto de solo lectura (`mode=ro`).
- **Ajuste Clave:** Conforme a la [ficha técnica](../ficha.md), además de `inmobiliarias` y `publicaciones`, se incorpora la tabla **`captaciones`** (y cualquier otra tabla disponible como `asesores`) para evitar reabrir la capa Bronze en etapas posteriores:
  - `data/1-bronze/bronze_crm_inmobiliarias.parquet`
  - `data/1-bronze/bronze_crm_publicaciones.parquet`
  - `data/1-bronze/bronze_crm_captaciones.parquet`
- **Estrategia:**
  ```sql
  INSTALL sqlite;
  LOAD sqlite;
  ATTACH 'data/0-raw/crm_properati.sqlite' AS crm_db (TYPE SQLITE, READ_ONLY);
  ```

---

### 2.6. Fuentes Complementarias y Pendientes de `ficha.md`
Para asegurar cobertura total desde Bronze sin retrabajo futuro:
1. **`reclamos.csv` (A evaluar en `ficha.md`):**
   - Si el archivo existe en `data/0-raw/`, se ingesta preventivamente con DuckDB (`all_varchar=true`) a `data/1-bronze/bronze_reclamos.parquet`. Ingestar una tabla pequeña toma 1 segundo y deja los datos listos para validar si las inmobiliarias con problemas de catálogo registran quejas.
2. **Avisos del Sistema Anterior / Históricos:**
   - Si el paquete incluye un archivo complementario de publicaciones anteriores (ej. `avisos_historicos.csv`), se ingesta a `data/1-bronze/bronze_avisos_historicos.parquet`.
3. **Detección Dinámica:** El script de ingesta escaneará `data/0-raw/` para procesar automáticamente estas fuentes si están presentes.

---

## 3. Metadatos de Auditoría y Manifiesto de Ingesta

### 3.1. Esquema de Metadatos Obligatorios

| Metadato | Tipo | Descripción | Regla de Implementación |
| --- | --- | --- | --- |
| `_source_file` | VARCHAR | Ruta relativa del archivo fuente original en `data/0-raw/`. | Literal por archivo/fuente. |
| `_source_system` | VARCHAR | Identificador del sistema de origen (`catalogo`, `feed`, `red_nea`, `historial`, `crm`, `reclamos`). | Literal por sistema. |
| `_ingestion_timestamp` | TIMESTAMP | Marca temporal exacta UTC en la que se ejecutó la ingesta. | Generado en la sesión de carga. |
| `_batch_id` | VARCHAR | Identificador único de ejecución o lote (UUID v4). | **Constante única generada en Python (`uuid.uuid4()`)** e inyectada en todas las tablas y en el manifiesto. |
| `_record_hash` | VARCHAR | Hash SHA-256 de la fila completa para auditoría y control de cambios; no es la identidad de una propiedad. | En CSV se usa `sha256(to_json(source))`; en feed, `struct_pack` excluye los metadatos del archivo. |

### 3.2. Manifiesto de Ingesta (`data/1-bronze/ingestion_manifest.json`)
Al concluir la ingesta, se genera un archivo de auditoría consolidado con los hashes de archivo a nivel de sistema de archivos (`raw_sha256` y `bronze_sha256`), garantizando trazabilidad e idempotencia liviana:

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
      "column_count": 33,
      "raw_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      "bronze_sha256": "4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a"
    },
    {
      "source_name": "feed_inmobiliarias",
      "raw_path": "data/0-raw/feed_inmobiliarias/",
      "bronze_path": "data/1-bronze/bronze_feed_inmobiliarias.parquet",
      "files_ingested": 4,
      "row_count": 120000,
      "column_count": 25
    },
    {
      "source_name": "red_nea",
      "raw_path": "data/0-raw/red_nea/",
      "bronze_path": "data/1-bronze/bronze_red_nea.parquet",
      "sheets_ingested": ["Resistencia", "Corrientes"],
      "row_count": 15000,
      "column_count": 20
    },
    {
      "source_name": "historial_publicacion",
      "raw_path": "data/0-raw/historial_publicacion.csv",
      "bronze_path": "data/1-bronze/bronze_historial_publicacion.parquet",
      "row_count": 1200000,
      "column_count": 10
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
        },
        {
          "table": "captaciones",
          "bronze_path": "data/1-bronze/bronze_crm_captaciones.parquet",
          "row_count": 45000
        }
      ]
    },
    {
      "source_name": "reclamos",
      "raw_path": "data/0-raw/reclamos.csv",
      "bronze_path": "data/1-bronze/bronze_reclamos.parquet",
      "status": "OPTIONAL_INGESTED"
    }
  ]
}
```

---

## 4. Control de Calidad e Integridad en Bronze

El control de calidad en Bronze se enfoca en **integridad física y fidelidad**:
1. **Verificación de Conteo de Filas (Row Count Check):** Las filas persistidas en cada Parquet deben coincidir exactamente con las filas leídas de la fuente cruda original ($100\%$ de captura garantizada por `all_varchar=true`).
2. **Chequeo de No Corrupción:** Verificación de lectura inmediata de los archivos Parquet resultantes sin errores de puntero ni bytes truncados.
3. **Chequeo de Inmutabilidad en 0-raw:** Validación de que los accesos fueron de estricta lectura y no se alteró ningún archivo fuente original.

---

## 5. Diseño Modular de Código (`src/`) y Notebook de Ingesta

### 5.1. Módulos Específicos para Bronze en `src/`

```text
src/
├── io/
│   ├── catalog_reader.py      # DuckDB para CSV masivo con all_varchar=true y batch_id constante
│   ├── feed_reader.py         # DuckDB / Python para JSONs de feed_inmobiliarias
│   ├── nea_reader.py          # Python/OpenPyXL para planillas Excel de Resistencia y Corrientes
│   ├── crm_reader.py          # DuckDB/SQLite de solo lectura para inmobiliarias, publicaciones y captaciones
│   ├── events_reader.py       # DuckDB para historial_publicacion.csv
│   └── aux_reader.py          # Lector preventivo para reclamos.csv y fuentes complementarias
├── bronze/
│   ├── ingest_manager.py      # Orquestador general de ingesta a Parquet y batch_id único
│   └── manifest.py            # Generación y validación del ingestion_manifest.json (hashes globales)
└── utils/
    ├── paths.py               # Gestión centralizada de rutas data/0-raw y data/1-bronze
    └── hashing.py             # Funciones de hash SHA-256 para archivos y auditoría
```

### 5.2. Notebook de Ejecución (`notebooks/E1-ingenieria-datos/bronze/01_ingesta_bronze.ipynb`)
El notebook orquestará los siguientes pasos:
1. **Inicialización:** Generación de `batch_id = str(uuid.uuid4())` y chequeo de librerías.
2. **Inspección de `data/0-raw/`:** Listado de archivos presentes, detección de fuentes opcionales (`reclamos.csv`, `captaciones`, etc.).
3. **Ejecución de Ingesta:** Carga en streaming y persistencia en Parquet.
4. **Validación de Volumetría y Linaje:** Verificación de correspondencia $1:1$ de filas y chequeo de metadatos.
5. **Generación del Manifiesto:** Exportación de `ingestion_manifest.json` con hashes de verificación.

---

## 6. Próximos Pasos (Solo tras Confirmación)

1. Crear los módulos base en `src/io/` y `src/bronze/`.
2. Probar la ingesta con DuckDB (`all_varchar=true` y `batch_id` único) sobre `catalogo_avisos.csv`.
3. Ingestar feed, Excel del NEA, historial, tablas del CRM (`inmobiliarias`, `publicaciones`, `captaciones`) y `reclamos.csv`.
4. Emitir el manifiesto de ingesta y verificar integridad antes de pasar a la rama de la capa Silver.

---

> [!IMPORTANT]
> **Compromiso de No Modificación:**
> En estricto cumplimiento de la consigna recibida, **no se ha modificado ningún dato ni ejecutado código de ingesta**. La planificación para la capa Bronze queda actualizada y comprometida en la rama `feat/capa-bronze` a la espera de tu confirmación.
