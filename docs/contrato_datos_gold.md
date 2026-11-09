# Contrato de Datos · Capa Gold (V1)

> **Ejecución local E1 (9 de noviembre de 2026):** los controles verifican estructura, claves y relaciones, no la exactitud de las coincidencias. Todas las sugerencias de pares quedan en `revision_humana`; no hay unificaciones automáticas habilitadas. `id_grupo_propiedad` es una agrupación heurística preliminar, no una identidad física validada. Los eventos de republicación son candidatos por similitud y fechas; aún falta contrastarlos sistemáticamente con el historial y motivos reales. Ninguna alerta ni nivel de riesgo prueba una infracción.

El [análisis de fuentes](E1-ingenieria-datos/analisis-fuentes.md) y la [ejecución registrada](E1-ingenieria-datos/ejecucion-capas.md) describen la carga efectivamente inspeccionada y sus límites.

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del Catálogo (Properati)
- **Versión del Contrato:** 1.0.0 (Entrega 1)
- **Estado:** Contrato técnico E1 ejecutado / validación de negocio pendiente
- **Formato de Almacenamiento:** Apache Parquet (Compresión ZSTD) en `data/3-gold/`

---

## 1. Alcance y Propósito del Contrato

El presente contrato de datos establece las especificaciones técnicas, semánticas y de calidad de los modelos analíticos consolidados en la **Capa Gold**. Estos modelos están optimizados para:
1. **Modelos de Machine Learning:** Resolución de Entidades (Entity Resolution) y Deduplicación sin explosión combinatoria.
2. **Detección de Patrones Temporales:** Identificación auditable de secuencias de republicación para el área legal y operativa.
3. **Auditoría de Integridad Textual (NLP):** Detección de inconsistencias entre campos de la ficha estructurada y el texto de descripciones/títulos.
4. **Reportería Gerencial y Text-to-SQL:** Respuestas agregadas inmediatas a preguntas de negocio (en particular, la Pregunta 1 de gerencia).

---

## 2. Modelo Relacional de la Capa Gold

```mermaid
erDiagram
    SILVER_INMOBILIARIAS ||--o{ AVISOS_UNIFICADOS : "publica"
    SILVER_INMOBILIARIAS ||--o{ RESUMEN_INMOBILIARIA_MES : "consolida"
    AVISOS_UNIFICADOS ||--o{ PARES_CANDIDATOS : "aviso_A"
    AVISOS_UNIFICADOS ||--o{ PARES_CANDIDATOS : "aviso_B"
    AVISOS_UNIFICADOS ||--o{ EVENTOS_REPUBLICACION : "aviso_anterior"
    AVISOS_UNIFICADOS ||--o{ EVENTOS_REPUBLICACION : "aviso_nuevo"
    AVISOS_UNIFICADOS ||--o{ FLAGS_CONTRADICCION : "posee"

    AVISOS_UNIFICADOS {
        string surrogate_aviso_id PK
        string id_origen
        string fuente_origen
        string id_inmobiliaria FK
        string tipo_propiedad
        string tipo_operacion
        double precio_usd_normalizado
        double superficie_total_m2
        int ambientes
        date fecha_alta
        date fecha_baja
        boolean es_activo
        string id_bloque_espacial
        string id_grupo_propiedad
        boolean propiedad_canonica_flag
        string zona_decision
    }

    PARES_CANDIDATOS {
        string id_par PK
        string surrogate_aviso_a FK
        string surrogate_aviso_b FK
        boolean es_cruce_interfuente
        boolean misma_inmobiliaria_flag
        double distancia_metros
        double ratio_dif_precio
        double ratio_dif_superficie
        double score_similitud_global
        boolean mismo_edificio_distinto_depto
        boolean es_terreno_lote_flag
        string zona_decision
    }

    EVENTOS_REPUBLICACION {
        string id_republicacion PK
        string id_inmobiliaria FK
        string surrogate_aviso_anterior FK
        string surrogate_aviso_nuevo FK
        date fecha_baja_anterior
        date fecha_alta_nuevo
        int dias_transcurridos
        double diferencia_precio_usd
        boolean republicacion_sospechosa_flag
        boolean motivo_legitimo_flag
        string evidencia_auditable
    }

    FLAGS_CONTRADICCION {
        string id_contradiccion PK
        string surrogate_aviso_id FK
        string tipo_contradiccion
        string campo_estructurado
        string valor_estructurado
        string valor_detectado_texto
        string fragmento_evidencia
        string nivel_severidad
        boolean requiere_revision_humana
    }

    RESUMEN_INMOBILIARIA_MES {
        string id_inmobiliaria PK
        string anio_mes PK
        int total_avisos_activos
        int total_altas_mes
        int total_bajas_mes
        int republicaciones_sospechosas
        int republicaciones_legitimas
        boolean republico_mas_de_5_flag
        int total_alertas_contradiccion
        double indice_calidad_catalogo
        string nivel_riesgo_sancion
    }
```

---

## 3. Especificación de Tablas y Diccionario de Datos

### 3.1. Tabla: `avisos_unificados`
- **Archivo:** `data/3-gold/avisos_unificados.parquet`
- **Grano:** 1 fila por aviso del catálogo limpio y conformado (alcance nacional).
- **Clave Primaria:** `surrogate_aviso_id` (SHA-256 no nulo y único).

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `surrogate_aviso_id` | `VARCHAR` | NO | Hash SHA-256 (`fuente:id_origen`). Longitud 64 hex. |
| `id_origen` | `VARCHAR` | NO | Identificador en la fuente original. |
| `fuente_origen` | `VARCHAR` | NO | Dominio: `'catalogo'`, `'feed'`, `'red_nea'`. |
| `id_inmobiliaria` | `VARCHAR` | SÍ | FK hacia `silver_inmobiliarias`. |
| `razon_social_inmobiliaria` | `VARCHAR` | SÍ | Nombre de la inmobiliaria o agencia. |
| `plan_inmobiliaria` | `VARCHAR` | SÍ | Plan comercial (`Premium`, `Standard`, `Regional_NEA`, etc.). |
| `tipo_propiedad` | `VARCHAR` | NO | Dominio: `'departamento'`, `'casa'`, `'ph'`, `'terreno'`, `'cochera'`, `'local_comercial'`, `'otro'`. |
| `tipo_operacion` | `VARCHAR` | NO | Dominio: `'venta'`, `'alquiler'`, `'alquiler_temporal'`. |
| `precio_usd_normalizado` | `DOUBLE` | SÍ | $\ge 0.0$. Cotización ASOF Join aplicada para ARS. |
| `superficie_total_m2` | `DOUBLE` | SÍ | $\ge 0.0$. |
| `superficie_cubierta_m2` | `DOUBLE` | SÍ | $\ge 0.0$. |
| `ambientes` | `BIGINT` | SÍ | $\ge 1$. |
| `dormitorios` | `BIGINT` | SÍ | $\ge 0$. |
| `latitud` | `DOUBLE` | SÍ | $\in [-55.0, -21.0]$ para Argentina. |
| `longitud` | `DOUBLE` | SÍ | $\in [-73.0, -53.0]$ para Argentina. |
| `provincia_norm` | `VARCHAR` | SÍ | Nombre de provincia normalizado. |
| `localidad_norm` | `VARCHAR` | SÍ | Localidad o municipio. |
| `barrio_norm` | `VARCHAR` | SÍ | Barrio normalizado. |
| `direccion_limpia` | `VARCHAR` | SÍ | Dirección postal normalizada. |
| `titulo_limpio` | `VARCHAR` | SÍ | Texto sin HTML ni espacios redundantes. |
| `descripcion_limpia` | `VARCHAR` | SÍ | Texto sin HTML ni espacios redundantes. |
| `fecha_alta` | `DATE` | SÍ | $\le 2026-07-31$. |
| `fecha_baja` | `DATE` | SÍ | $\ge \text{fecha\_alta}$ o NULL. |
| `es_activo` | `BOOLEAN` | NO | `TRUE` si `fecha_baja IS NULL`. |
| `id_bloque_espacial` | `VARCHAR` | SÍ | Clave de celda espacial fina para blocking. |
| `id_grupo_propiedad` | `VARCHAR` | SÍ | Identificador de cluster de unidad física única. |
| `propiedad_canonica_flag` | `BOOLEAN` | NO | `TRUE` si representa la oferta canónica del grupo. |
| `zona_decision` | `VARCHAR` | NO | Dominio: `'unificacion_automatica'`, `'revision_humana'`, `'no_unificar'`. |

---

### 3.2. Tabla: `pares_candidatos`
- **Archivo:** `data/3-gold/pares_candidatos.parquet`
- **Grano:** 1 fila por par de avisos candidatos ($Aviso_A, Aviso_B$) que comparten bloque espacial y tipológico con superposición temporal.
- **Clave Primaria:** `id_par` (SHA-256 de `surrogate_aviso_a` + `surrogate_aviso_b`).
- **Garantía Anti-Simetría:** `surrogate_aviso_a < surrogate_aviso_b`.

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `id_par` | `VARCHAR` | NO | Hash SHA-256 (`id_A:id_B`). |
| `surrogate_aviso_a` | `VARCHAR` | NO | FK a `avisos_unificados`. |
| `surrogate_aviso_b` | `VARCHAR` | NO | FK a `avisos_unificados`. |
| `fuente_a` | `VARCHAR` | NO | Fuente del aviso A. |
| `fuente_b` | `VARCHAR` | NO | Fuente del aviso B. |
| `es_cruce_interfuente` | `BOOLEAN` | NO | `TRUE` si `fuente_a != fuente_b`. |
| `misma_inmobiliaria_flag` | `BOOLEAN` | NO | `TRUE` si `id_inmobiliaria_a = id_inmobiliaria_b`. |
| `distancia_metros` | `DOUBLE` | SÍ | Distancia geodésica Haversine ($\ge 0.0$). |
| `ratio_dif_precio` | `DOUBLE` | SÍ | $\in [0.0, 1.0]$. $|P_A - P_B| / \max(P_A, P_B)$. |
| `ratio_dif_superficie` | `DOUBLE` | SÍ | $\in [0.0, 0.15]$ por condición de tolerancia continua. |
| `dif_ambientes` | `BIGINT` | SÍ | $\in \{0, 1\}$. |
| `similitud_titulo_jaccard` | `DOUBLE` | NO | $\in [0.0, 1.0]$. |
| `score_similitud_global` | `DOUBLE` | NO | Ponderación multicriterio $\in [0.0, 1.0]$. |
| `mismo_edificio_distinto_depto` | `BOOLEAN` | NO | `TRUE` si se detecta piso/depto diferente. |
| `es_terreno_lote_flag` | `BOOLEAN` | NO | `TRUE` si `tipo_propiedad IN ('terreno', 'lote')`. |
| `zona_decision` | `VARCHAR` | NO | Dominio: `'unificacion_automatica'`, `'revision_humana'`, `'descarte'`. **Garantía:** si `es_terreno_lote_flag` o `mismo_edificio_distinto_depto` $\rightarrow$ máximo permitido es `'revision_humana'`. |

---

### 3.3. Tabla: `eventos_republicacion`
- **Archivo:** `data/3-gold/eventos_republicacion.parquet`
- **Grano:** 1 fila por secuencia de baja y posterior alta de la misma inmobiliaria sobre la misma unidad.
- **Clave Primaria:** `id_republicacion` (SHA-256 de par de eventos/avisos).

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `id_republicacion` | `VARCHAR` | NO | Hash SHA-256 único de la secuencia. |
| `id_inmobiliaria` | `VARCHAR` | NO | FK hacia `silver_inmobiliarias`. |
| `nombre_inmobiliaria` | `VARCHAR` | SÍ | Nombre de la agencia. |
| `surrogate_aviso_anterior` | `VARCHAR` | NO | FK hacia el aviso dado de baja. |
| `surrogate_aviso_nuevo` | `VARCHAR` | NO | FK hacia el aviso nuevo dado de alta. |
| `id_aviso_anterior_origen` | `VARCHAR` | NO | ID de origen del aviso anterior. |
| `id_aviso_nuevo_origen` | `VARCHAR` | NO | ID de origen del aviso nuevo. |
| `fecha_baja_anterior` | `DATE` | NO | Fecha de baja registrada. |
| `fecha_alta_nuevo` | `DATE` | NO | Fecha de alta registrada ($\ge \text{fecha\_baja\_anterior}$). |
| `dias_transcurridos` | `BIGINT` | NO | $\in [0, 30]$ días. |
| `precio_anterior_usd` | `DOUBLE` | SÍ | Precio normalizado en USD del aviso anterior. |
| `precio_nuevo_usd` | `DOUBLE` | SÍ | Precio normalizado en USD del aviso nuevo. |
| `diferencia_precio_usd` | `DOUBLE` | SÍ | $P_{\text{nuevo}} - P_{\text{anterior}}$. |
| `pct_variacion_precio` | `DOUBLE` | SÍ | Variación porcentual de precio. |
| `motivo_baja_declarado` | `VARCHAR` | SÍ | Motivo de baja del historial. |
| `republicacion_sospechosa_flag` | `BOOLEAN` | NO | `TRUE` si $|\Delta_P| \le 1\%$ (mismo precio, aparentar novedad). |
| `motivo_legitimo_flag` | `BOOLEAN` | NO | `TRUE` si $|\Delta_P| \ge 5\%$ (cambio comercial real). |
| `evidencia_auditable` | `VARCHAR` | NO | Justificación narrativa para el área legal. |

---

### 3.4. Tabla: `flags_contradiccion`
- **Archivo:** `data/3-gold/flags_contradiccion.parquet`
- **Grano:** 1 fila por contradicción detectada en un aviso.
- **Clave Primaria:** `id_contradiccion` (SHA-256 de `surrogate_aviso_id` + `tipo_contradiccion`).

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `id_contradiccion` | `VARCHAR` | NO | Hash SHA-256 del hallazgo. |
| `surrogate_aviso_id` | `VARCHAR` | NO | FK hacia `avisos_unificados`. |
| `id_origen` | `VARCHAR` | NO | ID original del aviso. |
| `fuente_origen` | `VARCHAR` | NO | Fuente de procedencia. |
| `id_inmobiliaria` | `VARCHAR` | SÍ | FK hacia `silver_inmobiliarias`. |
| `tipo_contradiccion` | `VARCHAR` | NO | Dominio: `'CONTRADICCION_AMBIENTES'`, `'CONTRADICCION_DORMITORIOS'`, `'CONTRADICCION_SUPERFICIE'`, `'SUPERFICIE_INCONSISTENTE'`, `'PRECIO_TEXTUAL_FALTANTE'`, `'CONTRADICCION_OPERACION'`. |
| `campo_estructurado` | `VARCHAR` | NO | Columna en la ficha (`ambientes`, `precio`, etc.). |
| `valor_estructurado` | `VARCHAR` | SÍ | Valor en la ficha estructurada. |
| `valor_detectado_texto` | `VARCHAR` | SÍ | Valor extraído mediante Regex del texto. |
| `fragmento_evidencia` | `VARCHAR` | SÍ | Contexto de texto extraído ($\pm 30$ caracteres). |
| `nivel_severidad` | `VARCHAR` | NO | Dominio: `'ALTA'`, `'MEDIA'`, `'BAJA'`. |
| `requiere_revision_humana` | `BOOLEAN` | NO | `TRUE` si califica para intervención manual. |

---

### 3.5. Tabla: `resumen_inmobiliaria_mes`
- **Archivo:** `data/3-gold/resumen_inmobiliaria_mes.parquet`
- **Grano:** 1 fila por inmobiliaria y mes calendario (`id_inmobiliaria`, `anio_mes`).
- **Clave Primaria Compuesta:** (`id_inmobiliaria`, `anio_mes`).

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `id_inmobiliaria` | `VARCHAR` | NO | FK hacia `silver_inmobiliarias` (**PK 1**). |
| `anio_mes` | `VARCHAR` | NO | Formato `'YYYY-MM'` (**PK 2**). |
| `razon_social` | `VARCHAR` | SÍ | Nombre de la inmobiliaria. |
| `provincia` | `VARCHAR` | SÍ | Provincia base. |
| `plan` | `VARCHAR` | SÍ | Plan comercial. |
| `total_avisos_activos` | `BIGINT` | NO | $\ge 0$. |
| `total_altas_mes` | `BIGINT` | NO | $\ge 0$. |
| `total_bajas_mes` | `BIGINT` | NO | $\ge 0$. |
| `republicaciones_sospechosas` | `BIGINT` | NO | $\ge 0$. |
| `republicaciones_legitimas` | `BIGINT` | NO | $\ge 0$. |
| `republico_mas_de_5_flag` | `BOOLEAN` | NO | **Garantía contractual:** `republicaciones_sospechosas > 5`. |
| `total_alertas_contradiccion` | `BIGINT` | NO | $\ge 0$. |
| `indice_calidad_catalogo` | `DOUBLE` | NO | $\in [0.0, 100.0]\%$. |
| `nivel_riesgo_sancion` | `VARCHAR` | NO | Dominio: `'BAJO'`, `'MEDIO'`, `'ALTO'`. |

---

## 4. Garantías de Calidad y Aserciones Verificables

Al ejecutar el pipeline Gold, el validador contractual `src/gold/quality.py` debe certificar sin excepciones:
1. **Completitud de Claves Primarias:** $100\%$ no nulas y únicas en las 5 tablas.
2. **Integridad Referencial:** $100\%$ de las FKs de avisos e inmobiliarias resuelven contra `silver_avisos` e `silver_inmobiliarias`.
3. **Regla de Lotes (Zero-False-Positive):**
   $$\text{COUNT}(pares\_candidatos \text{ WHERE } zona\_decision = \text{'unificacion\_automatica'} \land es\_terreno\_lote\_flag = \text{TRUE}) = 0$$
4. **Regla de Mismo Edificio / Distinto Depto:**
   $$\text{COUNT}(pares\_candidatos \text{ WHERE } zona\_decision = \text{'unificacion\_automatica'} \land mismo\_edificio\_distinto\_depto = \text{TRUE}) = 0$$
5. **Ventana de Republicación:** $100\%$ de los registros de `eventos_republicacion` tienen $0 \le dias\_transcurridos \le 30$.
6. **Consistencia de Pregunta 1:** $100\%$ de concordancia lógica entre `republico_mas_de_5_flag` y `republicaciones_sospechosas > 5`.

