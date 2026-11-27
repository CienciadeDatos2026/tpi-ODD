# Modelo estrella sobre Gold

## Patrón aplicado

Konieczny, *Data Engineering Design Patterns*, cap. 8 ("Data Representation"):

- **Normalizer.** Las tablas Gold siguen siendo la fuente de verdad: una por entidad, con su grano y su clave ([contrato Gold](../contrato_datos_gold.md)).
- **Denormalizer, variante esquema estrella.** Encima de Gold se publica un modelo dimensional con tablas de hechos y dimensiones de un solo nivel, sin subdimensiones.

Es la combinación de la figura 8-11 del libro: un modelo normalizado como referencia privada y un modelo listo para consultar.

**Por qué se agrega.** El área necesita preguntar cosas como "¿qué inmobiliarias republicaron más de cinco avisos este mes?" o "¿qué contradicciones hay por región?". En Gold, esos datos estaban repetidos en varias tablas: razón social y plan en `avisos_unificados` y en `resumen_inmobiliaria_mes`, provincia y localidad en cada aviso, fechas sueltas. La estrella da una única forma de unir los datos (hecho → dimensión). Eso facilita el análisis y el asistente Text-to-SQL de la entrega 4.

**Qué no cambia.** Gold no se modifica. Los modelos de E2 siguen leyendo `pares_candidatos.parquet`.

## Cómo se construye

- Se arma al final de la capa Gold (`python main.py --layer gold`).
- Para rehacer solo la estrella sobre un Gold ya generado: `python main.py --layer estrella`.
- Código en [`src/gold/star_schema.py`](../../src/gold/star_schema.py) y pruebas en [`tests/test_estrella.py`](../../tests/test_estrella.py).

**Salidas** (locales, ignoradas por Git):
- `data/3-gold/gold_estrella.duckdb`: las dimensiones chicas como tablas (se calculan una vez por versión de Gold) y `dim_aviso` y los hechos como vistas sobre los Parquet, sin copiar datos.
- `data/3-gold/gold_estrella_report.json`: cantidad de filas, claves duplicadas y claves foráneas huérfanas. Es un control que no bloquea: avisa, pero no frena el pipeline.

```python
import duckdb
con = duckdb.connect("data/3-gold/gold_estrella.duckdb", read_only=True)
```

## Diagrama

```mermaid
erDiagram
    DIM_FECHA ||--o{ FACT_PAR_CANDIDATO : "alta más reciente"
    DIM_FECHA ||--o{ FACT_REPUBLICACION : "baja / nueva alta"
    DIM_FECHA ||--o{ FACT_CONTRADICCION : "alta del aviso"
    DIM_FECHA ||--o{ FACT_INMOBILIARIA_MES : "mes"
    DIM_AVISO ||--o{ FACT_PAR_CANDIDATO : "aviso A / aviso B"
    DIM_AVISO ||--o{ FACT_REPUBLICACION : "aviso"
    DIM_AVISO ||--o{ FACT_CONTRADICCION : "aviso"
    DIM_FUENTE ||--o{ FACT_PAR_CANDIDATO : "fuente A / fuente B"
    DIM_INMOBILIARIA ||--o{ FACT_REPUBLICACION : "publica"
    DIM_INMOBILIARIA ||--o{ FACT_CONTRADICCION : "publica"
    DIM_INMOBILIARIA ||--o{ FACT_INMOBILIARIA_MES : "resumen"
    DIM_FUENTE ||--o{ DIM_AVISO : "ingresa por"
    DIM_INMOBILIARIA ||--o{ DIM_AVISO : "publica"
    DIM_UBICACION ||--o{ DIM_AVISO : "está en"

    FACT_PAR_CANDIDATO {
        string id_par PK
        string id_aviso_a FK
        string id_aviso_b FK
        int id_fecha_alta_reciente FK
        double score_similitud_global
        double distancia_metros
        double ratio_dif_precio
    }
    FACT_REPUBLICACION {
        string id_republicacion PK
        string id_aviso FK
        string id_inmobiliaria FK
        int id_fecha_baja FK
        int id_fecha_alta FK
        bigint dias_transcurridos
        double pct_variacion_precio
    }
    FACT_CONTRADICCION {
        string id_contradiccion PK
        string id_aviso FK
        string id_inmobiliaria FK
        int id_fecha_alta_aviso FK
        string tipo_contradiccion
        string nivel_severidad
    }
    FACT_INMOBILIARIA_MES {
        string id_inmobiliaria FK
        int id_fecha_mes FK
        bigint republicaciones_mes
        bigint total_alertas_contradiccion
        double indice_calidad_catalogo
    }
    DIM_AVISO {
        string id_aviso PK
        string id_fuente FK
        string id_inmobiliaria FK
        string id_ubicacion FK
        string tipo_propiedad
        double precio_usd_normalizado
    }
    DIM_INMOBILIARIA {
        string id_inmobiliaria PK
        string razon_social
        string plan
        boolean usa_crm
    }
    DIM_UBICACION {
        string id_ubicacion PK
        string provincia
        string localidad
        string barrio
        string region
    }
    DIM_FECHA {
        int id_fecha PK
        date fecha
        string anio_mes
        int semana_iso
    }
    DIM_FUENTE {
        string id_fuente PK
        string nombre_fuente
        string canal_ingreso
    }
```

`dim_aviso` también aparece unida a otras dimensiones. Es un *outrigger* (dimensión que apunta a otra): se dejó así para no repetir en cada hecho la inmobiliaria y la ubicación del aviso.

## Grano de cada tabla

| Tabla | Tipo | Una fila por | Origen en Gold |
|---|---|---|---|
| `fact_par_candidato` | Hecho | Par de avisos candidato a ser la misma propiedad | `pares_candidatos` |
| `fact_republicacion` | Hecho | Baja seguida de una nueva alta del mismo aviso | `eventos_republicacion` |
| `fact_contradiccion` | Hecho | Aviso × atributo contradictorio | `flags_contradiccion` |
| `fact_inmobiliaria_mes` | Hecho agregado | Inmobiliaria × mes | `resumen_inmobiliaria_mes` (Dataset Materializer) |
| `dim_aviso` | Dimensión | Aviso | `avisos_unificados` |
| `dim_inmobiliaria` | Dimensión | Inmobiliaria | `silver_inmobiliarias`, más las que aparecen en Gold sin padrón |
| `dim_ubicacion` | Dimensión | Provincia × localidad × barrio | `avisos_unificados` |
| `dim_fecha` | Dimensión | Día | Calendario generado (de 2025-06 al 31/07/2026) |
| `dim_fuente` | Dimensión | Camino de ingreso | catálogo, feed, red NEA |

## Decisiones

- **Claves sustitutas deterministas.** La fecha va como `AAAAMMDD` y la ubicación como hash de provincia, localidad y barrio. Si la estrella se reconstruye, las claves son las mismas (Keyed Idempotency, cap. 4).
- **Miembro desconocido `SIN_DATO`.** Los avisos sin inmobiliaria o sin ubicación no quedan fuera de los JOIN: apuntan a un miembro explícito.
- **`dim_inmobiliaria` es SCD tipo 1:** guarda los valores vigentes al corte. Para un tipo 2, con historia del plan, haría falta la fecha de cada cambio de plan, y el CRM solo trae alta y baja del cliente. Las tarifas cambiaron en marzo de 2026, pero no hay registro de qué inmobiliaria cambió de plan ni cuándo.
- **`usa_crm`** se deriva del plan: Profesional y Premium incluyen el CRM, según la descripción de la organización.
- **`region`** (AMBA, NEA, resto del país) es una agrupación de la estrella para comparar el NEA con el resto. No está en Gold.
- **Fecha del par = alta más reciente de los dos avisos.** Es el momento en que el control de duplicados se puede hacer (ficha, sección "Momento de la predicción").
- **`fact_inmobiliaria_mes` no repite** razón social, provincia ni plan. Se leen de `dim_inmobiliaria`.

## Ejemplo: pregunta 1 de la gerencia

```sql
SELECT i.id_inmobiliaria, i.razon_social, i.plan, f.republicaciones_mes
FROM fact_inmobiliaria_mes f
JOIN dim_inmobiliaria i USING (id_inmobiliaria)
JOIN dim_fecha d ON d.id_fecha = f.id_fecha_mes
WHERE d.anio_mes = '2026-07' AND f.republicaciones_mes > 5
ORDER BY f.republicaciones_mes DESC;
```

Con el Gold del 27/11/2026, julio de 2026 no tiene inmobiliarias por encima de 5: el máximo es 3. Superan el umbral 1 inmobiliaria en marzo de 2026 y 4 en abril, con un máximo de 6 republicaciones. Para verlas, cambiar `anio_mes` en la consulta.

## Límites

- Las vistas leen los Parquet por ruta absoluta. El archivo `.duckdb` es local y se regenera con el pipeline; no se comparte.
- Las vistas usan las columnas del contrato vigente. Si Gold es de una versión anterior (por ejemplo, sin `peso_evidencia`), la construcción falla al crear la vista. Es intencional: avisa que hay que regenerar Gold.
- Las vistas de hechos que unen con `avisos_unificados` (pares y contradicciones) recalculan el JOIN en cada consulta. Con el volumen actual es aceptable en DuckDB. Si se vuelve lento, se pueden materializar.
