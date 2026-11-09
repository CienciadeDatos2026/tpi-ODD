"""Genera el notebook E1 de Silver a partir de su plantilla explicativa."""
import json
from pathlib import Path


def build_silver_notebook():
    nb = {'cells': [{'cell_type': 'markdown',
                'metadata': {},
                'source': ['# Normalización, Limpieza y Conformado · Capa Silver (V1)\n',
                           '\n',
                           '- **Cátedra:** Ciencia de Datos 2026\n',
                           "- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9)\n",
                           '- **Situación:** 9 · Avisos a unificar o corregir\n',
                           '- **Área:** Calidad del catálogo (Properati)\n',
                           '- **Propósito:** Estandarizar tipos de datos, limpiar inconsistencias operativas '
                           '(inversión de coordenadas, fechas mixtas/centinela, formatos latinos de precios), '
                           'unificar los esquemas dispares (`catalogo_avisos`, `feed_inmobiliarias`, `red_nea`) '
                           'bajo un modelo canónico común (`silver_avisos`), incorporar la conversión cambiaria '
                           'diaria (ASOF Join con serie oficial ARS/USD), conformar el padrón de inmobiliarias y '
                           'tablas de soporte (`historial_eventos`, `captaciones`), y generar el reporte '
                           'automático de calidad de datos (`silver_quality_report.json`).']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 1. Configuración del Entorno y Librerías\n',
                           '\n',
                           'Aseguramos la inclusión del paquete `src` en el `sys.path` y cargamos los motores de '
                           'cómputo analítico (DuckDB, Pandas, PyArrow, Polars).']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['import sys\n',
                           'from pathlib import Path\n',
                           '\n',
                           'import sys\n',
                           'from pathlib import Path\n',
                           '\n',
                           'ROOT_DIR = next((p for p in (Path.cwd().resolve(), *Path.cwd().resolve().parents)\n',
                           '                 if (p / "main.py").is_file() and (p / "src").is_dir()), None)\n',
                           'if ROOT_DIR is None:\n',
                           '    raise RuntimeError("No se encontró la raíz de tpi-ODD.")\n',
                           'if str(ROOT_DIR) not in sys.path:\n',
                           '    sys.path.insert(0, str(ROOT_DIR))\n',
                           'from src.utils.database import connect_analytics\n',
                           '\n',
                           '\n',
                           'import duckdb\n',
                           'import pandas as pd\n',
                           'import pyarrow as pa\n',
                           'import polars as pl\n',
                           'import json\n',
                           '\n',
                           'from src.utils.paths import get_bronze_dir, get_silver_dir\n',
                           'from src.silver.normalizers.geo import correct_coordinates, normalize_province\n',
                           'from src.silver.normalizers.dates import parse_universal_date, '
                           'resolve_publication_dates\n',
                           'from src.silver.normalizers.numeric import parse_price_and_currency, parse_surface, '
                           'parse_integer_count\n',
                           'from src.silver.normalizers.taxonomy import normalize_property_type, '
                           'normalize_operation_type, resolve_nea_agency\n',
                           'from src.silver.normalizers.text import sanitize_text\n',
                           '\n',
                           'print(f"DuckDB version: {duckdb.__version__}")\n',
                           'print(f"Pandas version: {pd.__version__}")\n',
                           'print(f"Raíz del proyecto: {ROOT_DIR}")\n',
                           'print(f"Directorio Bronze: {get_bronze_dir()}")\n',
                           'print(f"Directorio Silver: {get_silver_dir()}")']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 2. Inspección de Insumos Bronze y Serie de Tipo de Cambio\n',
                           '\n',
                           'Verificamos que las tablas Bronze y la serie de tipo de cambio oficial diario '
                           '(`bronze_tipo_cambio.parquet`) estén disponibles.']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['con = connect_analytics()\n',
                           'bronze_dir = get_bronze_dir()\n',
                           '\n',
                           'tc_pq = bronze_dir / "bronze_tipo_cambio.parquet"\n',
                           'print("=== Serie Diaria de Tipo de Cambio (Oficial ARS/USD) ===")\n',
                           'df_tc_sample = con.execute(f"""\n',
                           '    SELECT \n',
                           '        MIN(fecha) as fecha_minima,\n',
                           '        MAX(fecha) as fecha_maxima,\n',
                           '        COUNT(*) as total_cotizaciones,\n',
                           '        AVG(tipo_cambio_usd) as tc_promedio,\n',
                           '        MIN(tipo_cambio_usd) as tc_minimo,\n',
                           '        MAX(tipo_cambio_usd) as tc_maximo\n',
                           "    FROM read_parquet('{tc_pq.as_posix()}')\n",
                           '""").df()\n',
                           'display(df_tc_sample)\n',
                           '\n',
                           'print("\\nÚltimos 5 registros de tipo de cambio:")\n',
                           'display(con.execute(f"SELECT * FROM read_parquet(\'{tc_pq.as_posix()}\') ORDER BY '
                           'fecha DESC LIMIT 5").df())']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 3. Demostración Interactiva de Normalizadores Modulares\n',
                           '\n',
                           'A continuación evaluamos individualmente los módulos de normalización desarrollados '
                           'en `src/silver/normalizers/` para resolver las fallas de calidad identificadas en el '
                           'EDA inicial:\n',
                           '\n',
                           '1. **Geográfico (`geo.py`):** Inversión de coordenadas (latitud ~-58 y longitud ~-34 '
                           'intercambiadas fuera del bounding box argentino).\n',
                           '2. **Fechas (`dates.py`):** Manejo de formatos heterogéneos (ISO, español abreviado '
                           '`19-jun-2025`, latino `DD/MM/YYYY`) y centinela `9999-12-31` como aviso activo.\n',
                           '3. **Numérico (`numeric.py`):** Conversión de strings de precios con puntos y comas '
                           'latinas (`$ 249.600.000` / `200.588,93`), detección de precios faltantes sin '
                           'descarte (`precio_faltante_flag=True`) y detección de negativos para cuarentena.\n',
                           '4. **Taxonomía (`taxonomy.py`):** Mapeo de tipologías no estándar a categorías '
                           'canónicas y generación determinística de agencias sintéticas para Red NEA '
                           '(`INM-NEA-`).']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['# 1. Demostración Geo: Inversión de coordenadas\n',
                           'lat_inv, lon_inv = -58.4452, -34.5711  # Invertidas (típico en catalogo_avisos)\n',
                           'lat_corr, lon_corr, flag_inv = correct_coordinates(lat_inv, lon_inv)\n',
                           'print(f"Geo Invertida: ({lat_inv}, {lon_inv}) -> Corregida: ({lat_corr}, {lon_corr}) '
                           '| Flag Inválida: {flag_inv}")\n',
                           '\n',
                           '# 2. Demostración Fechas: Diversidad de formatos y centinela\n',
                           'ejemplos_fechas = ["2025-11-29", "19-jun-2025", "15/01/2026", "9999-12-31", None]\n',
                           'for f in ejemplos_fechas:\n',
                           '    print(f"Fecha cruda: {f!r:15} -> Normalizada: {parse_universal_date(f)}")\n',
                           '\n',
                           '# 3. Demostración Precios y Monedas\n',
                           'ejemplos_precios = ["$ 249.600.000", "USD 85000", "200.588,93", "Consultar", '
                           '"-15000", "0"]\n',
                           'for p in ejemplos_precios:\n',
                           '    val, mon, faltante, negativo = parse_price_and_currency(p)\n',
                           '    print(f"Precio crudo: {p!r:18} -> Valor: {val!r:10} | Moneda: {mon!r:5} | '
                           'Faltante: {faltante} | Negativo: {negativo}")\n',
                           '\n',
                           '# 4. Demostración Agencias Red NEA\n',
                           'contactos_nea = ["Inmobiliaria Taco Pozo", "Remax NEA", "3624-998877"]\n',
                           'for c in contactos_nea:\n',
                           '    id_inm, nom_inm = resolve_nea_agency(c)\n',
                           '    print(f"Contacto NEA: {c!r:25} -> ID Asignado: {id_inm} | Nombre: {nom_inm}")']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 4. Verificación de las Tablas Conformadas en `data/2-silver/`\n',
                           '\n',
                           'Comprobamos la generación de los 5 archivos Parquet que conforman la capa Silver, '
                           'verificando sus tamaños en disco y la cantidad de registros normalizados.']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['silver_dir = get_silver_dir()\n',
                           'archivos_silver = list(silver_dir.glob("*.parquet"))\n',
                           '\n',
                           'info_tablas = []\n',
                           'for f in sorted(archivos_silver):\n',
                           '    num_rows = con.execute(f"SELECT COUNT(*) FROM '
                           'read_parquet(\'{f.as_posix()}\')").fetchone()[0]\n',
                           '    tam_mb = f.stat().st_size / (1024 * 1024)\n',
                           '    info_tablas.append({\n',
                           '        "Tabla": f.name,\n',
                           '        "Tamaño (MB)": round(tam_mb, 2),\n',
                           '        "Registros": f"{num_rows:,}"\n',
                           '    })\n',
                           '\n',
                           'df_resumen_silver = pd.DataFrame(info_tablas)\n',
                           'display(df_resumen_silver)']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 5. Inspección Detallada de `silver_avisos.parquet`\n',
                           '\n',
                           'Esta es la tabla núcleo de la capa Silver. Agrupa de manera conforme los avisos '
                           'provenientes del Catálogo (~992k), los Feeds de Inmobiliarias (~210k) y la Red NEA '
                           '(~2.5k), con clave subrogada determinística SHA-256 (`surrogate_aviso_id`).']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['avisos_pq = (silver_dir / "silver_avisos.parquet").as_posix()\n',
                           '\n',
                           'print("=== Esquema de silver_avisos ===")\n',
                           'display(con.execute(f"DESCRIBE SELECT * FROM read_parquet(\'{avisos_pq}\')").df())\n',
                           '\n',
                           'print("\\n=== Distribución de Avisos por Fuente de Origen ===")\n',
                           'df_dist_fuente = con.execute(f"""\n',
                           '    SELECT \n',
                           '        fuente_origen,\n',
                           '        COUNT(*) as total_avisos,\n',
                           '        ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as porcentaje\n',
                           "    FROM read_parquet('{avisos_pq}')\n",
                           '    GROUP BY fuente_origen\n',
                           '    ORDER BY total_avisos DESC\n',
                           '""").df()\n',
                           'display(df_dist_fuente)\n',
                           '\n',
                           'print("\\n=== Muestra de Registros Conformados (1 por fuente) ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        surrogate_aviso_id,\n',
                           '        fuente_origen,\n',
                           '        id_origen,\n',
                           '        tipo_propiedad,\n',
                           '        tipo_operacion,\n',
                           '        precio,\n',
                           '        moneda,\n',
                           '        precio_usd_normalizado,\n',
                           '        superficie_total_m2,\n',
                           '        ambientes,\n',
                           '        provincia_norm,\n',
                           '        localidad_norm,\n',
                           '        fecha_alta,\n',
                           '        es_activo\n',
                           "    FROM read_parquet('{avisos_pq}')\n",
                           '    QUALIFY ROW_NUMBER() OVER(PARTITION BY fuente_origen ORDER BY id_origen) = 1\n',
                           '""").df())']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 6. Verificación de la Conversión Cambiaria (ASOF Join)\n',
                           '\n',
                           'Para comparar valores inmobiliarios en un mercado bimonetario, los precios en ARS se '
                           'convierten a USD utilizando la cotización oficial del día de publicación '
                           '(`fecha_alta`). DuckDB realiza un `ASOF LEFT JOIN` que asegura el rellenado hacia '
                           'adelante (forward fill) de fines de semana y feriados bancarios.']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['print("=== Muestra de Avisos en ARS Convertidos a USD ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        id_origen,\n',
                           '        fuente_origen,\n',
                           '        fecha_alta,\n',
                           '        precio as precio_ars,\n',
                           '        moneda,\n',
                           '        precio_usd_normalizado\n',
                           "    FROM read_parquet('{avisos_pq}')\n",
                           "    WHERE moneda = 'ARS' AND precio IS NOT NULL AND precio > 0\n",
                           '    LIMIT 10\n',
                           '""").df())\n',
                           '\n',
                           'print("\\n=== Estadísticas de Precios USD Normalizados por Tipo de Propiedad (Venta) '
                           '===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        tipo_propiedad,\n',
                           '        COUNT(*) as total_avisos,\n',
                           '        ROUND(AVG(precio_usd_normalizado), 2) as precio_usd_promedio,\n',
                           '        ROUND(MEDIAN(precio_usd_normalizado), 2) as precio_usd_mediana,\n',
                           '        ROUND(MIN(precio_usd_normalizado), 2) as precio_usd_minimo,\n',
                           '        ROUND(MAX(precio_usd_normalizado), 2) as precio_usd_maximo\n',
                           "    FROM read_parquet('{avisos_pq}')\n",
                           "    WHERE tipo_operacion = 'venta' AND precio_usd_normalizado IS NOT NULL\n",
                           '    GROUP BY tipo_propiedad\n',
                           '    ORDER BY total_avisos DESC\n',
                           '""").df())']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 7. Análisis de Flags de Calidad e Inconsistencias\n',
                           '\n',
                           'En lugar de eliminar o filtrar registros ambiguos (lo cual impediría resolver la '
                           'Situación 9 en la Capa Gold), la Capa Silver genera columnas booleanas explícitas '
                           '(`flags`) que enriquecen y tipifican la anomalía de negocio:\n',
                           '\n',
                           "- `precio_faltante_flag`: Avisos con precio nulo, 0 o 'Consultar'. Muchos de estos "
                           'avisos contienen el precio en el texto de la descripción (insumo para '
                           '`flags_contradiccion` en Gold).\n',
                           '- `coordenadas_invalidas_flag`: Coordenadas que cayeron fuera del país o no pudieron '
                           'ser corregidas.\n',
                           '- `superficie_inconsistente_flag`: Avisos donde la superficie cubierta declarada '
                           'supera a la superficie total (`superficie_cubierta_m2 > superficie_total_m2`).\n',
                           '- `outlier_superficie_flag`: Valores de superficie inferiores a 5 m² o superiores a '
                           '50.000 m².\n',
                           '- `outlier_ambientes_flag`: Avisos con más de 20 ambientes declarados.\n',
                           '- `fecha_dudosa_flag`: Fechas futuras posteriores a julio 2026 o fecha de baja '
                           'anterior al alta.']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['print("=== Resumen de Flags de Calidad en silver_avisos ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        COUNT(*) as total_avisos,\n',
                           '        SUM(CASE WHEN precio_faltante_flag THEN 1 ELSE 0 END) as '
                           'con_precio_faltante,\n',
                           '        ROUND(SUM(CASE WHEN precio_faltante_flag THEN 1 ELSE 0 END) * 100.0 / '
                           'COUNT(*), 2) as pct_precio_faltante,\n',
                           '        SUM(CASE WHEN coordenadas_invalidas_flag THEN 1 ELSE 0 END) as '
                           'con_coords_invalidas,\n',
                           '        ROUND(SUM(CASE WHEN coordenadas_invalidas_flag THEN 1 ELSE 0 END) * 100.0 / '
                           'COUNT(*), 2) as pct_coords_invalidas,\n',
                           '        SUM(CASE WHEN superficie_inconsistente_flag THEN 1 ELSE 0 END) as '
                           'con_sup_inconsistente,\n',
                           '        ROUND(SUM(CASE WHEN superficie_inconsistente_flag THEN 1 ELSE 0 END) * 100.0 '
                           '/ COUNT(*), 2) as pct_sup_inconsistente,\n',
                           '        SUM(CASE WHEN outlier_superficie_flag THEN 1 ELSE 0 END) as '
                           'con_outlier_sup,\n',
                           '        ROUND(SUM(CASE WHEN outlier_superficie_flag THEN 1 ELSE 0 END) * 100.0 / '
                           'COUNT(*), 2) as pct_outlier_sup,\n',
                           '        SUM(CASE WHEN outlier_ambientes_flag THEN 1 ELSE 0 END) as '
                           'con_outlier_amb,\n',
                           '        ROUND(SUM(CASE WHEN outlier_ambientes_flag THEN 1 ELSE 0 END) * 100.0 / '
                           'COUNT(*), 2) as pct_outlier_amb,\n',
                           '        SUM(CASE WHEN fecha_dudosa_flag THEN 1 ELSE 0 END) as con_fecha_dudosa,\n',
                           '        ROUND(SUM(CASE WHEN fecha_dudosa_flag THEN 1 ELSE 0 END) * 100.0 / COUNT(*), '
                           '2) as pct_fecha_dudosa\n',
                           "    FROM read_parquet('{avisos_pq}')\n",
                           '""").df())']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 8. Análisis de Cuarentena (`silver_avisos_quarantine`)\n',
                           '\n',
                           'A cuarentena se derivan **únicamente** los registros con corrupción estructural '
                           'insubsanable: ausencia de identificador o precios estrictamente negativos (< 0).']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['quarantine_pq = (silver_dir / "silver_avisos_quarantine.parquet").as_posix()\n',
                           '\n',
                           'print("=== Motivos de Desvío a Cuarentena ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        quarantine_reason,\n',
                           '        fuente_origen,\n',
                           '        COUNT(*) as total_registros\n',
                           "    FROM read_parquet('{quarantine_pq}')\n",
                           '    GROUP BY quarantine_reason, fuente_origen\n',
                           '""").df())\n',
                           '\n',
                           'print("\\nMuestra de Registros Aislados en Cuarentena:")\n',
                           'display(con.execute(f"SELECT surrogate_aviso_id, fuente_origen, id_origen, '
                           "quarantine_reason, quarantine_timestamp FROM read_parquet('{quarantine_pq}') LIMIT "
                           '5").df())']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 9. Inspección de Tablas Secundarias Conformadas\n',
                           '\n',
                           'Revisamos las tablas complementarias del modelo relacional:\n',
                           '- `silver_inmobiliarias`: Padrón consolidado del CRM Properati sumando las '
                           'inmobiliarias sintéticas derivadas de los contactos de Red NEA.\n',
                           '- `silver_historial_eventos`: 2.19M de eventos de ciclo de vida (alta, cambio de '
                           'precio, baja) con fechas e importes tipificados y clave foránea '
                           '`surrogate_aviso_id`.\n',
                           '- `silver_captaciones`: Registros de captación y tasación del CRM vinculados al '
                           'catálogo.']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['inm_pq = (silver_dir / "silver_inmobiliarias.parquet").as_posix()\n',
                           'hist_pq = (silver_dir / "silver_historial_eventos.parquet").as_posix()\n',
                           'cap_pq = (silver_dir / "silver_captaciones.parquet").as_posix()\n',
                           '\n',
                           'print("=== Padrón de Inmobiliarias (CRM + Red NEA Sintéticas) ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        origen_sistema,\n',
                           '        COUNT(*) as total_inmobiliarias,\n',
                           '        COUNT(cuit) as con_cuit\n',
                           "    FROM read_parquet('{inm_pq}')\n",
                           '    GROUP BY origen_sistema\n',
                           '""").df())\n',
                           '\n',
                           'print("\\n=== Eventos del Historial de Publicación por Tipo ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        tipo_evento,\n',
                           '        COUNT(*) as total_eventos,\n',
                           '        ROUND(AVG(precio_nuevo), 2) as precio_nuevo_promedio\n',
                           "    FROM read_parquet('{hist_pq}')\n",
                           '    GROUP BY tipo_evento\n',
                           '    ORDER BY total_eventos DESC\n',
                           '""").df())\n',
                           '\n',
                           'print("\\n=== Captaciones CRM por Tipo de Contrato ===")\n',
                           'display(con.execute(f"""\n',
                           '    SELECT \n',
                           '        tipo_contrato,\n',
                           '        COUNT(*) as total_captaciones,\n',
                           '        ROUND(AVG(tasacion), 2) as tasacion_promedio\n',
                           "    FROM read_parquet('{cap_pq}')\n",
                           '    GROUP BY tipo_contrato\n',
                           '    ORDER BY total_captaciones DESC\n',
                           '""").df())']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 10. Reporte Automático de Calidad (`silver_quality_report.json`)\n',
                           '\n',
                           'Cargamos y evaluamos el archivo JSON generado automáticamente por el pipeline con '
                           'los indicadores contractuales de calidad, asegurando que se cumplan los umbrales '
                           'definidos para la entrega.']},
               {'cell_type': 'code',
                'execution_count': None,
                'metadata': {},
                'outputs': [],
                'source': ['report_path = silver_dir / "silver_quality_report.json"\n',
                           'with open(report_path, "r", encoding="utf-8") as f:\n',
                           '    calidad = json.load(f)\n',
                           '\n',
                           'print("=== Métricas Clave de Calidad de Datos ===")\n',
                           'print(f"Total avisos conformados: {calidad.get(\'total_avisos_conformados\', '
                           '0):,}")\n',
                           'print(f"Total avisos en cuarentena: {calidad.get(\'total_registros_cuarentena\', '
                           '0):,}")\n',
                           'print(f"Tasa de completitud de IDs: {calidad.get(\'completitud_id\', 0) * '
                           '100:.2f}%")\n',
                           'print(f"Tasa de coordenadas válidas corregidas: '
                           '{calidad.get(\'tasa_coordenadas_validas\', 0) * 100:.2f}%")\n',
                           'print(f"Tasa de conversión cambiaria a USD: {calidad.get(\'tasa_conversion_usd\', 0) '
                           '* 100:.2f}%")\n',
                           'print(f"Superficies consistentes: {calidad.get(\'tasa_superficie_consistente\', 0) * '
                           '100:.2f}%")\n',
                           '\n',
                           '# Integridad técnica y balance; los umbrales de negocio requieren validación.\n',
                           "assert calidad['garantias_calidad']['cumple_controles_tecnicos'], "
                           "calidad['garantias_calidad']\n",
                           "for metric in ['completitud_id', 'tasa_coordenadas_validas', 'tasa_conversion_usd', "
                           "'tasa_superficie_consistente']:\n",
                           '    assert calidad[metric] is None or 0 <= calidad[metric] <= 1\n',
                           "display(pd.DataFrame(calidad['conteos_tablas'].items(), columns=['tabla', "
                           "'filas']))\n",
                           'print("Controles técnicos Silver aprobados; esto no certifica exactitud del '
                           'detector.")\n']},
               {'cell_type': 'markdown',
                'metadata': {},
                'source': ['## 11. Conclusiones y Próximos Pasos (Hacia la Capa Gold)\n',
                           '\n',
                           'La capa Silver ha alcanzado un estado limpio, conformado y trazable:\n',
                           '1. **Unificación Exitosa:** Se consolidaron las 3 fuentes dispares (Catálogo '
                           'nacional, Feeds heterogéneos y Red NEA regional) en una única tabla canónica '
                           '`silver_avisos` de más de 1.2 millones de filas con clave subrogada '
                           'determinística.\n',
                           '2. **Saneamiento Geográfico y Temporal:** Se solucionó la inversión de coordenadas '
                           'geográficas en Argentina y se conformaron las fechas con compatibilidad centinela '
                           '(`9999-12-31`).\n',
                           '3. **Moneda Normalizada:** Se integró la serie diaria oficial con `ASOF JOIN` para '
                           'calcular `precio_usd_normalizado` en todos los avisos en pesos.\n',
                           '4. **Preservación de Anomalías de Negocio:** No se descartaron precios faltantes ni '
                           'textos originales, sentando las bases óptimas para la **Capa Gold**, donde se '
                           'ejecutarán:\n',
                           '   - **Entity Resolution / Deduplicación:** Detección de avisos duplicados entre '
                           'inmobiliarias, republicaciones y fusiones en `dim_propiedad`.\n',
                           '   - **Detección de Contradicciones:** Cruce entre datos estructurados y texto de '
                           'títulos/descripciones mediante expresiones regulares y NLP en '
                           '`flags_contradiccion`.']}],
     'metadata': {'kernelspec': {'display_name': 'Python (.venv tpi-ODD)',
                                 'language': 'python',
                                 'name': 'python3'},
                  'language_info': {'codemirror_mode': {'name': 'ipython', 'version': 3},
                                    'file_extension': '.py',
                                    'mimetype': 'text/x-python',
                                    'name': 'python',
                                    'nbconvert_exporter': 'python',
                                    'pygments_lexer': 'ipython3',
                                    'version': '3.12.6'}},
     'nbformat': 4,
     'nbformat_minor': 2}
    out_path = Path(__file__).resolve().parents[1] / 'notebooks/E1-ingenieria-datos/silver/02_normalizacion_silver.ipynb'
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'Notebook creado en {out_path}')


if __name__ == '__main__':
    build_silver_notebook()
