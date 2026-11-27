"""Esquema estrella de solo lectura sobre la capa Gold.

Patrón aplicado: Normalizer + Denormalizer (Konieczny, *Data Engineering Design Patterns*,
cap. 8, "Data Representation", figura 8-11). Las tablas Gold siguen siendo la fuente de
verdad, una por entidad (Normalizer). Encima se publica un modelo dimensional en estrella
(Denormalizer, variante *star schema*): tablas de hechos con medidas y claves, y dimensiones
de un solo nivel, sin subdimensiones.

Qué se materializa y qué no:
- Las dimensiones chicas (fecha, fuente, ubicación, inmobiliaria) son tablas dentro del
  archivo DuckDB: se calculan una vez por versión de Gold (Dataset Materializer, cap. 8).
- `dim_aviso` y los hechos son vistas sobre los Parquet de Gold. No se copian 1,2 M de
  avisos ni 3,9 M de pares, y Gold no cambia: E2 sigue leyendo `pares_candidatos`.

Salida: `data/3-gold/gold_estrella.duckdb` y `data/3-gold/gold_estrella_report.json`
(integridad referencial y unicidad de claves; es un control que no bloquea).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import duckdb

from src.utils.paths import get_gold_dir, get_project_root, get_silver_dir

SIN_DATO = "SIN_DATO"
NOMBRE_BASE = "gold_estrella.duckdb"
NOMBRE_REPORTE = "gold_estrella_report.json"

DIMENSIONES = ("dim_fecha", "dim_fuente", "dim_ubicacion", "dim_inmobiliaria", "dim_aviso")
HECHOS = ("fact_par_candidato", "fact_republicacion", "fact_contradiccion", "fact_inmobiliaria_mes")

# (hecho, columna FK, dimensión, clave de la dimensión). Las FK nulas no cuentan como huérfanas.
RELACIONES: Tuple[Tuple[str, str, str, str], ...] = (
    ("dim_aviso", "id_fuente", "dim_fuente", "id_fuente"),
    ("dim_aviso", "id_inmobiliaria", "dim_inmobiliaria", "id_inmobiliaria"),
    ("dim_aviso", "id_ubicacion", "dim_ubicacion", "id_ubicacion"),
    ("dim_aviso", "id_fecha_alta", "dim_fecha", "id_fecha"),
    ("dim_aviso", "id_fecha_baja", "dim_fecha", "id_fecha"),
    ("fact_par_candidato", "id_aviso_a", "dim_aviso", "id_aviso"),
    ("fact_par_candidato", "id_aviso_b", "dim_aviso", "id_aviso"),
    ("fact_par_candidato", "id_fuente_a", "dim_fuente", "id_fuente"),
    ("fact_par_candidato", "id_fuente_b", "dim_fuente", "id_fuente"),
    ("fact_par_candidato", "id_fecha_alta_reciente", "dim_fecha", "id_fecha"),
    ("fact_republicacion", "id_aviso", "dim_aviso", "id_aviso"),
    ("fact_republicacion", "id_inmobiliaria", "dim_inmobiliaria", "id_inmobiliaria"),
    ("fact_republicacion", "id_fecha_baja", "dim_fecha", "id_fecha"),
    ("fact_republicacion", "id_fecha_alta", "dim_fecha", "id_fecha"),
    ("fact_contradiccion", "id_aviso", "dim_aviso", "id_aviso"),
    ("fact_contradiccion", "id_inmobiliaria", "dim_inmobiliaria", "id_inmobiliaria"),
    ("fact_contradiccion", "id_fecha_alta_aviso", "dim_fecha", "id_fecha"),
    ("fact_inmobiliaria_mes", "id_inmobiliaria", "dim_inmobiliaria", "id_inmobiliaria"),
    ("fact_inmobiliaria_mes", "id_fecha_mes", "dim_fecha", "id_fecha"),
)

CLAVES: Tuple[Tuple[str, str], ...] = (
    ("dim_fecha", "id_fecha"),
    ("dim_fuente", "id_fuente"),
    ("dim_ubicacion", "id_ubicacion"),
    ("dim_inmobiliaria", "id_inmobiliaria"),
    ("dim_aviso", "id_aviso"),
    ("fact_par_candidato", "id_par"),
    ("fact_republicacion", "id_republicacion"),
    ("fact_contradiccion", "id_contradiccion"),
)


def ruta_estrella(gold_dir: Path | None = None) -> Path:
    return (gold_dir or get_gold_dir()) / NOMBRE_BASE


def _sql_macros() -> str:
    # Claves sustitutas deterministas: reconstruir la estrella da las mismas claves
    # (Keyed Idempotency, cap. 4). Los nulos van a un miembro "SIN_DATO" (miembro desconocido).
    return f"""
    CREATE MACRO fk_fecha(d) AS CAST(strftime(CAST(d AS DATE), '%Y%m%d') AS INTEGER);
    CREATE MACRO fk_inmobiliaria(x) AS COALESCE(NULLIF(TRIM(x), ''), '{SIN_DATO}');
    CREATE MACRO fk_ubicacion(p, l, b) AS md5(
        COALESCE(p, '{SIN_DATO}') || '|' || COALESCE(l, '{SIN_DATO}') || '|' || COALESCE(b, '{SIN_DATO}')
    );
    """


def _sql_dimensiones(gold: str, silver: str) -> str:
    avisos = f"read_parquet('{gold}/avisos_unificados.parquet')"
    repub = f"read_parquet('{gold}/eventos_republicacion.parquet')"
    inmob = f"read_parquet('{silver}/silver_inmobiliarias.parquet')"
    resumen = f"read_parquet('{gold}/resumen_inmobiliaria_mes.parquet')"
    return f"""
    -- dim_fuente: los tres caminos de ingreso, más cualquier valor inesperado que traiga Gold.
    CREATE TABLE dim_fuente AS
    WITH conocidas(id_fuente, nombre_fuente, canal_ingreso, formato_origen) AS (VALUES
        ('catalogo', 'Catálogo de avisos', 'Carga manual de la inmobiliaria', 'CSV'),
        ('feed', 'Feed de inmobiliarias', 'Integración automática (inmobiliarias grandes)', 'JSON mensual'),
        ('red_nea', 'Red regional NEA', 'Planillas de la red del NEA', 'Excel')
    )
    SELECT * FROM conocidas
    UNION ALL
    SELECT DISTINCT fuente_origen, fuente_origen, 'Sin descripción', 'Desconocido'
    FROM {avisos}
    WHERE fuente_origen IS NOT NULL AND fuente_origen NOT IN (SELECT id_fuente FROM conocidas);

    -- dim_fecha: calendario diario que cubre todas las fechas de avisos y republicaciones.
    CREATE TABLE dim_fecha AS
    WITH limites AS (
        SELECT
            LEAST(
                (SELECT MIN(fecha_alta) FROM {avisos}),
                (SELECT MIN(fecha_baja_anterior) FROM {repub})
            ) AS desde,
            GREATEST(
                (SELECT MAX(fecha_alta) FROM {avisos}),
                (SELECT MAX(fecha_baja) FROM {avisos}),
                (SELECT MAX(fecha_alta_nuevo) FROM {repub}),
                DATE '2026-07-31'
            ) AS hasta
    ),
    dias AS (
        SELECT CAST(unnest(generate_series(
            CAST(date_trunc('month', desde) AS TIMESTAMP), CAST(hasta AS TIMESTAMP), INTERVAL 1 DAY
        )) AS DATE) AS fecha
        FROM limites
    )
    SELECT
        fk_fecha(fecha) AS id_fecha,
        fecha,
        CAST(year(fecha) AS INTEGER) AS anio,
        CAST(quarter(fecha) AS INTEGER) AS trimestre,
        CAST(month(fecha) AS INTEGER) AS mes,
        strftime(fecha, '%Y-%m') AS anio_mes,
        CAST(day(fecha) AS INTEGER) AS dia,
        CAST(isodow(fecha) AS INTEGER) AS dia_semana_iso,
        CASE isodow(fecha) WHEN 1 THEN 'lunes' WHEN 2 THEN 'martes' WHEN 3 THEN 'miércoles'
             WHEN 4 THEN 'jueves' WHEN 5 THEN 'viernes' WHEN 6 THEN 'sábado' ELSE 'domingo' END AS nombre_dia,
        CAST(weekofyear(fecha) AS INTEGER) AS semana_iso,
        isodow(fecha) >= 6 AS es_fin_de_semana,
        fk_fecha(date_trunc('month', fecha)) AS id_fecha_inicio_mes,
        fecha <= DATE '2026-07-31' AS dentro_del_corte
    FROM dias;

    -- dim_ubicacion: combinaciones de provincia, localidad y barrio presentes en Gold.
    CREATE TABLE dim_ubicacion AS
    SELECT
        fk_ubicacion(provincia_norm, localidad_norm, barrio_norm) AS id_ubicacion,
        COALESCE(provincia_norm, '{SIN_DATO}') AS provincia,
        COALESCE(localidad_norm, '{SIN_DATO}') AS localidad,
        COALESCE(barrio_norm, '{SIN_DATO}') AS barrio,
        CASE
            WHEN provincia_norm IN ('Chaco', 'Corrientes') THEN 'NEA'
            WHEN provincia_norm = 'Capital Federal' OR provincia_norm LIKE 'Bs.As. G.B.A.%' THEN 'AMBA'
            WHEN provincia_norm IS NULL THEN '{SIN_DATO}'
            ELSE 'Resto del país'
        END AS region
    FROM {avisos}
    GROUP BY ALL;

    -- dim_inmobiliaria: padrón del CRM (SCD tipo 1: valores vigentes al corte). Se agregan las
    -- inmobiliarias que aparecen en Gold sin estar en el padrón y el miembro desconocido.
    CREATE TABLE dim_inmobiliaria AS
    WITH padron AS (
        SELECT
            id_inmobiliaria,
            razon_social,
            provincia AS provincia_inmobiliaria,
            zona,
            plan,
            tarifa_mensual_ars,
            CAST(fecha_alta AS DATE) AS fecha_alta_cliente,
            CAST(fecha_baja AS DATE) AS fecha_baja_cliente,
            fecha_baja IS NULL AS es_cliente_activo,
            plan IN ('Profesional', 'Premium') AS usa_crm,
            origen_sistema,
            TRUE AS en_padron_crm
        FROM {inmob}
        WHERE id_inmobiliaria IS NOT NULL
    ),
    fuera_padron AS (
        SELECT
            fk_inmobiliaria(id_inmobiliaria) AS id_inmobiliaria,
            MAX(razon_social_inmobiliaria) AS razon_social,
            NULL::VARCHAR AS provincia_inmobiliaria, NULL::VARCHAR AS zona,
            MAX(plan_inmobiliaria) AS plan,
            NULL::DOUBLE AS tarifa_mensual_ars,
            NULL::DATE AS fecha_alta_cliente, NULL::DATE AS fecha_baja_cliente,
            NULL::BOOLEAN AS es_cliente_activo,
            MAX(plan_inmobiliaria) IN ('Profesional', 'Premium') AS usa_crm,
            'Gold sin padrón' AS origen_sistema,
            FALSE AS en_padron_crm
        FROM {avisos}
        GROUP BY 1
        UNION
        SELECT fk_inmobiliaria(id_inmobiliaria), MAX(razon_social), NULL::VARCHAR, NULL::VARCHAR,
               MAX(plan), NULL::DOUBLE, NULL::DATE, NULL::DATE, NULL::BOOLEAN,
               MAX(plan) IN ('Profesional', 'Premium'), 'Gold sin padrón', FALSE
        FROM {resumen}
        GROUP BY 1
    )
    SELECT * FROM padron
    UNION ALL
    SELECT * FROM (
        SELECT DISTINCT ON (id_inmobiliaria) *
        FROM fuera_padron
        WHERE id_inmobiliaria NOT IN (SELECT id_inmobiliaria FROM padron)
        ORDER BY id_inmobiliaria, razon_social NULLS LAST
    );
    """


def _sql_vistas(gold: str) -> str:
    avisos = f"read_parquet('{gold}/avisos_unificados.parquet')"
    pares = f"read_parquet('{gold}/pares_candidatos.parquet')"
    repub = f"read_parquet('{gold}/eventos_republicacion.parquet')"
    contra = f"read_parquet('{gold}/flags_contradiccion.parquet')"
    resumen = f"read_parquet('{gold}/resumen_inmobiliaria_mes.parquet')"
    return f"""
    -- dim_aviso: un aviso con sus atributos. Los datos de la inmobiliaria y la ubicación
    -- se reemplazan por claves hacia sus dimensiones (dejan de repetirse en cada fila).
    CREATE VIEW dim_aviso AS
    SELECT
        surrogate_aviso_id AS id_aviso,
        id_origen,
        fuente_origen AS id_fuente,
        fk_inmobiliaria(id_inmobiliaria) AS id_inmobiliaria,
        fk_ubicacion(provincia_norm, localidad_norm, barrio_norm) AS id_ubicacion,
        fk_fecha(fecha_alta) AS id_fecha_alta,
        fk_fecha(fecha_baja) AS id_fecha_baja,
        tipo_propiedad,
        tipo_operacion,
        precio_usd_normalizado,
        superficie_total_m2,
        superficie_cubierta_m2,
        ambientes,
        dormitorios,
        latitud,
        longitud,
        direccion_limpia,
        titulo_limpio,
        descripcion_limpia,
        fecha_alta,
        fecha_baja,
        es_activo,
        id_bloque_espacial,
        id_grupo_propiedad,
        propiedad_canonica_flag,
        zona_decision
    FROM {avisos};

    -- fact_par_candidato: grano = par de avisos que podrían ser la misma propiedad.
    -- dim_aviso cumple dos roles (aviso A y aviso B). La fecha es la del alta más reciente
    -- del par: el momento en que el control se puede hacer.
    CREATE VIEW fact_par_candidato AS
    SELECT
        p.id_par,
        p.surrogate_aviso_a AS id_aviso_a,
        p.surrogate_aviso_b AS id_aviso_b,
        p.fuente_a AS id_fuente_a,
        p.fuente_b AS id_fuente_b,
        fk_fecha(GREATEST(a.fecha_alta, b.fecha_alta)) AS id_fecha_alta_reciente,
        p.es_cruce_interfuente,
        p.misma_inmobiliaria_flag,
        p.mismo_edificio_distinto_depto,
        p.es_terreno_lote_flag,
        p.zona_decision,
        p.distancia_metros,
        p.ratio_dif_precio,
        p.ratio_dif_superficie,
        p.dif_ambientes,
        p.similitud_titulo_jaccard,
        p.peso_evidencia,
        p.n_campos_comparables,
        p.score_similitud_global
    FROM {pares} p
    LEFT JOIN {avisos} a ON a.surrogate_aviso_id = p.surrogate_aviso_a
    LEFT JOIN {avisos} b ON b.surrogate_aviso_id = p.surrogate_aviso_b;

    -- fact_republicacion: grano = baja seguida de una nueva alta del mismo aviso.
    CREATE VIEW fact_republicacion AS
    SELECT
        id_republicacion,
        surrogate_aviso_id AS id_aviso,
        fuente_origen AS id_fuente,
        fk_inmobiliaria(id_inmobiliaria) AS id_inmobiliaria,
        fk_fecha(fecha_baja_anterior) AS id_fecha_baja,
        fk_fecha(fecha_alta_nuevo) AS id_fecha_alta,
        motivo_baja_declarado,
        moneda_historial,
        tipo_evidencia,
        dentro_ventana_30d,
        dias_transcurridos,
        precio_previo_baja,
        precio_alta_nuevo,
        pct_variacion_precio,
        evidencia_auditable
    FROM {repub};

    -- fact_contradiccion: grano = aviso × atributo con datos que se contradicen.
    CREATE VIEW fact_contradiccion AS
    SELECT
        c.id_contradiccion,
        c.surrogate_aviso_id AS id_aviso,
        c.fuente_origen AS id_fuente,
        fk_inmobiliaria(c.id_inmobiliaria) AS id_inmobiliaria,
        fk_fecha(a.fecha_alta) AS id_fecha_alta_aviso,
        c.tipo_contradiccion,
        c.campo_estructurado,
        c.nivel_severidad,
        c.requiere_revision_humana,
        c.valor_estructurado,
        c.valor_detectado_texto,
        c.fragmento_evidencia
    FROM {contra} c
    LEFT JOIN {avisos} a ON a.surrogate_aviso_id = c.surrogate_aviso_id;

    -- fact_inmobiliaria_mes: hecho agregado (inmobiliaria × mes). Razón social, provincia
    -- y plan salen de la fila: se consultan en dim_inmobiliaria.
    CREATE VIEW fact_inmobiliaria_mes AS
    SELECT
        fk_inmobiliaria(id_inmobiliaria) AS id_inmobiliaria,
        anio_mes,
        CAST(replace(anio_mes, '-', '') || '01' AS INTEGER) AS id_fecha_mes,
        total_avisos_activos,
        total_altas_mes,
        total_bajas_mes,
        republicaciones_mes,
        republicaciones_30d,
        republico_mas_de_5_flag,
        total_alertas_contradiccion,
        indice_calidad_catalogo,
        nivel_riesgo_sancion
    FROM {resumen};
    """


def verificar_estrella(con: duckdb.DuckDBPyConnection) -> Dict[str, Any]:
    """Controla filas, unicidad de claves e integridad referencial (FK huérfanas)."""
    filas = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in DIMENSIONES + HECHOS}
    duplicadas = {
        f"{t}.{k}": con.execute(f"SELECT COUNT(*) - COUNT(DISTINCT {k}) FROM {t}").fetchone()[0]
        for t, k in CLAVES
    }
    huerfanas: List[Dict[str, Any]] = []
    for hecho, fk, dim, pk in RELACIONES:
        # Se agrupa primero por valor de la FK: el anti-join compara pocas claves distintas
        # en lugar de cada fila (con 1,2 M avisos el NOT EXISTS directo agotaba 1 GB).
        n = con.execute(
            f"SELECT COALESCE(SUM(h.n), 0) FROM ("
            f"SELECT {fk} AS v, COUNT(*) AS n FROM {hecho} WHERE {fk} IS NOT NULL GROUP BY {fk}"
            f") h WHERE NOT EXISTS (SELECT 1 FROM {dim} d WHERE d.{pk} = h.v)"
        ).fetchone()[0]
        huerfanas.append({"tabla": hecho, "columna": fk, "referencia": f"{dim}.{pk}", "huerfanas": n})
    ok = all(v == 0 for v in duplicadas.values()) and all(h["huerfanas"] == 0 for h in huerfanas)
    return {
        "filas": filas,
        "claves_duplicadas": duplicadas,
        "integridad_referencial": huerfanas,
        "cumple_integridad": ok,
    }


def build_estrella(gold_dir: Path | None = None, silver_dir: Path | None = None,
                   db_path: Path | None = None, verificar: bool = True) -> Dict[str, Any]:
    """(Re)construye `gold_estrella.duckdb` a partir de los Parquet de Gold y Silver."""
    t0 = time.time()
    gold_dir = Path(gold_dir or get_gold_dir())
    silver_dir = Path(silver_dir or get_silver_dir())
    db_path = Path(db_path or ruta_estrella(gold_dir))
    if db_path.exists():
        db_path.unlink()

    gold = gold_dir.resolve().as_posix()
    silver = silver_dir.resolve().as_posix()
    # Mismos recursos que connect_analytics: si la verificación supera la memoria, vuelca a disco.
    temporal = get_project_root() / "artifacts" / "duckdb_tmp" / str(os.getpid())
    temporal.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), config={
        "memory_limit": os.environ.get("ODD_MEMORY_LIMIT", "1GB"),
        "threads": int(os.environ.get("ODD_THREADS", "2")),
        "temp_directory": temporal.as_posix(),
        "preserve_insertion_order": False,
    })
    try:
        con.execute(_sql_macros())
        con.execute(_sql_dimensiones(gold, silver))
        con.execute(_sql_vistas(gold))
        reporte: Dict[str, Any] = {
            "patron": "Normalizer + Denormalizer (esquema estrella), Konieczny cap. 8",
            "base": db_path.name,
            "dimensiones": list(DIMENSIONES),
            "hechos": list(HECHOS),
        }
        if verificar:
            reporte.update(verificar_estrella(con))
    finally:
        con.close()

    reporte["segundos"] = round(time.time() - t0, 2)
    (gold_dir / NOMBRE_REPORTE).write_text(json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8")
    return reporte


if __name__ == "__main__":
    print(json.dumps(build_estrella(), indent=2, ensure_ascii=False))
