# Contrato de Datos · Capa Gold (V1)

> **Ejecución local E1 (9 de noviembre de 2026):** los controles verifican estructura, claves y relaciones, no la exactitud de las coincidencias. Todas las sugerencias de pares quedan en `revision_humana`; no hay unificaciones automáticas habilitadas. `id_grupo_propiedad` es una agrupación heurística preliminar, no una identidad física validada. Los eventos de republicación se reconstruyen desde el historial de publicación: son la baja de un aviso seguida de una nueva alta del mismo código. Son un hecho registrado y no una infracción; en los datos actuales todos provienen del feed. Las republicaciones con otro código (misma propiedad, aviso distinto) no se detectan aún y dependen de corregir los pares candidatos. Ninguna alerta ni nivel de riesgo prueba una infracción.

El [análisis de fuentes](E1-ingenieria-datos/analisis-fuentes.md) y la [ejecución registrada](E1-ingenieria-datos/ejecucion-capas.md) describen la carga efectivamente inspeccionada y sus límites.

- **Cátedra:** Ciencia de Datos 2026
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)
- **Situación:** 9 · Avisos a unificar o corregir
- **Área:** Calidad del Catálogo (Properati)
- **Versión del Contrato:** 1.4.0 (ajusta el contrato a lo que cumplen los datos del 27/11/2026; los datos y el pipeline no cambian — ver [incumplimientos conocidos](#42-reglas-que-los-datos-todavía-no-cumplen))
- **Estado:** estructura, claves y relaciones verificadas automáticamente; hay reglas de dominio que los datos no cumplen y validación de negocio pendiente
- **Formato de Almacenamiento:** Apache Parquet (Compresión ZSTD) en `data/3-gold/`

> **Cómo leer las reglas.** "Garantía" es algo que el control automático verifica (sección 4.1). Las reglas marcadas **No se cumple** describen lo que debería pasar y cuántas filas lo incumplen: quien consume la tabla tiene que filtrarlas.

---

## 1. Alcance y Propósito del Contrato

El presente contrato de datos establece las especificaciones técnicas, semánticas y de calidad de los modelos analíticos consolidados en la **Capa Gold**. Estos modelos están optimizados para:
1. **Modelos de Machine Learning:** Resolución de Entidades (Entity Resolution) y Deduplicación sin explosión combinatoria.
2. **Detección de Patrones Temporales:** Identificación auditable de secuencias de republicación para el área legal y operativa.
3. **Auditoría de Integridad Textual:** Detección de inconsistencias entre la ficha estructurada y el **título**, mediante expresiones regulares. La descripción todavía no se analiza.
4. **Reportería Gerencial y Text-to-SQL:** Respuestas agregadas inmediatas a preguntas de negocio (en particular, la Pregunta 1 de gerencia).

---

## 2. Modelo Relacional de la Capa Gold

```mermaid
erDiagram
    SILVER_INMOBILIARIAS ||--o{ AVISOS_UNIFICADOS : "publica"
    SILVER_INMOBILIARIAS ||--o{ RESUMEN_INMOBILIARIA_MES : "consolida"
    AVISOS_UNIFICADOS ||--o{ PARES_CANDIDATOS : "aviso_A"
    AVISOS_UNIFICADOS ||--o{ PARES_CANDIDATOS : "aviso_B"
    AVISOS_UNIFICADOS ||--o{ EVENTOS_REPUBLICACION : "se republica"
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
        double peso_evidencia
        int n_campos_comparables
        boolean mismo_edificio_distinto_depto
        boolean es_terreno_lote_flag
        string zona_decision
    }

    EVENTOS_REPUBLICACION {
        string id_republicacion PK
        string id_inmobiliaria FK
        string surrogate_aviso_id FK
        date fecha_baja_anterior
        date fecha_alta_nuevo
        int dias_transcurridos
        boolean dentro_ventana_30d
        string motivo_baja_declarado
        string tipo_evidencia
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
        double total_altas_mes
        double total_bajas_mes
        int republicaciones_mes
        int republicaciones_30d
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
| `plan_inmobiliaria` | `VARCHAR` | SÍ | Plan comercial: `Básico`, `Profesional`, `Premium`. `Regional_NEA` queda reservado para inmobiliarias de la Red NEA sin coincidencia en el CRM (hoy ninguna). |
| `tipo_propiedad` | `VARCHAR` | NO | Dominio: `'departamento'`, `'casa'`, `'ph'`, `'terreno'`, `'cochera'`, `'local_comercial'`, `'otro'`. |
| `tipo_operacion` | `VARCHAR` | NO | Dominio: `'venta'`, `'alquiler'`, `'alquiler_temporal'`. |
| `precio_usd_normalizado` | `DOUBLE` | SÍ | $\ge 0.0$. Cotización ASOF Join aplicada para ARS. El valor 0 (23.690 avisos) significa sin precio. |
| `superficie_total_m2` | `DOUBLE` | SÍ | Debería ser $\ge 0.0$. **No se cumple** en 7 avisos. |
| `superficie_cubierta_m2` | `DOUBLE` | SÍ | Debería ser $\ge 0.0$. **No se cumple** en 15 avisos. Puede superar a la total (ver `flags_contradiccion`). |
| `ambientes` | `BIGINT` | SÍ | $\ge 1$. La Red NEA no lo informa. |
| `dormitorios` | `BIGINT` | SÍ | Debería ser $\ge 0$. **No se cumple** en 11 avisos. |
| `latitud` | `DOUBLE` | SÍ | Debería estar en $[-55.0, -21.0]$. **No se cumple** en 6.283 avisos. |
| `longitud` | `DOUBLE` | SÍ | Debería estar en $[-73.0, -53.0]$. **No se cumple** en 7.105 avisos. Entre ambas columnas hay 7.388 avisos fuera de rango; 6.278 tienen latitud y longitud invertidas. |
| `provincia_norm` | `VARCHAR` | SÍ | Provincia o zona **tal como viene de la fuente**, sin espacios en los extremos. No está unificada: conviven `Capital Federal`, `Bs.As. G.B.A. Zona Norte`, `Buenos Aires Costa Atlántica`, etc. |
| `localidad_norm` | `VARCHAR` | SÍ | Localidad o municipio, sin unificar entre fuentes. 10.545 avisos del feed traen el texto `NaN` en lugar de NULL. |
| `barrio_norm` | `VARCHAR` | SÍ | Barrio, solo en catálogo (una parte) y Red NEA. **El feed no lo informa.** |
| `direccion_limpia` | `VARCHAR` | SÍ | Dirección. Solo la trae la Red NEA. |
| `titulo_limpio` | `VARCHAR` | SÍ | Texto en minúsculas, sin HTML ni espacios repetidos. Los títulos del feed conservan comillas. La Red NEA no tiene título. |
| `descripcion_limpia` | `VARCHAR` | SÍ | Texto sin HTML ni espacios repetidos (en minúsculas en catálogo y feed). |
| `fecha_alta` | `DATE` | SÍ | $\le 2026-07-31$. |
| `fecha_baja` | `DATE` | SÍ | Puede ser posterior al corte del 31/07/2026. Debería ser $\ge \text{fecha\_alta}$: **No se cumple** en 5.453 avisos del feed republicados, donde guarda la baja anterior a la nueva alta. |
| `es_activo` | `BOOLEAN` | NO | `TRUE` si `fecha_alta` $\le$ 31/07/2026 y (`fecha_baja IS NULL` o `fecha_baja` > 31/07/2026). Hay 67.869 activos con una baja posterior al corte. **Limitación:** los 5.453 avisos republicados figuran inactivos aunque volvieron a publicarse. |
| `id_bloque_espacial` | `VARCHAR` | SÍ | Clave de celda espacial fina para blocking. |
| `id_grupo_propiedad` | `VARCHAR` | SÍ | Agrupación heurística preliminar, no una identidad física validada. Coinciden operación, tipo, zona, superficie redondeada y ambientes. Sin superficie, sin ambientes o con tipo `'otro'`, el aviso queda en un grupo propio. |
| `propiedad_canonica_flag` | `BOOLEAN` | NO | `TRUE` en un aviso por grupo: primero los activos y, entre ellos, el de alta más antigua. |
| `zona_decision` | `VARCHAR` | NO | Dominio: `'unificacion_automatica'`, `'revision_humana'`, `'no_unificar'`. Hoy no se usa `'unificacion_automatica'`. |

---

### 3.2. Tabla: `pares_candidatos`
- **Archivo:** `data/3-gold/pares_candidatos.parquet`
- **Grano:** 1 fila por par de avisos candidatos ($Aviso_A, Aviso_B$) que comparten bloque espacial y tipológico con superposición temporal, con evidencia comparable suficiente (`peso_evidencia >= 0.50`) y `score_similitud_global >= 0.70`.
- **Cobertura incompleta:** el bloque usa el barrio si existe y, si no, las coordenadas. Como el feed no informa barrio, no hay pares entre catálogo y feed cuando el catálogo sí lo informa (incluida Capital Federal). Tampoco hay pares entre la Red NEA y las otras fuentes.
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
| `misma_inmobiliaria_flag` | `BOOLEAN` | SÍ | `TRUE` si `id_inmobiliaria_a = id_inmobiliaria_b`. `FALSE` si son distintas o falta la de A; NULL si solo falta la de B (95.173 pares). |
| `distancia_metros` | `DOUBLE` | SÍ | Distancia geodésica Haversine ($\ge 0.0$). |
| `ratio_dif_precio` | `DOUBLE` | SÍ | $\in [0.0, 1.0]$. $|P_A - P_B| / \max(P_A, P_B)$. |
| `ratio_dif_superficie` | `DOUBLE` | SÍ | $\in [0.0, 0.15]$ por condición de tolerancia continua. NULL si algún aviso no informa superficie. |
| `dif_ambientes` | `BIGINT` | SÍ | $\in \{0, 1\}$. NULL si algún aviso no informa ambientes. |
| `similitud_titulo_jaccard` | `DOUBLE` | SÍ | $\in [0.0, 1.0]$. NULL si algún aviso no tiene título. |
| `score_similitud_global` | `DOUBLE` | NO | Promedio ponderado $\in [0.0, 1.0]$ **solo de los campos comparables** en ambos avisos. Pesos: superficie 0,30, precio 0,25, ambientes 0,15, distancia 0,15, título 0,15. Un dato faltante cuenta como "sin evidencia", nunca como coincidencia. |
| `peso_evidencia` | `DOUBLE` | NO | $\in [0.50, 1.0]$. Suma de los pesos de los campos que se pudieron comparar (1.0 = los cinco). Umbral mínimo provisorio: 0,50. |
| `n_campos_comparables` | `INTEGER` | NO | $\in [1, 5]$. Cantidad de campos que se pudieron comparar. |
| `mismo_edificio_distinto_depto` | `BOOLEAN` | NO | Pensado para marcar piso o departamento diferente. **No funciona todavía: es `FALSE` en todos los pares** (exige la misma dirección y compara números del título, y la única fuente con dirección no tiene título). |
| `es_terreno_lote_flag` | `BOOLEAN` | NO | `TRUE` si `tipo_propiedad IN ('terreno', 'lote')`. |
| `zona_decision` | `VARCHAR` | NO | Dominio: `'unificacion_automatica'`, `'revision_humana'`, `'descarte'`. Hoy todos los pares son `'revision_humana'`. **Garantía:** si `es_terreno_lote_flag` o `mismo_edificio_distinto_depto` $\rightarrow$ máximo permitido es `'revision_humana'`. |

---

### 3.3. Tabla: `eventos_republicacion`
- **Archivo:** `data/3-gold/eventos_republicacion.parquet`
- **Grano:** 1 fila por cada vez que un aviso se da de baja y vuelve a darse de alta con el mismo código (baja seguida de alta en el historial de publicación).
- **Clave Primaria:** `id_republicacion` (SHA-256 de `surrogate_aviso_id` + fecha de baja + fecha de alta).
- **Fuente:** `silver_historial_eventos` (altas y bajas; el precio previo sale del último precio informado antes de la baja). Un alta y una baja del mismo día se ordenan como alta → baja y no forman republicación.
- **Qué no es:** no compara avisos distintos. Dos avisos de una misma inmobiliaria con códigos diferentes no generan un evento aquí (ese caso es `tipo_evidencia = 'similitud_otro_codigo'`, todavía no implementado).

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `id_republicacion` | `VARCHAR` | NO | Hash SHA-256 único de la secuencia. |
| `id_inmobiliaria` | `VARCHAR` | SÍ | FK hacia `silver_inmobiliarias`; NULL si el aviso no informa inmobiliaria. |
| `nombre_inmobiliaria` | `VARCHAR` | SÍ | Nombre de la agencia. |
| `surrogate_aviso_id` | `VARCHAR` | NO | FK hacia `avisos_unificados`: el aviso que se dio de baja y volvió a subir. |
| `id_aviso_origen` | `VARCHAR` | NO | Código del aviso en su fuente. |
| `fuente_origen` | `VARCHAR` | NO | `'catalogo'`, `'feed'` o `'red_nea'`. |
| `fecha_baja_anterior` | `DATE` | NO | Fecha de la baja registrada. |
| `fecha_alta_nuevo` | `DATE` | NO | Fecha de la nueva alta (estrictamente posterior a la baja). |
| `dias_transcurridos` | `BIGINT` | NO | $\ge 1$. Sin tope: la ventana es una columna, no un filtro. |
| `dentro_ventana_30d` | `BOOLEAN` | NO | `TRUE` si `dias_transcurridos <= 30`. La ventana de 30 días es provisoria (ficha) y se puede reinterpretar. |
| `motivo_baja_declarado` | `VARCHAR` | SÍ | Motivo registrado en el historial; no demuestra intención. |
| `precio_previo_baja` | `DOUBLE` | SÍ | Último precio informado antes de la baja, en la moneda del historial. Hoy es NULL en todos los casos (los avisos ya estaban publicados antes de que empiece el registro). |
| `precio_alta_nuevo` | `DOUBLE` | SÍ | Precio de la nueva alta. |
| `moneda_historial` | `VARCHAR` | SÍ | Moneda del historial para `precio_alta_nuevo`. |
| `pct_variacion_precio` | `DOUBLE` | SÍ | Solo se calcula si hay precio previo y ambas monedas coinciden. |
| `tipo_evidencia` | `VARCHAR` | NO | Hoy siempre `'historial_mismo_codigo'`. |
| `evidencia_auditable` | `VARCHAR` | NO | Descripción de los hechos registrados para revisión; no es una conclusión de infracción. |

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
| `tipo_contradiccion` | `VARCHAR` | NO | Dominio: `'CONTRADICCION_AMBIENTES'`, `'CONTRADICCION_DORMITORIOS'`, `'SUPERFICIE_INCONSISTENTE'`, `'PRECIO_TEXTUAL_FALTANTE'`, `'CONTRADICCION_OPERACION'`. `'CONTRADICCION_SUPERFICIE'` está declarado en el código pero ningún detector lo genera. |
| `campo_estructurado` | `VARCHAR` | NO | Columna en la ficha (`ambientes`, `precio`, etc.). |
| `valor_estructurado` | `VARCHAR` | SÍ | Valor en la ficha estructurada. |
| `valor_detectado_texto` | `VARCHAR` | SÍ | Valor extraído del título con Regex. Excepciones: en `SUPERFICIE_INCONSISTENTE` es la superficie total de la ficha (compara dos campos, no usa texto) y en `CONTRADICCION_OPERACION` es el valor fijo `alquiler_temporal`. |
| `fragmento_evidencia` | `VARCHAR` | SÍ | Frase con el valor de la ficha y un recorte del título (hasta 20 caracteres a cada lado). En `SUPERFICIE_INCONSISTENTE` es una frase generada con ambas superficies. |
| `nivel_severidad` | `VARCHAR` | NO | Dominio: `'ALTA'`, `'MEDIA'`, `'BAJA'`. Hoy no se usa `'BAJA'`. |
| `requiere_revision_humana` | `BOOLEAN` | NO | `TRUE` si califica para intervención manual. |

---

### 3.5. Tabla: `resumen_inmobiliaria_mes`
- **Archivo:** `data/3-gold/resumen_inmobiliaria_mes.parquet`
- **Grano:** 1 fila por inmobiliaria y mes calendario (`id_inmobiliaria`, `anio_mes`) **con al menos un alta o una baja**. Los meses sin actividad no tienen fila.
- **Clave Primaria Compuesta:** (`id_inmobiliaria`, `anio_mes`).

| Nombre de Campo | Tipo de Dato | Nullable | Reglas de Validación / Dominio |
| :--- | :--- | :---: | :--- |
| `id_inmobiliaria` | `VARCHAR` | NO | FK hacia `silver_inmobiliarias` (**PK 1**). |
| `anio_mes` | `VARCHAR` | NO | Formato `'YYYY-MM'` (**PK 2**). |
| `razon_social` | `VARCHAR` | SÍ | Nombre de la inmobiliaria. |
| `provincia` | `VARCHAR` | SÍ | Provincia base. |
| `plan` | `VARCHAR` | SÍ | Plan comercial. |
| `total_avisos_activos` | `BIGINT` | NO | $\ge 0$. Avisos publicados al último día del mes (o al corte). No cuenta como activos a los republicados cuya baja anterior ya pasó. |
| `total_altas_mes` | `DOUBLE` | NO | $\ge 0$. Cantidad entera almacenada como decimal. |
| `total_bajas_mes` | `DOUBLE` | NO | $\ge 0$. Cantidad entera almacenada como decimal. |
| `republicaciones_mes` | `BIGINT` | NO | $\ge 0$. Avisos republicados cuya nueva alta cae en el mes (sin tope de días). |
| `republicaciones_30d` | `BIGINT` | NO | $\ge 0$. Subconjunto de `republicaciones_mes` con `dentro_ventana_30d`. |
| `republico_mas_de_5_flag` | `BOOLEAN` | NO | **Garantía contractual:** `republicaciones_mes > 5`. |
| `total_alertas_contradiccion` | `BIGINT` | NO | $\ge 0$. |
| `indice_calidad_catalogo` | `DOUBLE` | NO | $\in [0.0, 100.0]$. Puntaje heurístico sin validar, **no es un porcentaje de avisos limpios**: $100 - 100 \times (4 \cdot \text{republicaciones} + 2 \cdot \text{alertas}) / \max(\text{altas}, 1)$, recortado a 0. |
| `nivel_riesgo_sancion` | `VARCHAR` | NO | `'ALTO'` si `republicaciones_mes > 5`; si no, `'MEDIO'` con 2 o más republicaciones o 5 o más alertas; si no, `'BAJO'`. Regla provisoria sin política que la respalde: **no habilita sanciones**. |

---

## 4. Garantías de Calidad y Aserciones Verificables

### 4.1. Lo que verifica el control automático

Al ejecutar el pipeline Gold, el validador contractual `src/gold/quality.py` comprueba lo siguiente y detiene la ejecución si algo falla. Su resultado `cumple_contrato` cubre **solo estos puntos**, no todas las reglas de la sección 3:
1. **Completitud de Claves Primarias:** $100\%$ no nulas y únicas en las 5 tablas.
2. **Integridad Referencial:** $100\%$ de las FKs informadas resuelven contra `avisos_unificados` (avisos) y `silver_inmobiliarias` (inmobiliarias).
3. **Regla de Lotes (Zero-False-Positive):**
   $$\text{COUNT}(pares\_candidatos \text{ WHERE } zona\_decision = \text{'unificacion\_automatica'} \land es\_terreno\_lote\_flag = \text{TRUE}) = 0$$
4. **Regla de Mismo Edificio / Distinto Depto:**
   $$\text{COUNT}(pares\_candidatos \text{ WHERE } zona\_decision = \text{'unificacion\_automatica'} \land mismo\_edificio\_distinto\_depto = \text{TRUE}) = 0$$
5. **Orden temporal de Republicación:** $100\%$ de los registros de `eventos_republicacion` tienen `fecha_alta_nuevo` posterior a `fecha_baja_anterior` ($dias\_transcurridos \ge 1$) y `dentro_ventana_30d` coherente con los días.
6. **Consistencia de Pregunta 1:** $100\%$ de concordancia lógica entre `republico_mas_de_5_flag` y `republicaciones_mes > 5`.
7. **Evidencia de los pares:** $100\%$ de `pares_candidatos` tienen `peso_evidencia >= 0.50` y `score_similitud_global` entre 0 y 1.

Las garantías 3 y 4 se cumplen hoy de forma trivial: ningún par está en `'unificacion_automatica'` y `mismo_edificio_distinto_depto` nunca es `TRUE`.

### 4.2. Reglas que los datos todavía no cumplen

El control automático **no revisa** estas reglas. Conteos sobre el Gold del 27/11/2026 (1.186.296 avisos):

| Regla esperada en `avisos_unificados` | Avisos que no la cumplen | Qué hacer al consumir |
|---|---:|---|
| `fecha_baja` $\ge$ `fecha_alta` | 5.453 | No calcular duraciones; consultar `eventos_republicacion`. |
| Coordenadas dentro de Argentina | 7.388 (6.278 invertidas) | Filtrar por rango antes de medir distancias. |
| `superficie_total_m2` $\ge 0$ | 7 | Tratar como faltante. |
| `superficie_cubierta_m2` $\ge 0$ | 15 | Tratar como faltante. |
| `dormitorios` $\ge 0$ | 11 | Tratar como faltante. |
| Texto faltante como NULL en `localidad_norm` | 10.545 | Tratar `NaN` como NULL. |


---

## 5. Capa de Consumo: Esquema Estrella

Sobre las cinco tablas anteriores se publica un modelo dimensional de solo lectura en `data/3-gold/gold_estrella.duckdb`. Se arma como último paso de la capa Gold, o por separado con `python main.py --layer estrella`. Sigue el patrón Normalizer + Denormalizer en variante estrella (Konieczny, cap. 8).

- **Hechos:** `fact_par_candidato`, `fact_republicacion`, `fact_contradiccion`, `fact_inmobiliaria_mes`.
- **Dimensiones:** `dim_aviso`, `dim_inmobiliaria`, `dim_ubicacion`, `dim_fecha`, `dim_fuente`.
- **Garantías** (en `gold_estrella_report.json`): claves de dimensión y de hecho sin duplicados, y ninguna FK huérfana. Las FK nulas se reemplazan por el miembro `SIN_DATO`.
- Las tablas Parquet de las secciones anteriores siguen siendo la fuente de verdad. La estrella no las modifica.

El detalle de grano, claves, diagrama y decisiones está en [Modelo estrella sobre Gold](E1-ingenieria-datos/modelo-estrella.md).
