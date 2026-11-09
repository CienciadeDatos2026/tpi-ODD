"""Perfil reproducible de todas las fuentes locales para la entrega E1.

Ejecutar después de Bronze: python scripts/profile_sources.py.
Los originales se leen para sus hashes; los conteos usan sus copias Bronze.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.utils.database import connect_analytics
from src.utils.hashing import compute_file_sha256

MEANINGS = {
    "id": "Identificador del aviso en el catálogo; no identifica una propiedad física.",
    "ad_type": "Clase de registro publicitario declarada.",
    "start_date": "Inicio de publicación informado por el catálogo.",
    "end_date": "Fin de publicación; 9999-12-31 es un centinela, no una baja real.",
    "created_on": "Fecha de creación informada; no equivale necesariamente al inicio de publicación.",
    "lat": "Componente denominado lat en origen; contrastar sus rangos por posible inversión.",
    "lon": "Componente denominado lon en origen; contrastar sus rangos por posible inversión.",
    "l1": "País declarado.", "l2": "Provincia o subdivisión comercial declarada.",
    "l3": "Partido/departamento o barrio de CABA; nivel territorial heterogéneo.",
    "l4": "Localidad declarada cuando está disponible.", "l5": "Barrio declarado cuando está disponible.",
    "l6": "Nivel geográfico adicional de origen; verificar su completitud.",
    "rooms": "Cantidad de ambientes declarados.", "bedrooms": "Cantidad de dormitorios declarados.",
    "bathrooms": "Cantidad de baños declarados.", "surface_total": "Superficie total declarada en m².",
    "surface_covered": "Superficie cubierta declarada en m².", "currency": "Moneda del precio.",
    "price_period": "Período del precio; necesario para comparar alquileres.",
    "title": "Título original del aviso; evidencia para NLP y contradicciones.",
    "description": "Descripción original; preservar como evidencia textual.",
    "property_type": "Tipo de propiedad declarado.", "operation_type": "Tipo de operación declarado.",
    "price": "Precio en la moneda y periodicidad declaradas.",
    "codigo_feed": "Identificador del aviso en el feed; su relación con catálogo requiere evidencia.",
    "titulo": "Título original del aviso.", "descripcion": "Descripción original del aviso.",
    "tipo": "Tipo de propiedad declarado.", "operacion": "Tipo de operación declarado.",
    "fecha_publicacion": "Fecha de alta declarada por el feed.", "fecha_baja": "Fecha de baja informada; su ausencia depende de la fuente.",
    "fotos": "Cantidad de fotos informada; no contiene las imágenes.",
    "precio.valor": "Importe declarado, sin conversión cambiaria.", "precio.moneda": "Moneda declarada.",
    "caracteristicas.ambientes": "Ambientes declarados.", "caracteristicas.dormitorios": "Dormitorios declarados.",
    "caracteristicas.m2_cubiertos": "Superficie cubierta declarada en m².",
    "caracteristicas.m2_totales": "Superficie total declarada en m².",
    "inmobiliaria.id": "ID declarado de la inmobiliaria del feed.", "inmobiliaria.nombre": "Nombre declarado de la inmobiliaria.",
    "ubicacion.pais": "País declarado.", "ubicacion.provincia": "Provincia o región comercial declarada.",
    "ubicacion.localidad": "Localidad declarada; no asumir un nivel administrativo uniforme.",
    "ubicacion.coordenadas": "Array de coordenadas; contrastar orden, tamaño y valores no finitos.",
    "id_evento": "Identificador del evento de publicación.", "id_aviso": "Referencia al aviso; conservar el sistema de origen.",
    "fecha": "Fecha de registro del evento o reclamo, según la fuente.",
    "tipo_evento": "Acción del historial: alta, baja o cambio registrado.",
    "precio_anterior": "Importe anterior al evento, en la moneda informada.",
    "precio_nuevo": "Importe posterior al evento, en la moneda informada.",
    "motivo_baja": "Motivo registrado; no demuestra por sí solo la intención de republicar.",
    "moneda": "Código o denominación de moneda original.",
    "id_reclamo": "Identificador del reclamo de soporte.", "id_inmobiliaria": "Identificador declarado de inmobiliaria.",
    "canal": "Medio de recepción del reclamo.", "categoria": "Categoría asignada al reclamo.",
    "texto": "Texto original del reclamo; evidencia posterior, no variable disponible al publicar.",
    "prioridad_asignada": "Prioridad de Soporte; no es una etiqueta validada de urgencia o infracción.",
    "fecha_resolucion": "Resolución informada; el vacío no prueba falta de atención.",
    "razon_social": "Nombre o razón social de la inmobiliaria.", "cuit": "Identificación tributaria informada.",
    "provincia": "Provincia registrada para la cuenta.", "zona": "Zona comercial registrada.",
    "plan": "Plan observado en la exportación; no es historial de cambios.",
    "tarifa_mensual_ars": "Tarifa mensual informada en ARS.", "fecha_alta": "Fecha de alta de la cuenta.",
    "id_asesor": "Identificador de asesor.", "nombre": "Nombre registrado de la entidad.",
    "email": "Correo registrado; no aporta identidad de la propiedad física.",
    "fecha_carga": "Fecha de carga de la publicación en CRM.", "cantidad_fotos": "Cantidad de fotos registrada.",
    "apto_credito": "Condición crediticia declarada.", "id_captacion": "Identificador del registro de captación.",
    "fecha_captacion": "Fecha de captación de la propiedad.", "precio_pedido_dueno": "Precio solicitado por el propietario, como texto original.",
    "tasacion": "Tasación registrada; verificar formato y moneda.", "tipo_contrato": "Tipo de contrato de captación.",
    "id_visita": "Identificador de visita.", "id_consulta": "Referencia a consulta, cuya fuente no está descargada.",
    "fecha_visita": "Fecha de visita; evento posterior a la publicación.", "estado": "Estado registrado del evento.",
    "id_reserva": "Identificador de reserva.", "id_usuario": "Referencia a usuario; fuente usuarios no descargada.",
    "fecha_reserva": "Fecha de reserva; evento posterior a la publicación.", "monto_sena_usd": "Seña informada en USD.",
    "motivo_caida": "Motivo declarado de caída de la reserva.", "id_operacion": "Identificador de operación comercial.",
    "fecha_cierre": "Fecha de cierre de la operación.", "precio_publicado_usd": "Precio publicado registrado en USD.",
    "forma_pago": "Forma de pago de la operación.", "banco": "Banco registrado.",
    "comision_pct": "Porcentaje de comisión informado.", "precio_cierre": "Precio de cierre como texto; ocurre después de publicar.",
    "Código": "Identificador local del aviso NEA.", "Fecha publicación": "Fecha declarada, con formatos heterogéneos.",
    "Tipo": "Tipo de propiedad declarado.", "Barrio o zona": "Ubicación textual local.",
    "Dirección": "Dirección declarada; útil para identificar propiedades sin coordenadas.",
    "Dormitorios": "Dormitorios declarados; no equivale a ambientes.", "Superficie": "Superficie textual; verificar unidad y separadores.",
    "Precio": "Importe textual que puede incluir símbolos y moneda.", "Moneda": "Moneda declarada.",
    "Contacto": "Contacto o inmobiliaria declarada; vinculación con CRM no validada.",
    "Observaciones": "Texto libre original; útil para atributos y contradicciones.",
    "tipo_cambio_usd": "Cotización de venta del dólar oficial, en ARS por USD; serie de ArgentinaDatos, no MEP.",
}
PURPOSES = {
    "catalogo_avisos": ("Un aviso del catálogo de origen.", "Principal para duplicados, atributos, texto y vigencia; no contiene identidad física validada."),
    "feed_inmobiliarias": ("Un aviso del feed con su archivo mensual.", "Principal para coincidencias dentro del feed y entre vías de ingreso; verificar si los meses son cohortes o versiones."),
    "red_nea": ("Una fila de propiedad de una hoja regional.", "Principal para cobertura NEA; conservar direcciones, contactos y textos, sin inventar coordenadas ni ambientes."),
    "historial_publicacion": ("Un evento de un aviso.", "Principal para reconstruir ciclos baja/alta y cambios; usar solo los eventos conocidos al momento de decisión."),
    "reclamos": ("Un reclamo de soporte.", "Complementaria para análisis de errores e impacto; no usar como entrada del detector al publicar ni como verdad de infracción."),
    "crm_inmobiliarias": ("Una inmobiliaria registrada en CRM.", "Padrón principal para asociar publicaciones, reclamos y resúmenes mensuales."),
    "crm_publicaciones": ("Una publicación registrada en CRM.", "Puente principal entre ID del catálogo e inmobiliaria; validar cardinalidad y cobertura."),
    "crm_captaciones": ("Una captación de una inmobiliaria.", "Complementaria para contexto y contraste; no demuestra que dos avisos sean la misma unidad física."),
    "crm_asesores": ("Un asesor registrado.", "Contexto relacional; sin uso directo como predictor de duplicados."),
    "crm_visitas": ("Una visita registrada.", "Auditoría o evaluación posterior; excluir del modelo que decide al publicar por fuga temporal."),
    "crm_reservas": ("Una reserva registrada.", "Resultado comercial posterior; excluir de las variables del detector al publicar."),
    "crm_operaciones": ("Una operación registrada.", "Resultado comercial posterior; excluir como variable de entrada al publicar."),
    "tipo_cambio": ("Una cotización diaria de venta del dólar oficial.", "Fuente externa para comparar precios ARS/USD por fecha con ASOF; conservar caché y procedencia, sin tasas ficticias."),
}
KEYS = {"catalogo_avisos": "id", "feed_inmobiliarias": "codigo_feed", "red_nea": "Código",
        "historial_publicacion": "id_evento", "reclamos": "id_reclamo", "crm_inmobiliarias": "id_inmobiliaria",
        "crm_publicaciones": "id_aviso", "crm_captaciones": "id_captacion", "crm_asesores": "id_asesor",
        "crm_visitas": "id_visita", "crm_reservas": "id_reserva", "crm_operaciones": "id_operacion", "tipo_cambio": "fecha"}
CATEGORIES = {"ad_type", "l1", "l2", "currency", "price_period", "property_type", "operation_type", "tipo_evento", "motivo_baja", "moneda", "categoria", "prioridad_asignada", "canal", "provincia", "plan", "apto_credito", "estado", "tipo_contrato", "forma_pago", "banco", "Tipo", "Moneda", "tipo", "operacion", "precio.moneda", "ubicacion.pais", "ubicacion.provincia"}
DATE_FIELDS = {"start_date", "end_date", "created_on", "fecha", "fecha_alta", "fecha_baja", "fecha_carga", "fecha_captacion", "fecha_visita", "fecha_reserva", "fecha_cierre", "fecha_resolucion", "fecha_publicacion", "Fecha publicación"}
NUMBERS = {"lat", "lon", "rooms", "bedrooms", "bathrooms", "surface_total", "surface_covered", "price", "precio.valor", "caracteristicas.ambientes", "caracteristicas.dormitorios", "caracteristicas.m2_totales", "caracteristicas.m2_cubiertos", "cantidad_fotos", "tarifa_mensual_ars", "monto_sena_usd", "precio_publicado_usd", "comision_pct", "tipo_cambio_usd", "precio_anterior", "precio_nuevo"}


def qi(name):
    return '"' + name.replace('"', '""') + '"'


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def profile(con, name, path, where="TRUE"):
    source = f"read_parquet({literal(path.as_posix())})"
    fields = [(r[0], r[1]) for r in con.execute(f"DESCRIBE SELECT * FROM {source}").fetchall() if not r[0].startswith("_") and r[0] != "filename"]
    if name == "feed_inmobiliarias":
        expressions = [qi(c) for c, t in fields if not t.startswith("STRUCT")]
        for parent, children in {"precio": ["valor", "moneda"], "caracteristicas": ["ambientes", "dormitorios", "m2_totales", "m2_cubiertos"], "inmobiliaria": ["id", "nombre"], "ubicacion": ["pais", "provincia", "localidad", "coordenadas"]}.items():
            expressions.extend(f"{qi(parent)}.{qi(child)} AS {qi(parent+'.'+child)}" for child in children)
        query = f"SELECT {', '.join(expressions)} FROM {source} WHERE {where}"
    else:
        query = f"SELECT {', '.join(qi(c) for c,t in fields)} FROM {source} WHERE {where}"
    con.execute(f"CREATE OR REPLACE TEMP VIEW profiled AS {query}")
    fields = [(r[0], r[1]) for r in con.execute("DESCRIBE profiled").fetchall()]
    count = con.execute("SELECT COUNT(*) FROM profiled").fetchone()[0]
    result = {"name": name, "bronze_path": path.relative_to(ROOT).as_posix(), "rows": count, "grain": PURPOSES[name][0], "use": PURPOSES[name][1], "columns": [], "categories": {}, "dates": {}, "numeric": {}}
    for column, dtype in fields:
        c = qi(column)
        nulls, empty, markers = con.execute(f"SELECT count(*) FILTER (WHERE {c} IS NULL), count(*) FILTER (WHERE trim({c}::VARCHAR)=''), count(*) FILTER (WHERE lower(trim({c}::VARCHAR)) IN ('nan','null','none','n/a','nat')) FROM profiled").fetchone()
        result["columns"].append({"name": column, "type": dtype, "nulls": nulls, "empty": empty, "markers": markers, "meaning": MEANINGS.get(column, "Campo de origen; significado de negocio pendiente de validar.")})
        if column in CATEGORIES:
            result["categories"][column] = [{"value": r[0], "rows": r[1]} for r in con.execute(f"SELECT {c}::VARCHAR, count(*) AS n FROM profiled GROUP BY 1 ORDER BY n DESC, 1 LIMIT 15").fetchall()]
        if column in DATE_FIELDS:
            row = con.execute(f"SELECT min(d) FILTER (WHERE d < DATE '9999-01-01'), max(d) FILTER (WHERE d < DATE '9999-01-01'), count(*) FILTER (WHERE raw IS NOT NULL AND trim(raw)<>'' AND d IS NULL), count(*) FILTER (WHERE starts_with(raw,'9999')) FROM (SELECT {c}::VARCHAR raw, source_date({c}::VARCHAR) d FROM profiled)").fetchone()
            result["dates"][column] = dict(zip(["min", "max", "invalid_nonempty", "sentinel_9999"], row))
        if column in NUMBERS:
            row = con.execute(f"SELECT min(n) FILTER (WHERE isfinite(n)), max(n) FILTER (WHERE isfinite(n)), count(*) FILTER (WHERE raw IS NOT NULL AND trim(raw)<>'' AND n IS NULL), count(*) FILTER (WHERE n<0), count(*) FILTER (WHERE n=0), count(*) FILTER (WHERE n IS NOT NULL AND NOT isfinite(n)) FROM (SELECT {c}::VARCHAR raw, try_cast({c} AS DOUBLE) n FROM profiled)").fetchone()
            result["numeric"][column] = dict(zip(["min", "max", "not_directly_numeric", "negative", "zero", "nonfinite"], row))
    key = KEYS[name]
    result["key"] = {"column": key, **dict(zip(["nonempty", "distinct_nonempty"], con.execute(f"SELECT count(*) FILTER (WHERE {qi(key)} IS NOT NULL AND trim({qi(key)}::VARCHAR)<>''), count(DISTINCT {qi(key)}) FILTER (WHERE {qi(key)} IS NOT NULL AND trim({qi(key)}::VARCHAR)<>'') FROM profiled").fetchone()))}
    has_hash = any(r[0] == '_record_hash' for r in con.execute(f'DESCRIBE SELECT * FROM {source}').fetchall())
    hash_counts = (con.execute(f"SELECT count(DISTINCT _record_hash) FROM {source} WHERE {where}").fetchone()[0]
                   if has_hash else con.execute('SELECT count(DISTINCT to_json(t)) FROM profiled t').fetchone()[0])
    result["exact_duplicate_rows"] = count - hash_counts
    if name == "feed_inmobiliarias":
        result["files"] = [{"file": Path(r[0]).name, "rows": r[1], "distinct_ids": r[2]} for r in con.execute(f"SELECT _source_file,count(*),count(DISTINCT codigo_feed) FROM {source} GROUP BY 1 ORDER BY 1").fetchall()]
    return result


def relationships(con, bronze):
    def scan(name):
        return f"read_parquet({literal((bronze/('bronze_'+name+'.parquet')).as_posix())})"
    specs = [
        ("Catálogo → CRM publicaciones", "catalogo_avisos", "id", "crm_publicaciones", "id_aviso"),
        ("Feed → CRM inmobiliarias", "feed_inmobiliarias", "inmobiliaria.id", "crm_inmobiliarias", "id_inmobiliaria"),
        ("Reclamos → CRM inmobiliarias", "reclamos", "id_inmobiliaria", "crm_inmobiliarias", "id_inmobiliaria"),
        ("Captaciones → catálogo", "crm_captaciones", "id_aviso", "catalogo_avisos", "id"),
        ("Historial → catálogo", "historial_publicacion", "id_aviso", "catalogo_avisos", "id"),
        ("Historial → feed", "historial_publicacion", "id_aviso", "feed_inmobiliarias", "codigo_feed"),
    ]
    rows = []
    for label, left, lk, right, rk in specs:
        left_key = ".".join(qi(x) for x in lk.split("."))
        right_key = ".".join(qi(x) for x in rk.split("."))
        n, informed, matched = con.execute(f"WITH a AS (SELECT trim(({left_key})::VARCHAR) k FROM {scan(left)}), b AS (SELECT DISTINCT trim(({right_key})::VARCHAR) k FROM {scan(right)}) SELECT count(*),count(*) FILTER (WHERE a.k IS NOT NULL AND a.k<>''),count(*) FILTER (WHERE b.k IS NOT NULL) FROM a LEFT JOIN b ON a.k=b.k").fetchone()
        rows.append({"relationship": label, "left_rows": n, "key_nonempty": informed, "matched_rows": matched, "unmatched_rows": n-matched, "coverage_pct": round(100*matched/n, 2) if n else None})
    return rows


def markdown(report):
    lines = ["# E1 · Reconocimiento y diccionario de fuentes reales", "", f"Inspección UTC: `{report['generated_at']}`. Batch Bronze: `{report['bronze_batch_id']}`.", "", "## Alcance y método", "", "Perfil completo de los archivos descargados en `data/0-raw/` y de las siete tablas del CRM, usando sus copias Bronze. Los conteos recorren las tablas completas; no son estimaciones de muestras. Los hashes permiten comprobar que los originales no cambian. Los nulos, vacíos y marcadores textuales se informan por separado según su representación en Bronze: el lector CSV interpreta los campos vacíos como NULL. Los tipos del diccionario son los de lectura Bronze, no un contrato de negocio ya validado.", "", "Las descripciones de campos son interpretaciones del esquema y del caso 9. Los documentos de referencia `diccionario_bronce.md` y `modelo_gold.md` ayudan a presentar grano, claves y usos, pero su modelo de reclamos/consultas no sustituye el modelo Gold de ODD. No se publican textos, contactos ni identificadores de registros como ejemplos.", "", "Reproducción: `.venv\\Scripts\\python.exe main.py --layer bronze` y luego `.venv\\Scripts\\python.exe scripts/profile_sources.py`. Métricas detalladas locales: `artifacts/E1/perfil_fuentes.json`.", "", "## Fuentes y utilidad para la situación 9", "", "| Fuente | Filas | Columnas | Grano | Utilidad |", "|---|---:|---:|---|---|"]
    for p in report["profiles"]:
        label = p["name"] + (" / " + p["sheet"] if "sheet" in p else "")
        lines.append(f"| {label} | {p['rows']:,} | {len(p['columns'])} | {p['grain']} | {p['use']} |")
    lines += ["", "## Archivos originales y huellas", "", "El ZIP archivado es respaldo y no se ingiere otra vez. Su contenido coincide con los JSON extraídos cuando `zip_crc_ok` es verdadero.", "", "| Archivo relativo a raw | Bytes | SHA-256 |", "|---|---:|---|"]
    for f in report["files"]:
        lines.append(f"| `{f['path']}` | {f['bytes']:,} | `{f['sha256']}` |")
    lines += ["", "## Relaciones comprobadas por identificador", "", "Cobertura sobre filas de la tabla izquierda; la tabla derecha se reduce a claves distintas para evitar multiplicación. Coincidir por ID valida una referencia de registro, no que dos avisos representen la misma propiedad física.", "", "| Relación | Filas izquierda | Clave informada | Coinciden | Sin coincidencia | Cobertura |", "|---|---:|---:|---:|---:|---:|"]
    for r in report["relationships"]:
        lines.append(f"| {r['relationship']} | {r['left_rows']:,} | {r['key_nonempty']:,} | {r['matched_rows']:,} | {r['unmatched_rows']:,} | {r['coverage_pct']}% |")
    for p in report["profiles"]:
        label = p["name"] + (" / " + p["sheet"] if "sheet" in p else "")
        lines += ["", f"## {label}", "", f"**Contenido y grano:** {p['grain']} **Uso:** {p['use']}", "", f"Filas: **{p['rows']:,}**. Copias exactas adicionales: **{p['exact_duplicate_rows']:,}**. Clave candidata `{p['key']['column']}`: **{p['key']['nonempty']:,}** informadas y **{p['key']['distinct_nonempty']:,}** distintas.", "", "| Campo | Tipo Bronze | Nulos | Vacíos | Marcadores | Significado inicial |", "|---|---|---:|---:|---:|---|"]
        for c in p["columns"]:
            lines.append(f"| `{c['name']}` | {c['type'].replace('|','/')} | {c['nulls']:,} | {c['empty']:,} | {c['markers']:,} | {c['meaning']} |")
        if p["dates"]:
            lines += ["", "### Cobertura temporal", "", "Los centinelas 9999 se excluyen de máximos reales. Las fechas se interpretan con ISO, DD/MM/YYYY y abreviaturas españolas, sin imputar fechas ilegibles.", "", "| Campo | Mínimo interpretable | Máximo interpretable | Informadas no interpretables | Centinela 9999 |", "|---|---|---|---:|---:|"]
            for name, d in p["dates"].items():
                lines.append(f"| `{name}` | {d['min']} | {d['max']} | {d['invalid_nonempty']:,} | {d['sentinel_9999']:,} |")
        if p["numeric"]:
            lines += ["", "### Diagnóstico numérico", "", "Se usa conversión directa para detectar formatos que necesitan limpieza; un texto latino no convertible no implica necesariamente un importe erróneo. No se mezclan precios de monedas u operaciones distintas para estimar valores de mercado.", "", "| Campo | Mínimo finito | Máximo finito | No convertibles directamente | Negativos | Ceros | No finitos |", "|---|---:|---:|---:|---:|---:|---:|"]
            for name, n in p["numeric"].items():
                lines.append(f"| `{name}` | {n['min']} | {n['max']} | {n['not_directly_numeric']:,} | {n['negative']:,} | {n['zero']:,} | {n['nonfinite']:,} |")
        if p["categories"]:
            lines += ["", "### Categorías observadas", "", "Se muestran hasta quince categorías por campo; el detalle es descriptivo, no una taxonomía oficial.", ""]
            for name, cats in p["categories"].items():
                values = "; ".join(f"{str(c['value']) if c['value'] is not None else '(nulo)'}: {c['rows']:,}" for c in cats)
                lines.append(f"- **{name}:** {values}")
        if "files" in p:
            lines += ["", "### Archivos mensuales del feed", "", "| Archivo | Filas | Códigos distintos |", "|---|---:|---:|"]
            for f in p["files"]:
                lines.append(f"| `{f['file']}` | {f['rows']:,} | {f['distinct_ids']:,} |")
    lines += ["", "## Decisiones y trabajo posterior", "", "- **E1:** conservar originales, verificar formatos por fuente, documentar claves y separar corrupción técnica de anomalías de negocio. El Excel tiene título y fila vacía antes de los encabezados (fila 3).", "- **E2:** catálogo, feed y NEA son las fuentes de pares; los IDs de aviso identifican registros y no propiedades. Crear una muestra etiquetada y evaluar precisión/recall antes de habilitar unificación automática. Separar grupos de una propiedad entre entrenamiento y prueba.", "- **Republicaciones:** reconstruir eventos con el historial y conservar motivos reales. La ventana de 30 días y los umbrales de precio son hipótesis a calibrar, no política oficial ni prueba de intención.", "- **E3:** preservar título, descripción, observaciones NEA y texto de reclamos. No eliminar las contradicciones que se busca estudiar. Reclamos sirven para análisis posterior y no como predictor disponible al alta.", "- **E4:** Gold puede soportar consultas SQL. La política de publicación debe incorporarse cuando exista el documento oficial; no inventar sanciones ni plazos de descargo.", "- **E5:** una cola de revisión necesita evidencia, procedencia y validación humana. La ejecución exitosa de código no certifica exactitud del detector.", "", "## Fuentes anunciadas todavía no descargadas", "", "`consultas/`, `usuarios.csv`, `navegacion/`, `campanias.csv`, `emprendimientos/` y `plan_obras_nea.csv` no forman parte de esta inspección local. Su inclusión o descarte se mantiene en el inventario general; no se presentan conteos copiados de otros equipos como resultados propios.", ""]
    return "\n".join(lines)


def main():
    bronze = ROOT / "data/1-bronze"
    raw = ROOT / "data/0-raw"
    manifest = json.loads((bronze / "ingestion_manifest.json").read_text(encoding="utf-8"))
    con = connect_analytics()
    con.execute("CREATE MACRO source_date(v) AS COALESCE(try_cast(v AS DATE), try_cast(try_strptime(v, ['%d/%m/%Y', '%d-%m-%Y']) AS DATE), try_cast(try_strptime(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(lower(v),'-ene-','-01-'),'-feb-','-02-'),'-mar-','-03-'),'-abr-','-04-'),'-may-','-05-'),'-jun-','-06-'),'-jul-','-07-'),'-ago-','-08-'),'-sep-','-09-'),'-oct-','-10-'),'-nov-','-11-'),'-dic-','-12-'), '%d-%m-%Y') AS DATE))")
    profiles = []
    for path in sorted(bronze.glob("bronze_*.parquet")):
        name = path.stem.removeprefix("bronze_")
        if name not in PURPOSES:
            continue
        print("Perfilando", name, flush=True)
        if name == "red_nea":
            sheets = con.execute(f"SELECT DISTINCT _sheet_name FROM read_parquet({literal(path.as_posix())}) ORDER BY 1").fetchall()
            for (sheet,) in sheets:
                p = profile(con, name, path, f"_sheet_name={literal(sheet)}")
                p["sheet"] = sheet
                profiles.append(p)
        else:
            profiles.append(profile(con, name, path))
    files = []
    for path in sorted(raw.rglob("*")):
        if not path.is_file() or path.name == ".gitkeep":
            continue
        print("Hash", path.name, flush=True)
        f = {"path": path.relative_to(raw).as_posix(), "bytes": path.stat().st_size, "sha256": compute_file_sha256(path)}
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                import zlib
                f["zip_crc_ok"] = all((raw / entry.filename).is_file() and zlib.crc32((raw / entry.filename).read_bytes()) & 0xffffffff == entry.CRC for entry in archive.infolist() if not entry.is_dir())
        files.append(f)
    report = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "bronze_batch_id": manifest["batch_id"], "files": files, "profiles": profiles, "relationships": relationships(con, bronze)}
    con.close()
    artifact = ROOT / "artifacts/E1/perfil_fuentes.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    document = ROOT / "docs/E1-ingenieria-datos/analisis-fuentes.md"
    document.parent.mkdir(parents=True, exist_ok=True)
    document.write_text(markdown(report), encoding="utf-8")
    print("Documentado:", document.relative_to(ROOT), flush=True)
    print(json.dumps([{k: p[k] for k in ("name", "rows", "exact_duplicate_rows")} for p in profiles], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
