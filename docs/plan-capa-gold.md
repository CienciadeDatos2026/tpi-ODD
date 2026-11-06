# Plan de Modelado, Agregación y Calidad · Capa Gold (V1)

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del catálogo (Properati)
- **Rama Git:** `feat/capa-gold` (a partir de `feat/ingeniería-de-datos`)
- **Propósito:** Construir tablas agregadas, recortadas al alcance del problema y estructuradas específicamente para alimentar modelos de Machine Learning (Entity Resolution), tableros de supervisión y consultas analíticas / Text-to-SQL de gerencia.

---

## 1. El Problema de Datos y Objetivos de la Capa Gold

En la arquitectura medallón, la **Capa Gold (Agregado y Especializado)** transforma los datos limpios y conformados de la capa Silver en **modelos de consumo analítico y de aprendizaje automático**, asociados a un contrato de datos estricto.

Para la **Situación 9 ("Avisos a unificar o corregir")**, la capa Gold debe resolver tres desafíos analíticos centrales definidos en la `ficha.md`:

```mermaid
flowchart TD
    subgraph S["Capa Silver (Insumos Limpios)"]
        S1["silver_avisos.parquet (1.205.245 avisos con flags)"]
        S2["silver_inmobiliarias.parquet (2.516 agencias)"]
        S3["silver_historial_eventos.parquet (2.190.475 eventos)"]
        S4["silver_captaciones.parquet (476.175 registros)"]
    end

    subgraph G["Capa Gold (Modelos de Consumo & ML)"]
        direction TB
        G1["avisos_unificados.parquet<br/>(1 fila por aviso + vínculo agencia + campos canónicos)"]
        G2["pares_candidatos.parquet<br/>(Bloqueo inteligente para evitar explosión N x N)"]
        G3["eventos_republicacion.parquet<br/>(Secuencias baja -> alta en &le; 30 días + evidencia)"]
        G4["flags_contradiccion.parquet<br/>(Choques directos ficha vs. texto NLP/Regex)"]
        G5["resumen_inmobiliaria_mes.parquet<br/>(Agregación mensual que responde la Pregunta 1)"]
    end

    S1 --> G1
    S2 --> G1
    G1 --> G2
    G1 & S3 --> G3
    G1 --> G4
    G1 & G3 & G4 & S2 --> G5
```

### Los Tres Retos Clave:
1. **Resolución de Entidades (Deduplicación):** Comparar avisos de las tres fuentes (Catálogo nacional, Feed de grandes inmobiliarias y Red NEA) para identificar qué publicaciones corresponden a la misma unidad física. Para procesar 1.2 millones de avisos sin colapsar en una explosión cuadrática ($1.2M \times 1.2M \approx 1.4 \times 10^{12}$ pares), se implementa un esquema de **Bloqueo Inteligente (Blocking Keys)**.
2. **Detección de Secuencias de Republicación:** Identificar inmobiliarias que dan de baja un aviso y publican otro muy similar en menos de 30 días para "resetear la antigüedad" y aparecer primeras, distinguiendo maniobras dudosas de motivos comerciales legítimos (ej. rebaja de precio real).
3. **Auditoría de Contradicciones Ficha vs. Texto:** Cruzar los atributos estructurados de la ficha contra las afirmaciones extraídas del texto (título y descripción) y las inconsistencias de superficie/ambientes para generar alertas auditables con nivel de severidad.

---

## 2. Insumos desde la Capa Silver (`data/2-silver/`)

Todas las tablas Gold se alimentan exclusivamente de la capa Silver conformada:

| Insumo Silver | Registros | Esquema Clave Disponible |
| :--- | :---: | :--- |
| **`silver_avisos.parquet`** | **1.205.245** | `surrogate_aviso_id`, `id_origen`, `fuente_origen`, `id_inmobiliaria`, `tipo_propiedad`, `tipo_operacion`, `precio`, `moneda`, `precio_usd_normalizado`, `superficie_total_m2`, `superficie_cubierta_m2`, `ambientes`, `dormitorios`, `latitud`, `longitud`, `provincia_norm`, `localidad_norm`, `barrio_norm`, `direccion_limpia`, `titulo_limpio`, `descripcion_limpia`, `titulo_original`, `descripcion_original`, `fecha_alta`, `fecha_baja`, `es_activo`, `cantidad_fotos`, `apto_credito`, y los 6 flags de calidad. |
| **`silver_inmobiliarias.parquet`** | **2.516** | `id_inmobiliaria`, `razon_social`, `cuit`, `provincia`, `zona`, `plan`, `tarifa_mensual_ars`, `origen_sistema`. |
| **`silver_historial_eventos.parquet`** | **2.190.475** | `id_evento`, `surrogate_aviso_id`, `id_aviso_origen`, `fecha_evento`, `tipo_evento` (`alta`, `baja`, `cambio de precio`), `precio_anterior`, `precio_nuevo`, `moneda`, `motivo_baja`. |
| **`silver_captaciones.parquet`** | **476.175** | `id_captacion`, `surrogate_aviso_id`, `id_inmobiliaria`, `fecha_captacion`, `precio_pedido_dueno`, `tasacion`, `moneda`, `tipo_contrato`. |

---

## 3. Especificación Detallada de las 5 Tablas Gold

### 3.1. Tabla 1: `avisos_unificados.parquet`
- **Grano:** 1 fila por aviso del catálogo conformado y listo para comparación (alcance nacional: 1.205.245 filas).
- **Propósito:** Vista canónica de atributos limpios para deduplicación, enriquecida con los datos de su inmobiliaria y con columnas preparadas para agrupar duplicados (`id_grupo_propiedad`, `propiedad_canonica_flag`). En V1 se pueblan con reglas base determinísticas para dejar la estructura lista para los modelos de ML de V2.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `surrogate_aviso_id` | VARCHAR | NO | Clave subrogada SHA-256 única del aviso (**PK**). |
| `id_origen` | VARCHAR | NO | Identificador en la fuente de origen. |
| `fuente_origen` | VARCHAR | NO | `'catalogo'`, `'feed'`, `'red_nea'`. |
| `id_inmobiliaria` | VARCHAR | SÍ | Clave foránea a `silver_inmobiliarias` (**FK**). |
| `razon_social_inmobiliaria` | VARCHAR | SÍ | Razón social de la inmobiliaria. |
| `plan_inmobiliaria` | VARCHAR | SÍ | Plan comercial (`Premium`, `Standard`, `Regional_NEA`, etc.). |
| `tipo_propiedad` | VARCHAR | NO | Vocabulario controlado (`departamento`, `casa`, `ph`, etc.). |
| `tipo_operacion` | VARCHAR | NO | `'venta'`, `'alquiler'`, `'alquiler_temporal'`. |
| `precio_usd_normalizado` | DOUBLE | SÍ | Precio normalizado a USD (vía ASOF Join). |
| `superficie_total_m2` | DOUBLE | SÍ | Superficie total normalizada en m². |
| `superficie_cubierta_m2` | DOUBLE | SÍ | Superficie cubierta normalizada en m². |
| `ambientes` | BIGINT | SÍ | Cantidad de ambientes. |
| `dormitorios` | BIGINT | SÍ | Cantidad de dormitorios. |
| `latitud` | DOUBLE | SÍ | Latitud corregida. |
| `longitud` | DOUBLE | SÍ | Longitud corregida. |
| `provincia_norm` | VARCHAR | SÍ | Provincia normalizada. |
| `localidad_norm` | VARCHAR | SÍ | Localidad / municipio. |
| `barrio_norm` | VARCHAR | SÍ | Barrio normalizado. |
| `direccion_limpia` | VARCHAR | SÍ | Dirección postal normalizada (cuando está disponible). |
| `titulo_limpio` | VARCHAR | SÍ | Título saneado sin HTML. |
| `descripcion_limpia` | VARCHAR | SÍ | Descripción saneada sin HTML. |
| `fecha_alta` | DATE | SÍ | Fecha de publicación inicial. |
| `fecha_baja` | DATE | SÍ | Fecha de finalización o retiro. |
| `es_activo` | BOOLEAN | NO | True si no tiene fecha de baja. |
| `id_bloque_espacial` | VARCHAR | SÍ | Clave de bloqueo geográfico (ej. geo-hash o `provincia_localidad_tipo`). |
| `id_grupo_propiedad` | VARCHAR | SÍ | Identificador del cluster de unidad física única (en V1: hash de dirección/coords o id propio). |
| `propiedad_canonica_flag` | BOOLEAN | NO | True si este aviso es el elegido como representante canónico del grupo. |
| `zona_decision` | VARCHAR | NO | `'unificacion_automatica'`, `'revision_humana'`, `'no_unificar'`. |

---

### 3.2. Tabla 2: `pares_candidatos.parquet`
- **Grano:** 1 fila por par de avisos candidatos ($Aviso_A, Aviso_B$) que comparten bloque.
- **Propósito:** Reducir el espacio de búsqueda cuadrático evitando comparar avisos de diferentes provincias, operaciones o tipologías.
- **Estrategia de Bloqueo (Blocking Keys):**
  Un par $(A, B)$ es candidato si y solo si:
  1. $A.\text{surrogate\_aviso\_id} < B.\text{surrogate\_aviso\_id}$ (evita pares simétricos y auto-comparaciones).
  2. $A.\text{tipo\_operacion} = B.\text{tipo\_operacion}$ (no se cruza venta con alquiler).
  3. $A.\text{tipo\_propiedad} = B.\text{tipo\_propiedad}$.
  4. $A.\text{provincia\_norm} = B.\text{provincia\_norm}$.
  5. $A.\text{localidad\_norm} = B.\text{localidad\_norm}$ (o distancia geodésica $\le 200$ metros si hay coordenadas).
  6. Banda de superficie similar: $|A.\text{sup} - B.\text{sup}| / \max(A.\text{sup}, B.\text{sup}) \le 0.15$ (tolerancia 15%).
  7. Ambientes compatibles: $|A.\text{amb} - B.\text{amb}| \le 1$.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `id_par` | VARCHAR | NO | Identificador único del par SHA-256 (`id_A` + `id_B`) (**PK**). |
| `surrogate_aviso_a` | VARCHAR | NO | Clave subrogada aviso A (**FK**). |
| `surrogate_aviso_b` | VARCHAR | NO | Clave subrogada aviso B (**FK**). |
| `fuente_a` | VARCHAR | NO | Fuente del aviso A (`catalogo`, `feed`, `red_nea`). |
| `fuente_b` | VARCHAR | NO | Fuente del aviso B (`catalogo`, `feed`, `red_nea`). |
| `es_cruce_interfuente` | BOOLEAN | NO | True si provienen de fuentes distintas (más difíciles según hipótesis 3). |
| `misma_inmobiliaria_flag` | BOOLEAN | NO | True si ambos avisos pertenecen a la misma inmobiliaria. |
| `distancia_metros` | DOUBLE | SÍ | Distancia geodésica (Haversine en metros) si ambos tienen coordenadas. |
| `ratio_dif_precio` | DOUBLE | SÍ | $|P_A - P_B| / \max(P_A, P_B)$ en USD. |
| `ratio_dif_superficie` | DOUBLE | SÍ | $|S_A - S_B| / \max(S_A, S_B)$. |
| `dif_ambientes` | BIGINT | SÍ | $|Amb_A - Amb_B|$. |
| `similitud_titulo_jaccard` | DOUBLE | NO | Similitud de tokens en títulos limpios $[0.0 - 1.0]$. |
| `score_similitud_global` | DOUBLE | NO | Ponderación combinada de similitud de atributos $[0.0 - 1.0]$. |
| `zona_decision` | VARCHAR | NO | `'unificacion_automatica'` ($\ge 0.95$), `'revision_humana'` ($[0.75, 0.95)$), `'descarte'` ($< 0.75$). |

> [!IMPORTANT]
> **Prioridad de Negocio (Costo de Error):** Unificar dos departamentos distintos del mismo edificio genera reclamos legales costosos. Por ende, la zona de unificación automática requiere umbral muy estricto ($\ge 0.95$) y los casos dudosos van a `'revision_humana'`.

---

### 3.3. Tabla 3: `eventos_republicacion.parquet`
- **Grano:** 1 fila por secuencia de baja $\rightarrow$ alta de una misma inmobiliaria sobre la misma propiedad o propiedad casi idéntica.
- **Criterio según ficha.md:**
  - Misma inmobiliaria: $A.\text{id\_inmobiliaria} = B.\text{id\_inmobiliaria}$.
  - Secuencia cronológica: $B.\text{fecha\_alta} \ge A.\text{fecha\_baja}$.
  - Ventana sospechosa: $0 \le \Delta_{\text{días}} \le 30$ días.
  - Mismo bloque físico y superficie con diferencia $< 5\%$.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `id_republicacion` | VARCHAR | NO | Clave SHA-256 de la secuencia (**PK**). |
| `id_inmobiliaria` | VARCHAR | NO | Clave de la inmobiliaria (**FK**). |
| `nombre_inmobiliaria` | VARCHAR | SÍ | Nombre de la inmobiliaria. |
| `surrogate_aviso_anterior` | VARCHAR | NO | Aviso previo dado de baja (**FK**). |
| `surrogate_aviso_nuevo` | VARCHAR | NO | Aviso nuevo dado de alta (**FK**). |
| `id_aviso_anterior_origen` | VARCHAR | NO | ID de origen del aviso anterior. |
| `id_aviso_nuevo_origen` | VARCHAR | NO | ID de origen del aviso nuevo. |
| `fecha_baja_anterior` | DATE | NO | Fecha de baja del aviso anterior. |
| `fecha_alta_nuevo` | DATE | NO | Fecha de alta del aviso nuevo. |
| `dias_transcurridos` | BIGINT | NO | Días transcurridos entre la baja y el alta ($\le 30$). |
| `precio_anterior_usd` | DOUBLE | SÍ | Precio en USD del aviso anterior. |
| `precio_nuevo_usd` | DOUBLE | SÍ | Precio en USD del aviso nuevo. |
| `diferencia_precio_usd` | DOUBLE | SÍ | $P_{\text{nuevo}} - P_{\text{anterior}}$. |
| `pct_variacion_precio` | DOUBLE | SÍ | Variación porcentual del precio. |
| `motivo_baja_declarado` | VARCHAR | SÍ | Motivo de baja registrado en el historial (si está disponible). |
| `republicacion_sospechosa_flag` | BOOLEAN | NO | True si el precio y las características son idénticos ($|\Delta_P| \le 1\%$), indicando intento de aparentar novedad. |
| `motivo_legitimo_flag` | BOOLEAN | NO | True si hubo una baja/suba de precio real ($\ge 5\%$) o cambio justificado. |
| `evidencia_auditable` | VARCHAR | NO | Resumen en lenguaje natural de la evidencia (para el área legal). |

---

### 3.4. Tabla 4: `flags_contradiccion.parquet`
- **Grano:** 1 fila por atributo y aviso donde se detecta una contradicción entre la ficha estructurada y el texto (o entre campos físicos).
- **Reglas de detección implementadas:**
  1. `CONTRADICCION_AMBIENTES`: Ficha declara $X$ ambientes, pero Regex en título/descripción extrae $Y \ne X$ (ej. ficha=2, texto="3 ambientes").
  2. `CONTRADICCION_DORMITORIOS`: Ficha declara $X$ dormitorios, pero texto extrae $Y \ne X$.
  3. `CONTRADICCION_SUPERFICIE`: Ficha declara $X$ m², pero texto afirma $Y$ m² con discrepancia $> 10\%$.
  4. `SUPERFICIE_INCONSISTENTE`: Superficie cubierta declarada $>$ superficie total declarada.
  5. `PRECIO_TEXTUAL_FALTANTE`: Ficha tiene precio nulo, 0 o "Consultar", pero el texto explicita un monto monetario concreto (ej. *"USD 85.000"*).
  6. `CONTRADICCION_OPERACION`: Ficha indica venta pero descripción dice "alquiler por día/temporario".

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `id_contradiccion` | VARCHAR | NO | Clave SHA-256 única del hallazgo (**PK**). |
| `surrogate_aviso_id` | VARCHAR | NO | Clave del aviso involucrado (**FK**). |
| `id_origen` | VARCHAR | NO | Identificador en la fuente original. |
| `fuente_origen` | VARCHAR | NO | `'catalogo'`, `'feed'`, `'red_nea'`. |
| `id_inmobiliaria` | VARCHAR | SÍ | Inmobiliaria responsable del aviso (**FK**). |
| `tipo_contradiccion` | VARCHAR | NO | Categoría de la contradicción. |
| `campo_estructurado` | VARCHAR | NO | Nombre de la columna en la ficha (`ambientes`, `precio`, etc.). |
| `valor_estructurado` | VARCHAR | SÍ | Valor declarado en la ficha estructurada. |
| `valor_detectado_texto` | VARCHAR | SÍ | Valor extraído mediante Regex del texto. |
| `fragmento_evidencia` | VARCHAR | SÍ | Texto exacto donde se detecta la contradicción (contexto de $\pm 30$ caracteres). |
| `nivel_severidad` | VARCHAR | NO | `'ALTA'` (precio/ambientes), `'MEDIA'` (superficies), `'BAJA'` (detalles). |
| `requiere_revision_humana` | BOOLEAN | NO | True si califica para intervención manual. |

---

### 3.5. Tabla 5: `resumen_inmobiliaria_mes.parquet`
- **Grano:** 1 fila por inmobiliaria y mes calendario (`id_inmobiliaria`, `anio_mes`).
- **Propósito:** Responder inmediatamente la **Pregunta 1 de la gerencia** (*"¿Qué inmobiliarias republicaron más de cinco avisos este mes?"*) y alimentar tableros de control y modelos analíticos.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `id_inmobiliaria` | VARCHAR | NO | Clave de la inmobiliaria (**PK 1**). |
| `anio_mes` | VARCHAR | NO | Mes en formato `'YYYY-MM'` (**PK 2**). |
| `razon_social` | VARCHAR | SÍ | Nombre comercial de la inmobiliaria. |
| `provincia` | VARCHAR | SÍ | Provincia base de la inmobiliaria. |
| `plan` | VARCHAR | SÍ | Plan contratado (`Premium`, `Standard`, etc.). |
| `total_avisos_activos` | BIGINT | NO | Avisos activos publicados por la agencia en el mes. |
| `total_altas_mes` | BIGINT | NO | Cantidad de avisos dados de alta en el mes. |
| `total_bajas_mes` | BIGINT | NO | Cantidad de avisos dados de baja en el mes. |
| `republicaciones_sospechosas` | BIGINT | NO | Republicaciones detectadas con mismo precio y $\le 30$ días. |
| `republicaciones_legitimas` | BIGINT | NO | Republicaciones con variación de precio real. |
| `republico_mas_de_5_flag` | BOOLEAN | NO | **Respuesta a Pregunta 1:** True si `republicaciones_sospechosas > 5`. |
| `total_alertas_contradiccion` | BIGINT | NO | Total de contradicciones ficha-texto detectadas en el mes. |
| `indice_calidad_catalogo` | DOUBLE | NO | Porcentaje de publicaciones limpias sin alertas ni republicaciones $[0.0 - 100.0]\%$. |
| `nivel_riesgo_sancion` | VARCHAR | NO | Clasificación para legales: `'BAJO'`, `'MEDIO'`, `'ALTO'`. |

---

## 4. Arquitectura Modular en `src/gold/`

Se implementará una arquitectura desacoplada y tipada bajo la carpeta `src/gold/`:

```
src/gold/
├── __init__.py
├── contracts.py              # Esquemas de datos tipificados y reglas de validación
├── blocking.py               # Generación de bloques espaciales y pares candidatos
├── republications.py         # Detector de secuencias temporales de republicación
├── contradictions.py         # Extractor Regex/NLP de contradicciones ficha vs. texto
├── aggregator.py             # Agregación mensual por inmobiliaria (Pregunta 1)
├── quality.py                # Reporte automático de calidad gold_quality_report.json
└── build_gold.py             # Orquestador maestro Bronze -> Silver -> Gold
```

---

## 5. Estrategia de Cómputo y Optimización

Para procesar más de 1.2 millones de avisos y 2.19 millones de eventos sin superar el límite de memoria ni tiempos excesivos:
1. **Motor Vectorizado DuckDB:** Toda la generación de pares candidatos, joins temporales y agregaciones mensuales se ejecuta nativamente en C++ dentro de DuckDB mediante consultas SQL optimizadas con `COPY (...) TO '...parquet' (FORMAT PARQUET, COMPRESSION ZSTD)`.
2. **Control de Densidad en Bloques:** Para evitar que barrios hiperdensos (ej. Palermo en CABA con decenas de miles de departamentos) saturen los pares candidatos, la clave de bloqueo combinará:
   $$\text{Bloque} = \text{tipo\_operacion} \,\|\, \text{tipo\_propiedad} \,\|\, \text{provincia} \,\|\, \text{localidad} \,\|\, \text{banda\_superficie\_20m2} \,\|\, \text{ambientes}$$
3. **Regex Compilados para NLP:** Los extractores de texto operan mediante expresiones regulares de alto desempeño sobre cadenas sanitizadas.

---

## 6. Validación de Contrato y Aserciones de Calidad

Al finalizar la construcción, `quality.py` generará `data/3-gold/gold_quality_report.json` validando:
- $\text{Completitud de PKs en las 5 tablas} = 100\%$.
- $\text{Integridad Referencial}: \text{FKs hacia } silver\_avisos \text{ e } silver\_inmobiliarias = 100\%$.
- $\text{No Explosión Cuadrática}: \text{Total pares candidatos} \le 5 \times 10^6$.
- $\text{Consistencia de Fechas}: \text{dias\_transcurridos} \in [0, 30]$ en republicaciones.
- $\text{Exactitud de Pregunta 1}: \text{republico\_mas\_de\_5\_flag} \iff \text{republicaciones\_sospechosas} > 5$.

---

## 7. Entregables Proyectados para la Capa Gold

1. **Código Fuente:** Paquete modular [`src/gold/`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/src/gold/).
2. **Archivos de Datos:** 5 Parquets en `data/3-gold/` + `gold_quality_report.json`.
3. **Notebook Interactivo:** [`notebooks/03_modelado_gold.ipynb`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/notebooks/03_modelado_gold.ipynb) con análisis de deduplicación, republicaciones, contradicciones y respuesta a las preguntas gerenciales.
4. **Documentación:** Actualización de `ficha.md` con los hallazgos y métricas consolidadas.

