"""Orquestador principal de transformación y normalización Bronze -> Silver.

Aplica los normalizadores de coordenadas, fechas, divisas (ASOF Join), tipología y calidad,
consolidando el modelo nacional unificado de la capa Silver con alta performance en DuckDB.
"""

from pathlib import Path
from typing import Dict, Any, List
import hashlib
import json
import datetime
import duckdb
from src.utils.database import connect_analytics
import pandas as pd

from src.utils.paths import get_bronze_dir, get_silver_dir
from src.silver.normalizers.taxonomy import resolve_nea_agency, normalize_property_type
from src.silver.normalizers.dates import parse_universal_date
from src.silver.normalizers.numeric import parse_price_and_currency, parse_surface, parse_integer_count
from src.silver.normalizers.text import sanitize_text
from src.silver.normalizers.currency import ensure_exchange_rate_bronze
from src.silver.quality import generate_quality_report


def _hash_agency(contacto: str) -> str:
    """Genera hash determinístico para inmobiliarias de Red NEA."""
    h = hashlib.md5(contacto.strip().lower().encode("utf-8")).hexdigest()[:6].upper()
    return f"INM-NEA-{h}"


def transform_silver() -> Dict[str, Any]:
    """Ejecuta el pipeline de transformación completo hacia la capa Silver."""
    bronze_dir = get_bronze_dir()
    silver_dir = get_silver_dir()

    print("=== Iniciando Transformación Capa Silver ===")

    # 0. Asegurar serie de tipo de cambio
    print("-> 0. Verificando serie histórica de tipo de cambio...")
    ensure_exchange_rate_bronze()

    con = connect_analytics()
    con.execute("SET preserve_insertion_order = false;")

    # 1. Padrón Maestro de Inmobiliarias (CRM + Red NEA Sintéticas)
    print("-> 1. Normalizando padrón maestro de inmobiliarias...")
    inm_bronze_pq = (bronze_dir / "bronze_crm_inmobiliarias.parquet").as_posix()
    df_inm = con.execute(f"""
        SELECT 
            id_inmobiliaria,
            trim(razon_social) as razon_social,
            cuit,
            CASE 
                WHEN lower(provincia) LIKE '%buenos aires%' OR lower(provincia) LIKE '%caba%' OR lower(provincia) LIKE '%capital%' THEN 'Buenos Aires'
                WHEN lower(provincia) LIKE '%córdoba%' OR lower(provincia) LIKE '%cordoba%' THEN 'Córdoba'
                WHEN lower(provincia) LIKE '%santa fe%' THEN 'Santa Fe'
                WHEN lower(provincia) LIKE '%mendoza%' THEN 'Mendoza'
                WHEN lower(provincia) LIKE '%chaco%' THEN 'Chaco'
                WHEN lower(provincia) LIKE '%corrientes%' THEN 'Corrientes'
                ELSE trim(provincia)
            END as provincia,
            zona,
            plan,
            TRY_CAST(tarifa_mensual_ars AS DOUBLE) as tarifa_mensual_ars,
            TRY_CAST(fecha_alta AS DATE) as fecha_alta,
            TRY_CAST(fecha_baja AS DATE) as fecha_baja,
            'CRM' as origen_sistema
        FROM read_parquet('{inm_bronze_pq}')
    """).fetchdf()

    existing_inm_ids = set(df_inm["id_inmobiliaria"].dropna().unique())

    # Procesar Red NEA para agencias sintéticas y avisos
    print("-> 2. Procesando Red NEA (~2.5k filas)...")
    nea_bronze_path = bronze_dir / "bronze_red_nea.parquet"
    nea_rows = []
    synthetic_agencies = []

    if nea_bronze_path.exists():
        nea_source = pd.read_parquet(nea_bronze_path)
        for sheet in sorted(nea_source['_sheet_name'].unique()):
            df_s = nea_source.loc[nea_source['_sheet_name'].eq(sheet), [c for c in nea_source.columns if not c.startswith('_')]].copy()
            df_s.columns = [
                'codigo', 'fecha_publicacion', 'tipo', 'barrio_zona', 'direccion',
                'dormitorios', 'superficie', 'precio', 'moneda', 'contacto', 'observaciones'
            ]
            prov = "Chaco" if sheet == "Resistencia" else "Corrientes"

            for _, r in df_s.iterrows():
                code = str(r["codigo"]).strip() if pd.notna(r["codigo"]) else None
                if not code or code.lower() in ("none", "nan", ""):
                    continue

                contacto = str(r["contacto"]).strip() if pd.notna(r["contacto"]) else None
                id_inm, nom_inm = resolve_nea_agency(contacto)
                if id_inm not in existing_inm_ids:
                    existing_inm_ids.add(id_inm)
                    synthetic_agencies.append({
                        "id_inmobiliaria": id_inm,
                        "razon_social": nom_inm,
                        "cuit": None,
                        "provincia": prov,
                        "zona": sheet,
                        "plan": "Regional_NEA",
                        "tarifa_mensual_ars": None,
                        "fecha_alta": None,
                        "fecha_baja": None,
                        "origen_sistema": "red_nea"
                    })

                precio, moneda, p_faltante, p_negativo = parse_price_and_currency(r["precio"], r["moneda"])
                sup_tot, out_sup = parse_surface(r["superficie"])
                dorm, _ = parse_integer_count(r["dormitorios"])
                f_alta = parse_universal_date(r["fecha_publicacion"])
                desc_orig, desc_clean = sanitize_text(r["observaciones"])

                surr_id = hashlib.sha256(f"red_nea:{code}".encode("utf-8")).hexdigest()

                nea_rows.append({
                    "surrogate_aviso_id": surr_id,
                    "id_origen": code,
                    "fuente_origen": "red_nea",
                    "id_inmobiliaria": id_inm,
                    "nombre_inmobiliaria": nom_inm,
                    "tipo_propiedad": normalize_property_type(r["tipo"]),
                    "tipo_operacion": "venta",
                    "precio": precio,
                    "moneda": moneda,
                    "superficie_total_m2": sup_tot,
                    "superficie_cubierta_m2": None,
                    # Dormitorios no determina ambientes: no se imputa sin evidencia.
                    "ambientes": None,
                    "dormitorios": dorm,
                    "banios": None,
                    "latitud": None,
                    "longitud": None,
                    "pais": "Argentina",
                    "provincia_norm": prov,
                    "localidad_norm": sheet,
                    "barrio_norm": str(r["barrio_zona"]).strip().title() if pd.notna(r["barrio_zona"]) else None,
                    "direccion_limpia": str(r["direccion"]).strip().title() if pd.notna(r["direccion"]) else None,
                    "titulo_original": None,
                    "titulo_limpio": None,
                    "descripcion_original": desc_orig,
                    "descripcion_limpia": desc_clean,
                    "fecha_alta": f_alta,
                    "fecha_baja": None,
                    "es_activo": True,
                    "cantidad_fotos": None,
                    "apto_credito": None,
                    "coordenadas_invalidas_flag": True,
                    "superficie_inconsistente_flag": False,
                    "outlier_superficie_flag": out_sup,
                    "outlier_ambientes_flag": False,
                    "precio_faltante_flag": p_faltante,
                    "fecha_dudosa_flag": False
                })

    if synthetic_agencies:
        df_inm = pd.concat([df_inm, pd.DataFrame(synthetic_agencies)], ignore_index=True)

    df_inm.to_parquet(silver_dir / "silver_inmobiliarias.parquet", index=False)
    print(f"-> silver_inmobiliarias persistido ({len(df_inm)} inmobiliarias)")

    # Registrar Red NEA en DuckDB
    df_nea = pd.DataFrame(nea_rows)
    con.register("t_nea_clean", df_nea)

    # 3. Consolidación Nacional de Avisos (Catálogo + Feed + Red NEA) con ASOF Join
    print("-> 3. Conformando Catálogo (~992k), Feeds (~210k) y Red NEA con DuckDB...")
    cat_bronze_pq = (bronze_dir / "bronze_catalogo_avisos.parquet").as_posix()
    pub_bronze_pq = (bronze_dir / "bronze_crm_publicaciones.parquet").as_posix()
    feed_bronze_pq = (bronze_dir / "bronze_feed_inmobiliarias.parquet").as_posix()
    tc_pq = (bronze_dir / "bronze_tipo_cambio.parquet").as_posix()

    avisos_pq = (silver_dir / "silver_avisos.parquet").as_posix()
    quarantine_pq = (silver_dir / "silver_avisos_quarantine.parquet").as_posix()

    query_silver_avisos = f"""
        CREATE OR REPLACE TEMPORARY VIEW v_cat_clean AS
        WITH raw_cat AS (
            SELECT 
                c.id::VARCHAR as id_raw,
                c.property_type,
                c.operation_type,
                TRY_CAST(c.price AS DOUBLE) as price_num,
                c.price as price_raw,
                c.currency as curr_raw,
                TRY_CAST(c.surface_total AS DOUBLE) as sup_tot,
                TRY_CAST(c.surface_covered AS DOUBLE) as sup_cub,
                TRY_CAST(c.rooms AS BIGINT) as amb,
                TRY_CAST(c.bedrooms AS BIGINT) as dorm,
                TRY_CAST(c.bathrooms AS BIGINT) as ban,
                TRY_CAST(c.lat AS DOUBLE) as lat_raw,
                TRY_CAST(c.lon AS DOUBLE) as lon_raw,
                c.l1, c.l2, c.l3, c.l4, c.l5,
                c.title, c.description,
                TRY_CAST(c.start_date AS DATE) as start_d,
                CASE WHEN c.end_date LIKE '9999%' THEN NULL ELSE TRY_CAST(c.end_date AS DATE) END as end_d,
                p.id_inmobiliaria,
                TRY_CAST(p.cantidad_fotos AS BIGINT) as fotos,
                p.apto_credito
            FROM read_parquet('{cat_bronze_pq}') c
            LEFT JOIN read_parquet('{pub_bronze_pq}') p 
                ON c.id = p.id_aviso::VARCHAR
        )
        SELECT 
            sha256('catalogo:' || id_raw) as surrogate_aviso_id,
            id_raw as id_origen,
            'catalogo' as fuente_origen,
            id_inmobiliaria,
            NULL::VARCHAR as nombre_inmobiliaria,
            CASE 
                WHEN lower(property_type) IN ('departamento', 'depto', 'apartamento') THEN 'departamento'
                WHEN lower(property_type) IN ('casa', 'chalet') THEN 'casa'
                WHEN lower(property_type) IN ('ph') THEN 'ph'
                WHEN lower(property_type) IN ('terreno', 'lote') THEN 'terreno'
                WHEN lower(property_type) IN ('cochera', 'garage') THEN 'cochera'
                WHEN lower(property_type) IN ('local comercial', 'local', 'oficina') THEN 'local_comercial'
                ELSE 'otro'
            END as tipo_propiedad,
            CASE 
                WHEN lower(operation_type) IN ('venta', 'sell') THEN 'venta'
                WHEN lower(operation_type) IN ('alquiler', 'rent') THEN 'alquiler'
                WHEN lower(operation_type) IN ('alquiler temporal', 'temporal') THEN 'alquiler_temporal'
                ELSE 'otro'
            END as tipo_operacion,
            price_num as precio,
            UPPER(trim(curr_raw)) as moneda,
            sup_tot as superficie_total_m2,
            sup_cub as superficie_cubierta_m2,
            amb as ambientes,
            dorm as dormitorios,
            ban as banios,
            CASE 
                WHEN lat_raw < -50 AND lon_raw > -40 THEN lon_raw 
                ELSE lat_raw 
            END as latitud,
            CASE 
                WHEN lat_raw < -50 AND lon_raw > -40 THEN lat_raw 
                ELSE lon_raw 
            END as longitud,
            trim(l1) as pais,
            trim(l2) as provincia_norm,
            trim(l3) as localidad_norm,
            COALESCE(NULLIF(trim(l5), ''), CASE WHEN lower(trim(l2)) = 'capital federal' THEN trim(l3) END) as barrio_norm,
            NULL::VARCHAR as direccion_limpia,
            title as titulo_original,
            regexp_replace(regexp_replace(lower(title), '<[^>]+>', ' ', 'g'), '\\s+', ' ', 'g') as titulo_limpio,
            description as descripcion_original,
            regexp_replace(regexp_replace(lower(description), '<[^>]+>', ' ', 'g'), '\\s+', ' ', 'g') as descripcion_limpia,
            start_d as fecha_alta,
            end_d as fecha_baja,
            (start_d <= '2026-07-31'::DATE AND (end_d IS NULL OR end_d > '2026-07-31'::DATE)) as es_activo,
            fotos as cantidad_fotos,
            CASE WHEN upper(trim(apto_credito)) IN ('SI', 'S') THEN TRUE WHEN upper(trim(apto_credito)) IN ('NO', 'N') THEN FALSE ELSE NULL END as apto_credito,
            (
                (CASE WHEN lat_raw < -50 AND lon_raw > -40 THEN lon_raw ELSE lat_raw END NOT BETWEEN -55 AND -21)
                OR
                (CASE WHEN lat_raw < -50 AND lon_raw > -40 THEN lat_raw ELSE lon_raw END NOT BETWEEN -73 AND -53)
                OR lat_raw IS NULL OR lon_raw IS NULL
            ) as coordenadas_invalidas_flag,
            (sup_tot IS NOT NULL AND sup_cub IS NOT NULL AND sup_cub > sup_tot) as superficie_inconsistente_flag,
            (sup_tot < 5 OR sup_tot > 50000 OR sup_cub < 5 OR sup_cub > 50000) as outlier_superficie_flag,
            (amb > 20) as outlier_ambientes_flag,
            (price_num IS NULL OR price_num = 0) as precio_faltante_flag,
            (start_d > '2026-07-31'::DATE OR (end_d IS NOT NULL AND end_d < start_d)) as fecha_dudosa_flag
        FROM raw_cat;

        CREATE OR REPLACE TEMPORARY VIEW v_feed_clean AS
        WITH raw_feed AS (
            SELECT 
                codigo_feed::VARCHAR as id_raw,
                inmobiliaria.id::VARCHAR as inm_id,
                inmobiliaria.nombre::VARCHAR as inm_nom,
                operacion,
                tipo,
                TRY_CAST(precio.valor AS DOUBLE) as price_num,
                precio.moneda as curr_raw,
                TRY_CAST(caracteristicas.m2_totales AS DOUBLE) as sup_tot,
                TRY_CAST(caracteristicas.m2_cubiertos AS DOUBLE) as sup_cub,
                TRY_CAST(caracteristicas.ambientes AS BIGINT) as amb,
                TRY_CAST(caracteristicas.dormitorios AS BIGINT) as dorm,
                TRY_CAST(ubicacion.coordenadas[1] AS DOUBLE) as lat_raw,
                TRY_CAST(ubicacion.coordenadas[2] AS DOUBLE) as lon_raw,
                ubicacion.pais as pais_raw,
                ubicacion.provincia as prov_raw,
                trim(replace(ubicacion.localidad, '"', '')) as loc_raw,
                titulo::VARCHAR as tit_raw,
                descripcion::VARCHAR as desc_raw,
                TRY_CAST(fecha_publicacion AS DATE) as start_d,
                TRY_CAST(fecha_baja AS DATE) as end_d,
                TRY_CAST(fotos AS BIGINT) as fotos
            FROM read_parquet('{feed_bronze_pq}')
        )
        SELECT 
            sha256('feed:' || id_raw) as surrogate_aviso_id,
            id_raw as id_origen,
            'feed' as fuente_origen,
            inm_id as id_inmobiliaria,
            inm_nom as nombre_inmobiliaria,
            CASE 
                WHEN lower(tipo) IN ('departamento', 'depto', 'apartamento') THEN 'departamento'
                WHEN lower(tipo) IN ('casa', 'chalet') THEN 'casa'
                WHEN lower(tipo) IN ('ph') THEN 'ph'
                WHEN lower(tipo) IN ('terreno', 'lote') THEN 'terreno'
                WHEN lower(tipo) IN ('cochera', 'garage') THEN 'cochera'
                WHEN lower(tipo) IN ('local comercial', 'local', 'oficina') THEN 'local_comercial'
                ELSE 'otro'
            END as tipo_propiedad,
            CASE 
                WHEN lower(operacion) IN ('venta', 'sell') THEN 'venta'
                WHEN lower(operacion) IN ('alquiler', 'rent') THEN 'alquiler'
                WHEN lower(operacion) IN ('alquiler temporal', 'temporal') THEN 'alquiler_temporal'
                ELSE 'otro'
            END as tipo_operacion,
            price_num as precio,
            UPPER(trim(curr_raw)) as moneda,
            sup_tot as superficie_total_m2,
            sup_cub as superficie_cubierta_m2,
            amb as ambientes,
            dorm as dormitorios,
            NULL::BIGINT as banios,
            CASE 
                WHEN lat_raw < -50 AND lon_raw > -40 THEN lon_raw 
                ELSE lat_raw 
            END as latitud,
            CASE 
                WHEN lat_raw < -50 AND lon_raw > -40 THEN lat_raw 
                ELSE lon_raw 
            END as longitud,
            trim(pais_raw) as pais,
            trim(prov_raw) as provincia_norm,
            trim(loc_raw) as localidad_norm,
            NULL::VARCHAR as barrio_norm,
            NULL::VARCHAR as direccion_limpia,
            tit_raw as titulo_original,
            regexp_replace(regexp_replace(lower(tit_raw), '<[^>]+>', ' ', 'g'), '\\s+', ' ', 'g') as titulo_limpio,
            desc_raw as descripcion_original,
            regexp_replace(regexp_replace(lower(desc_raw), '<[^>]+>', ' ', 'g'), '\\s+', ' ', 'g') as descripcion_limpia,
            start_d as fecha_alta,
            end_d as fecha_baja,
            (start_d <= '2026-07-31'::DATE AND (end_d IS NULL OR end_d > '2026-07-31'::DATE)) as es_activo,
            fotos as cantidad_fotos,
            NULL::BOOLEAN as apto_credito,
            (
                (CASE WHEN lat_raw < -50 AND lon_raw > -40 THEN lon_raw ELSE lat_raw END NOT BETWEEN -55 AND -21)
                OR
                (CASE WHEN lat_raw < -50 AND lon_raw > -40 THEN lat_raw ELSE lon_raw END NOT BETWEEN -73 AND -53)
                OR lat_raw IS NULL OR lon_raw IS NULL
            ) as coordenadas_invalidas_flag,
            (sup_tot IS NOT NULL AND sup_cub IS NOT NULL AND sup_cub > sup_tot) as superficie_inconsistente_flag,
            (sup_tot < 5 OR sup_tot > 50000 OR sup_cub < 5 OR sup_cub > 50000) as outlier_superficie_flag,
            (amb > 20) as outlier_ambientes_flag,
            (price_num IS NULL OR price_num = 0) as precio_faltante_flag,
            (start_d > '2026-07-31'::DATE OR (end_d IS NOT NULL AND end_d < start_d)) as fecha_dudosa_flag
        FROM raw_feed;

        CREATE OR REPLACE TEMPORARY VIEW v_all_avisos_raw AS
        SELECT * FROM v_cat_clean
        UNION ALL BY NAME
        SELECT * FROM v_feed_clean
        UNION ALL BY NAME
        SELECT * FROM t_nea_clean;
    """
    con.execute(query_silver_avisos)

    # Quarantining: Registros con ID nulo o precio estrictamente negativo (< 0)
    print("-> 4. Aislando registros corruptos a silver_avisos_quarantine...")
    con.execute(f"""
        COPY (
            SELECT 
                surrogate_aviso_id,
                fuente_origen,
                id_origen,
                to_json(v) as raw_record_json,
                CASE 
                    WHEN id_origen IS NULL THEN 'ID_ORIGEN_NULO'
                    WHEN precio < 0 THEN 'PRECIO_NEGATIVO'
                    WHEN pais IS NOT NULL AND lower(trim(pais)) != 'argentina' THEN 'FUERA_ALCANCE_NACIONAL'
                    ELSE 'DESCONOCIDO'
                END as quarantine_reason,
                '{datetime.datetime.now().isoformat()}' as quarantine_timestamp
            FROM v_all_avisos_raw v
            WHERE id_origen IS NULL OR precio < 0
               OR (pais IS NOT NULL AND lower(trim(pais)) != 'argentina')
        ) TO '{quarantine_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """)
    n_quar = con.execute(f"SELECT COUNT(*) FROM read_parquet('{quarantine_pq}')").fetchone()[0]
    print(f"-> silver_avisos_quarantine persistido ({n_quar:,} registros)")

    # ASOF Join para normalización cambiaria a USD y persistencia de silver_avisos
    print("-> 5. Calculando conversión cambiaria ASOF Join y persistiendo silver_avisos...")
    con.execute(f"""
        COPY (
            SELECT 
                a.surrogate_aviso_id,
                a.id_origen,
                a.fuente_origen,
                a.id_inmobiliaria,
                a.nombre_inmobiliaria,
                a.tipo_propiedad,
                a.tipo_operacion,
                a.precio,
                a.moneda,
                CASE 
                    WHEN a.moneda = 'USD' THEN a.precio
                    WHEN a.moneda = 'ARS' AND a.precio IS NOT NULL AND tc.tipo_cambio_usd IS NOT NULL AND tc.tipo_cambio_usd > 0
                         THEN ROUND(a.precio / tc.tipo_cambio_usd, 2)
                    ELSE NULL 
                END AS precio_usd_normalizado,
                a.superficie_total_m2,
                a.superficie_cubierta_m2,
                a.ambientes,
                a.dormitorios,
                a.banios,
                a.latitud,
                a.longitud,
                a.pais,
                a.provincia_norm,
                a.localidad_norm,
                a.barrio_norm,
                a.direccion_limpia,
                a.titulo_original,
                a.titulo_limpio,
                a.descripcion_original,
                a.descripcion_limpia,
                a.fecha_alta,
                a.fecha_baja,
                a.es_activo,
                a.cantidad_fotos,
                a.apto_credito,
                a.coordenadas_invalidas_flag,
                a.superficie_inconsistente_flag,
                a.outlier_superficie_flag,
                a.outlier_ambientes_flag,
                a.precio_faltante_flag,
                a.fecha_dudosa_flag
            FROM (
                SELECT * FROM v_all_avisos_raw
                WHERE id_origen IS NOT NULL AND (precio IS NULL OR precio >= 0)
                  AND (pais IS NULL OR lower(trim(pais)) = 'argentina')
            ) a
            ASOF LEFT JOIN (SELECT fecha, tipo_cambio_usd FROM read_parquet('{tc_pq}') ORDER BY fecha) tc
                ON a.fecha_alta >= tc.fecha
        ) TO '{avisos_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """)
    n_avisos = con.execute(f"SELECT COUNT(*) FROM read_parquet('{avisos_pq}')").fetchone()[0]
    print(f"-> silver_avisos persistido ({n_avisos:,} avisos conformados)")

    # 4. Historial de Eventos (2.19M filas)
    print("-> 6. Normalizando historial de eventos con DuckDB (2.19M filas)...")
    hist_bronze_pq = (bronze_dir / "bronze_historial_publicacion.parquet").as_posix()
    hist_pq = (silver_dir / "silver_historial_eventos.parquet").as_posix()

    con.execute(f"""
        COPY (
            WITH raw_h AS (
                SELECT 
                    id_evento::VARCHAR as id_evento,
                    trim(id_aviso)::VARCHAR as id_aviso,
                    lower(trim(tipo_evento)) as tipo_evento,
                    precio_anterior as p_ant_raw,
                    precio_nuevo as p_nue_raw,
                    upper(trim(moneda)) as moneda,
                    trim(motivo_baja) as motivo_baja,
                    replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(
                        lower(fecha),
                        '-ene-', '-01-'),
                        '-feb-', '-02-'),
                        '-mar-', '-03-'),
                        '-abr-', '-04-'),
                        '-may-', '-05-'),
                        '-jun-', '-06-'),
                        '-jul-', '-07-'),
                        '-ago-', '-08-'),
                        '-sep-', '-09-'),
                        '-set-', '-09-'),
                        '-oct-', '-10-'),
                        '-nov-', '-11-'),
                        '-dic-', '-12-'
                    ) as f_trans
                FROM read_parquet('{hist_bronze_pq}')
            )
            SELECT 
                id_evento,
                sha256(
                    CASE 
                        WHEN id_aviso LIKE 'FD-%' THEN 'feed:'
                        WHEN id_aviso LIKE 'NEA-%' THEN 'red_nea:'
                        ELSE 'catalogo:'
                    END || id_aviso
                ) as surrogate_aviso_id,
                id_aviso as id_aviso_origen,
                COALESCE(
                    TRY_CAST(f_trans AS DATE),
                    TRY_STRPTIME(f_trans, '%d/%m/%Y'),
                    TRY_STRPTIME(f_trans, '%d-%m-%Y'),
                    TRY_STRPTIME(f_trans, '%Y-%m-%d')
                ) as fecha_evento,
                tipo_evento,
                COALESCE(TRY_CAST(p_ant_raw AS DOUBLE), TRY_CAST(replace(replace(p_ant_raw, '.', ''), ',', '.') AS DOUBLE)) as precio_anterior,
                COALESCE(TRY_CAST(p_nue_raw AS DOUBLE), TRY_CAST(replace(replace(p_nue_raw, '.', ''), ',', '.') AS DOUBLE)) as precio_nuevo,
                moneda,
                motivo_baja
            FROM raw_h
        ) TO '{hist_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """)
    n_hist = con.execute(f"SELECT COUNT(*) FROM read_parquet('{hist_pq}')").fetchone()[0]
    print(f"-> silver_historial_eventos persistido ({n_hist:,} eventos)")

    # 5. Captaciones CRM (~476k filas)
    print("-> 7. Normalizando captaciones CRM con DuckDB (~476k filas)...")
    cap_bronze_pq = (bronze_dir / "bronze_crm_captaciones.parquet").as_posix()
    cap_pq = (silver_dir / "silver_captaciones.parquet").as_posix()

    con.execute(f"""
        COPY (
            SELECT 
                id_captacion::VARCHAR as id_captacion,
                sha256('catalogo:' || trim(id_aviso::VARCHAR)) as surrogate_aviso_id,
                id_inmobiliaria::VARCHAR as id_inmobiliaria,
                TRY_CAST(fecha_captacion AS DATE) as fecha_captacion,
                COALESCE(TRY_CAST(precio_pedido_dueno AS DOUBLE), TRY_CAST(replace(replace(precio_pedido_dueno, '.', ''), ',', '.') AS DOUBLE)) as precio_pedido_dueno,
                COALESCE(TRY_CAST(tasacion AS DOUBLE), TRY_CAST(replace(replace(tasacion, '.', ''), ',', '.') AS DOUBLE)) as tasacion,
                upper(trim(moneda)) as moneda,
                lower(trim(tipo_contrato)) as tipo_contrato
            FROM read_parquet('{cap_bronze_pq}')
        ) TO '{cap_pq}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1);
    """)
    n_cap = con.execute(f"SELECT COUNT(*) FROM read_parquet('{cap_pq}')").fetchone()[0]
    print(f"-> silver_captaciones persistido ({n_cap:,} captaciones)")

    # Reclamos: evidencia posterior, separada de las variables del detector al alta.
    reclamos_bronze = bronze_dir / 'bronze_reclamos.parquet'
    if reclamos_bronze.exists():
        reclamos_out = (silver_dir / 'silver_reclamos.parquet').as_posix()
        con.execute(f"""
            COPY (
                SELECT trim(id_reclamo) AS id_reclamo,
                       trim(id_inmobiliaria) AS id_inmobiliaria,
                       TRY_CAST(fecha AS DATE) AS fecha_reclamo,
                       lower(trim(canal)) AS canal,
                       lower(trim(categoria)) AS categoria,
                       texto AS texto_original,
                       lower(trim(prioridad_asignada)) AS prioridad_asignada,
                       TRY_CAST(fecha_resolucion AS DATE) AS fecha_resolucion,
                       date_diff('day', TRY_CAST(fecha AS DATE), TRY_CAST(fecha_resolucion AS DATE)) AS dias_hasta_resolucion,
                       (TRY_CAST(fecha_resolucion AS DATE) < TRY_CAST(fecha AS DATE)) AS fecha_resolucion_inconsistente_flag,
                       _source_file, _batch_id, _record_hash
                FROM read_parquet('{reclamos_bronze.as_posix()}')
            ) TO '{reclamos_out}' (FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 1)
        """)

    # 6. Reporte de Calidad
    print("-> 8. Generando silver_quality_report.json...")
    report = generate_quality_report(silver_dir, silver_dir / "silver_quality_report.json")
    if not report['garantias_calidad']['cumple_controles_tecnicos']:
        raise ValueError('Fallaron controles técnicos Silver; consultar silver_quality_report.json.')
    print("=== Transformación Capa Silver Finalizada con Éxito ===")

    con.close()
    return report


if __name__ == "__main__":
    rep = transform_silver()
    print(json.dumps(rep, indent=2))
