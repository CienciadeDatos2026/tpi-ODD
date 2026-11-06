# Plan de Modelado, Agregación y Calidad · Capa Gold (V1)

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del catálogo (Properati)
- **Rama Git:** `feat/capa-gold` (a partir de `feat/ingeniería-de-datos`)
- **Propósito:** Construir tablas agregadas, recortadas al alcance del problema y estructuradas específicamente para alimentar modelos de Machine Learning (Entity Resolution), tableros de supervisión y consultas analíticas / Text-to-SQL de gerencia, asegurando cumplimiento estricto de la consigna y de `ficha.md`.

---

## 1. El Problema de Datos y Objetivos de la Capa Gold

En la arquitectura medallón, la **Capa Gold (Agregado y Especializado)** transforma los datos limpios y conformados de la capa Silver en **modelos de consumo analítico y de aprendizaje automático**, asociados a un contrato de datos estricto.

Para la **Situación 9 ("Avisos a unificar o corregir")**, la capa Gold resuelve tres desafíos analíticos centrales definidos en la `ficha.md`:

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
        G2["pares_candidatos.parquet<br/>(Bloqueo fino anti-boundary effect + solapamiento temporal)"]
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

### Los Tres Retos Clave y sus Reglas Críticas:
1. **Resolución de Entidades (Deduplicación):** Comparar avisos de las tres fuentes (Catálogo nacional, Feed y Red NEA) para identificar la misma unidad física. Para procesar 1.2M de avisos sin colapsar en una explosión cuadrática ($1.2M \times 1.2M \approx 1.4 \times 10^{12}$ pares), se implementa **Bloqueo Inteligente sin efecto de borde (Anti-Boundary Effect)** con **solapamiento temporal de vigencia**.
2. **Detección de Secuencias de Republicación:** Identificar secuencias de baja y posterior alta de la **misma inmobiliaria** en $\le 30$ días, distinguiendo intentos de "resetear la antigüedad" (mismo precio) de motivos comerciales legítimos ($\Delta_P \ge 5\%$).
3. **Auditoría de Contradicciones Ficha vs. Texto:** Detectar inconsistencias directas entre atributos estructurados y texto libre (ambientes, dormitorios, superficies) y recuperar los precios mencionados en descripciones de avisos con `precio_faltante_flag = True`.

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
- **Grano:** 1 fila por aviso del catálogo conformado (alcance nacional: 1.205.245 filas).
- **Propósito:** Vista canónica enriquecida con datos de la inmobiliaria y campos listos para agrupar duplicados (`id_grupo_propiedad`, `propiedad_canonica_flag`). En V1 se pueblan con reglas base determinísticas para alimentar los modelos de ML en V2.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `surrogate_aviso_id` | VARCHAR | NO | Clave subrogada SHA-256 única del aviso (**PK**). |
| `id_origen` | VARCHAR | NO | Identificador en la fuente de origen. |
| `fuente_origen` | VARCHAR | NO | `'catalogo'`, `'feed'`, `'red_nea'`. |
| `id_inmobiliaria` | VARCHAR | SÍ | Clave foránea a `silver_inmobiliarias` (**FK**). |
| `razon_social_inmobiliaria` | VARCHAR | SÍ | Razón social de la inmobiliaria. |
| `plan_inmobiliaria` | VARCHAR | SÍ | Plan comercial (`Premium`, `Standard`, `Regional_NEA`, etc.). |
| `tipo_propiedad` | VARCHAR | NO | Vocabulario controlado (`departamento`, `casa`, `ph`, `terreno`, `cochera`, `local_comercial`, `otro`). |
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
| `fecha_baja` | DATE | SÍ | Fecha de retiro (o NULL si activo). |
| `es_activo` | BOOLEAN | NO | True si el aviso está vigente. |
| `id_bloque_espacial` | VARCHAR | SÍ | Clave de bloqueo geográfico fino. |
| `id_grupo_propiedad` | VARCHAR | SÍ | Identificador del cluster de unidad física única. |
| `propiedad_canonica_flag` | BOOLEAN | NO | True si este aviso es el elegido como representante canónico del grupo. |
| `zona_decision` | VARCHAR | NO | `'unificacion_automatica'`, `'revision_humana'`, `'no_unificar'`. |

---

### 3.2. Tabla 2: `pares_candidatos.parquet`
- **Grano:** 1 fila por par de avisos candidatos ($Aviso_A, Aviso_B$).
- **Propósito:** Reducir el espacio de búsqueda cuadrático evitando comparar avisos incompatibles.

#### Mejoras Técnicas Incorporadas (Ajustes 1, 2 y 3):

1. **Anti-Boundary Effect en Blocking:**
   - En lugar de bandas rígidas discretas de superficie (ej. `FLOOR(sup / 20)`) que separan artificialmente un aviso de $59\text{ m}^2$ y uno de $60\text{ m}^2$, el **JOIN exacto de bloqueo** se realiza por:
     $$\text{Blocking Key} = (\text{tipo\_operacion}, \text{tipo\_propiedad}, \text{provincia\_norm}, \text{localidad\_norm}, \text{celda\_espacial})$$
     donde $\text{celda\_espacial} = \text{COALESCE}(\text{barrio\_norm}, \text{round}(\text{lat}, 2) \,\|\, \text{'_'} \,\|\, \text{round}(\text{lon}, 2), \text{'SIN\_ZONA'})$.
   - La tolerancia de superficie y ambientes se aplica **como predicado continuo en el `WHERE / ON` de DuckDB**:
     $$\frac{|A.\text{superficie\_total\_m2} - B.\text{superficie\_total\_m2}|}{\max(A.\text{superficie\_total\_m2}, B.\text{superficie\_total\_m2})} \le 0.15 \quad \land \quad |A.\text{ambientes} - B.\text{ambientes}| \le 1$$
     garantizando que ninguna pareja con diferencia $\le 15\%$ quede excluida por bordes de bucket.

2. **Ventana Temporal de Solapamiento (Evitar duplicados diacrónicos):**
   - Según `ficha.md`, la unificación de duplicados aplica a avisos simultáneos o contemporáneos. No se comparan publicaciones con años de diferencia:
     $$A.\text{fecha\_alta} \le \text{COALESCE}(B.\text{fecha\_baja}, \text{'2026-07-31'}) \quad \land \quad B.\text{fecha\_alta} \le \text{COALESCE}(A.\text{fecha\_baja}, \text{'2026-07-31'})$$

3. **Reglas de Negocio Estrictas para la Decisión:**
   - **Regla Lotes/Terrenos:** Si `tipo_propiedad IN ('terreno', 'lote')`, el tope máximo es `'revision_humana'`. **NUNCA** `'unificacion_automatica'` (consigna explícita de `ficha.md`).
   - **Regla Unidades del Mismo Edificio:** Si comparten dirección/coordenadas pero se extrae piso/depto discrepante (ej. "3° A" vs. "5° B"), el tope es `'revision_humana'`.
   - **Par Ordenado:** $A.\text{surrogate\_aviso\_id} < B.\text{surrogate\_aviso\_id}$.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `id_par` | VARCHAR | NO | Clave SHA-256 (`id_A` + `id_B`) (**PK**). |
| `surrogate_aviso_a` | VARCHAR | NO | Clave subrogada aviso A (**FK**). |
| `surrogate_aviso_b` | VARCHAR | NO | Clave subrogada aviso B (**FK**). |
| `fuente_a` | VARCHAR | NO | Fuente del aviso A (`catalogo`, `feed`, `red_nea`). |
| `fuente_b` | VARCHAR | NO | Fuente del aviso B (`catalogo`, `feed`, `red_nea`). |
| `es_cruce_interfuente` | BOOLEAN | NO | True si provienen de fuentes distintas. |
| `misma_inmobiliaria_flag` | BOOLEAN | NO | True si pertenecen a la misma inmobiliaria. |
| `distancia_metros` | DOUBLE | SÍ | Distancia geodésica (Haversine) en metros si hay coordenadas. |
| `ratio_dif_precio` | DOUBLE | SÍ | $|P_A - P_B| / \max(P_A, P_B)$ en USD. |
| `ratio_dif_superficie` | DOUBLE | SÍ | $|S_A - S_B| / \max(S_A, S_B)$. |
| `dif_ambientes` | BIGINT | SÍ | $|Amb_A - Amb_B|$. |
| `similitud_titulo_jaccard` | DOUBLE | NO | Similitud de tokens de títulos limpios $[0.0 - 1.0]$. |
| `score_similitud_global` | DOUBLE | NO | Ponderación multicriterio de similitud $[0.0 - 1.0]$. |
| `mismo_edificio_distinto_depto` | BOOLEAN | NO | True si detecta piso/depto diferente en la misma dirección. |
| `es_terreno_lote_flag` | BOOLEAN | NO | True si es terreno o lote. |
| `zona_decision` | VARCHAR | NO | `'unificacion_automatica'`, `'revision_humana'`, `'descarte'`. |

---

### 3.3. Tabla 3: `eventos_republicacion.parquet`
- **Grano:** 1 fila por secuencia de baja $\rightarrow$ alta de la **misma inmobiliaria** sobre la misma unidad o unidad muy similar.
- **Criterio según consigna y ficha.md:**
  - Misma inmobiliaria: $A.\text{id\_inmobiliaria} = B.\text{id\_inmobiliaria}$.
  - Secuencia cronológica: $B.\text{fecha\_alta} \ge A.\text{fecha\_baja}$.
  - Ventana sospechosa: $0 \le \Delta_{\text{días}} \le 30$ días.
  - Mismo bloque físico y superficie con diferencia $\le 5\%$.

| Campo | Tipo | Nullable | Descripción |
| :--- | :--- | :---: | :--- |
| `id_republicacion` | VARCHAR | NO | Clave SHA-256 de la secuencia (**PK**). |
| `id_inmobiliaria` | VARCHAR | NO | Clave de la inmobiliaria (**FK**). |
| `nombre_inmobiliaria` | VARCHAR | SÍ | Nombre comercial de la inmobiliaria. |
| `surrogate_aviso_anterior` | VARCHAR | NO | Aviso previo dado de baja (**FK**). |
| `surrogate_aviso_nuevo` | VARCHAR | NO | Aviso nuevo dado de alta (**FK**). |
| `id_aviso_anterior_origen` | VARCHAR | NO | ID de origen del aviso anterior. |
| `id_aviso_nuevo_origen` | VARCHAR | NO | ID de origen del aviso nuevo. |
| `fecha_baja_anterior` | DATE | NO | Fecha de baja del aviso anterior. |
| `fecha_alta_nuevo` | DATE | NO | Fecha de alta del aviso nuevo. |
| `dias_transcurridos` | BIGINT | NO | Días entre baja y alta ($\le 30$). |
| `precio_anterior_usd` | DOUBLE | SÍ | Precio en USD del aviso anterior. |
| `precio_nuevo_usd` | DOUBLE | SÍ | Precio en USD del aviso nuevo. |
| `diferencia_precio_usd` | DOUBLE | SÍ | $P_{\text{nuevo}} - P_{\text{anterior}}$. |
| `pct_variacion_precio` | DOUBLE | SÍ | Variación porcentual del precio. |
| `motivo_baja_declarado` | VARCHAR | SÍ | Motivo de baja registrado en el historial (si existe). |
| `republicacion_sospechosa_flag` | BOOLEAN | NO | True si el precio y las características son idénticos ($|\Delta_P| \le 1\%$), indicando intento de aparentar novedad. |
| `motivo_legitimo_flag` | BOOLEAN | NO | True si hubo una baja/suba de precio real ($\ge 5\%$) o cambio justificado. |
| `evidencia_auditable` | VARCHAR | NO | Resumen en lenguaje natural de la evidencia (para el área legal). |

---

### 3.4. Tabla 4: `flags_contradiccion.parquet`
- **Grano:** 1 fila por atributo y aviso donde se detecta una contradicción entre la ficha estructurada y el texto (o entre campos físicos).
- **Tipologías de contradicción:**
  1. `CONTRADICCION_AMBIENTES`: Ficha declara $X$ ambientes, pero Regex en texto extrae $Y \ne X$ (ej. ficha=2, texto="3 ambientes").
  2. `CONTRADICCION_DORMITORIOS`: Ficha declara $X$ dormitorios, pero texto extrae $Y \ne X$.
  3. `CONTRADICCION_SUPERFICIE`: Ficha declara $X$ m², pero texto afirma $Y$ m² con discrepancia $> 10\%$.
  4. `SUPERFICIE_INCONSISTENTE`: Superficie cubierta declarada $>$ superficie total declarada.
  5. `PRECIO_TEXTUAL_FALTANTE`: Ficha tiene precio nulo, 0 o "Consultar" (`precio_faltante_flag = True`), pero el texto explicita un monto monetario concreto (ej. *"USD 85.000"*).
  6. `CONTRADICCION_OPERACION`: Ficha indica venta pero descripción dice "alquiler temporario".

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
- **Propósito:** Responder inmediatamente la **Pregunta 1 de la gerencia** (*"¿Qué inmobiliarias republicaron más de cinco avisos este mes?"*) y alimentar tableros de control.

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

## 4. Requisitos Formales de la Entrega 1

Para cumplir íntegramente la consigna de la Entrega 1, se incorporan tres componentes obligatorios:

### 4.1. Contrato Formal de Datos (`docs/contrato_datos_gold.md`)
Además del módulo ejecutable [`src/gold/contracts.py`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/src/gold/contracts.py), se publica un documento markdown formal en [`docs/contrato_datos_gold.md`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/docs/contrato_datos_gold.md) con:
- Especificación de grano y claves primarias/foráneas de cada tabla.
- Diccionario completo de datos y significado de cada columna.
- Garantías de calidad y aserciones matemáticas verificables.

### 4.2. Ejecución Completa con un Solo Comando (`main.py`)
Se implementa un punto de entrada en la raíz del proyecto ([`main.py`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/main.py)) que permite ejecutar el pipeline de ingeniería de datos completo de principio a fin:
```powershell
python main.py
```
El script encadena:
1. `Bronze`: Ingesta fidedigna y generación de manifiesto (`src/bronze/ingest_manager.py`).
2. `Silver`: Normalización, corrección de coordenadas, ASOF Join de divisas y calidad (`src/silver/transform_manager.py`).
3. `Gold`: Modelado analítico, blocking anti-boundary, detección de republicaciones, auditoría de contradicciones y agregaciones (`src/gold/build_gold.py`).
4. Verificación automática de aserciones de calidad en todas las capas.

### 4.3. Justificación de Escalabilidad a $100\times$
La arquitectura técnica está diseñada para escalar a **100 veces el volumen actual** (más de 120 millones de avisos) sin desbordamiento de memoria ni requerir clústeres distribuidos costosos:
- **DuckDB Vectorizado:** El motor procesa bloques en C++ utilizando memoria virtual y ejecución fuera de núcleo (*out-of-core streaming*).
- **Formato Parquet con compresión ZSTD:** Reduce el espacio en disco en más del 80% y permite lectura selectiva de columnas (*projection pushdown*) y filtros por partición (*predicate pushdown*).
- **Bloqueo Espacial Acotado:** La complejidad combinatoria se reduce de $O(N^2)$ global a $\sum O(n_b^2)$ donde $n_b$ es el tamaño de cada celda barrial, manteniendo el número de candidatos en una cota lineal respecto a la densidad poblacional.

---

## 5. Arquitectura Modular en `src/gold/`

```
src/gold/
├── __init__.py
├── contracts.py              # Esquemas de datos tipificados y reglas de validación
├── blocking.py               # Bloqueo fino espacial sin boundary effect y pares candidatos
├── republications.py         # Detector de secuencias de baja-alta (<= 30 días)
├── contradictions.py         # Extractor Regex/NLP de contradicciones ficha vs. texto
├── aggregator.py             # Agregación mensual por inmobiliaria (Pregunta 1)
├── quality.py                # Reporte automático de calidad gold_quality_report.json
└── build_gold.py             # Orquestador maestro de la capa Gold
```

---

## 6. Validación de Contrato y Aserciones de Calidad

Al finalizar la construcción, `quality.py` generará `data/3-gold/gold_quality_report.json` validando:
- $\text{Completitud de PKs en las 5 tablas} = 100\%$.
- $\text{Integridad Referencial}: \text{FKs hacia } silver\_avisos \text{ e } silver\_inmobiliarias = 100\%$.
- $\text{No Explosión Cuadrática}: \text{Total pares candidatos acotado a pares viables}$.
- $\text{Lotes y Terrenos}: \text{Count}(\text{zona\_decision} = \text{'unificacion\_automatica'} \land \text{tipo\_propiedad} = \text{'terreno'}) = 0$.
- $\text{Consistencia de Fechas}: \text{dias\_transcurridos} \in [0, 30]$ en republicaciones.
- $\text{Exactitud de Pregunta 1}: \text{republico\_mas\_de\_5\_flag} \iff \text{republicaciones\_sospechosas} > 5$.

---

## 7. Entregables Proyectados para la Capa Gold

1. **Código Fuente:** Paquete modular [`src/gold/`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/src/gold/) y orquestador [`main.py`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/main.py).
2. **Contrato de Datos:** [`docs/contrato_datos_gold.md`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/docs/contrato_datos_gold.md).
3. **Archivos de Datos:** 5 Parquets en `data/3-gold/` + `gold_quality_report.json`.
4. **Notebook Interactivo:** [`notebooks/03_modelado_gold.ipynb`](file:///c:/Users/usuario/OneDrive/Escritorio/Facu/tpi-ODD/notebooks/03_modelado_gold.ipynb) con análisis de deduplicación, republicaciones, contradicciones y respuesta a las preguntas gerenciales.
5. **Documentación:** Actualización de `ficha.md` con los hallazgos y métricas consolidadas.
