"""Orquestador principal de ingesta para la capa Bronze.

Coordina la ejecución de los lectores especializados, inyecta un batch_id único global
y emite el manifiesto de auditoría consolidado en data/1-bronze/.
"""

from pathlib import Path
from typing import Dict, Any, List
import uuid

from src.utils.paths import get_raw_dir, get_bronze_dir
from src.io.catalog_reader import ingest_catalog
from src.io.feed_reader import ingest_feed
from src.io.nea_reader import ingest_red_nea
from src.io.crm_reader import ingest_crm
from src.io.events_reader import ingest_events
from src.io.aux_reader import ingest_optional_csv
from src.bronze.manifest import generate_manifest


def run_bronze_ingestion() -> Dict[str, Any]:
    """Ejecuta la ingesta completa de las fuentes disponibles en data/0-raw/ hacia data/1-bronze/."""
    raw_dir = get_raw_dir()
    bronze_dir = get_bronze_dir()

    # Generar batch_id único para la corrida completa
    batch_id = str(uuid.uuid4())
    sources_summary: List[Dict[str, Any]] = []

    print(f"=== Iniciando Ingesta Capa Bronze [Batch ID: {batch_id}] ===")

    # 1. Catálogo de avisos (~900 MB)
    catalog_path = raw_dir / "catalogo_avisos.csv"
    if catalog_path.exists():
        print(f"-> Ingestando {catalog_path.name} con DuckDB (all_varchar=true)...")
        catalog_summary = ingest_catalog(
            raw_path=catalog_path,
            output_path=bronze_dir / "bronze_catalogo_avisos.parquet",
            batch_id=batch_id
        )
        sources_summary.append(catalog_summary)
    else:
        print(f"-- Archivo omitido (no existe aún en 0-raw): {catalog_path.name}")
        sources_summary.append({
            "source_name": "catalogo_avisos",
            "status": "NOT_FOUND",
            "expected_path": str(catalog_path)
        })

    # 2. Feed de inmobiliarias (JSONs mensuales)
    feed_dir = raw_dir / "feed_inmobiliarias"
    if feed_dir.exists() and any(feed_dir.glob("*.json")):
        print(f"-> Ingestando JSONs de {feed_dir.name}...")
        feed_summary = ingest_feed(
            feed_dir=feed_dir,
            output_path=bronze_dir / "bronze_feed_inmobiliarias.parquet",
            batch_id=batch_id
        )
        sources_summary.append(feed_summary)
    else:
        print(f"-- Directorio omitido o sin archivos .json: {feed_dir.name}")
        sources_summary.append({
            "source_name": "feed_inmobiliarias",
            "status": "NOT_FOUND",
            "expected_path": str(feed_dir)
        })

    # 3. Red NEA (Excel Resistencia y Corrientes)
    nea_dir = raw_dir / "red_nea"
    if nea_dir.exists() and any(list(nea_dir.glob("*.xlsx")) + list(nea_dir.glob("*.xls"))):
        print(f"-> Ingestando planillas de {nea_dir.name}...")
        nea_summary = ingest_red_nea(
            nea_dir=nea_dir,
            output_path=bronze_dir / "bronze_red_nea.parquet",
            batch_id=batch_id
        )
        sources_summary.append(nea_summary)
    else:
        print(f"-- Directorio omitido o sin planillas .xlsx: {nea_dir.name}")
        sources_summary.append({
            "source_name": "red_nea",
            "status": "NOT_FOUND",
            "expected_path": str(nea_dir)
        })

    # 4. Historial de publicación
    events_path = raw_dir / "historial_publicacion.csv"
    if events_path.exists():
        print(f"-> Ingestando {events_path.name}...")
        events_summary = ingest_events(
            raw_path=events_path,
            output_path=bronze_dir / "bronze_historial_publicacion.parquet",
            batch_id=batch_id
        )
        sources_summary.append(events_summary)
    else:
        print(f"-- Archivo omitido (no existe aún en 0-raw): {events_path.name}")
        sources_summary.append({
            "source_name": "historial_publicacion",
            "status": "NOT_FOUND",
            "expected_path": str(events_path)
        })

    # 5. CRM Properati (SQLite: inmobiliarias, publicaciones, captaciones)
    crm_path = raw_dir / "crm_properati.sqlite"
    if crm_path.exists():
        print(f"-> Ingestando base SQLite {crm_path.name} en modo solo lectura...")
        crm_summary = ingest_crm(
            sqlite_path=crm_path,
            output_dir=bronze_dir,
            batch_id=batch_id
        )
        sources_summary.append(crm_summary)
    else:
        print(f"-- Archivo omitido (no existe aún en 0-raw): {crm_path.name}")
        sources_summary.append({
            "source_name": "crm_properati",
            "status": "NOT_FOUND",
            "expected_path": str(crm_path)
        })

    # 6. Reclamos (fuente complementaria evaluada)
    reclamos_path = raw_dir / "reclamos.csv"
    reclamos_summary = ingest_optional_csv(
        raw_path=reclamos_path,
        output_path=bronze_dir / "bronze_reclamos.parquet",
        source_name="reclamos",
        batch_id=batch_id
    )
    sources_summary.append(reclamos_summary)

    # 7. Avisos históricos / sistema anterior (fuente complementaria)
    historicos_path = raw_dir / "avisos_historicos.csv"
    historicos_summary = ingest_optional_csv(
        raw_path=historicos_path,
        output_path=bronze_dir / "bronze_avisos_historicos.parquet",
        source_name="avisos_historicos",
        batch_id=batch_id
    )
    sources_summary.append(historicos_summary)

    # 8. Usuarios
    usuarios_path = raw_dir / "usuarios.csv"
    if usuarios_path.exists():
        print(f"-> Ingestando {usuarios_path.name}...")
        usuarios_summary = ingest_optional_csv(
            raw_path=usuarios_path,
            output_path=bronze_dir / "bronze_usuarios.parquet",
            source_name="usuarios",
            batch_id=batch_id
        )
        sources_summary.append(usuarios_summary)

    # 9. Campañas
    campanias_path = raw_dir / "campanias.csv"
    if campanias_path.exists():
        print(f"-> Ingestando {campanias_path.name}...")
        campanias_summary = ingest_optional_csv(
            raw_path=campanias_path,
            output_path=bronze_dir / "bronze_campanias.parquet",
            source_name="campanias",
            batch_id=batch_id
        )
        sources_summary.append(campanias_summary)

    # 10. Plan de obras NEA
    obras_path = raw_dir / "plan_obras_nea.csv"
    if obras_path.exists():
        print(f"-> Ingestando {obras_path.name}...")
        obras_summary = ingest_optional_csv(
            raw_path=obras_path,
            output_path=bronze_dir / "bronze_plan_obras_nea.parquet",
            source_name="plan_obras_nea",
            batch_id=batch_id
        )
        sources_summary.append(obras_summary)

    # Generar manifiesto si se procesó al menos una fuente
    manifest_path = generate_manifest(
        batch_id=batch_id,
        sources_summary=sources_summary,
        output_dir=bronze_dir
    )
    print(f"-> Manifiesto de auditoría emitido en: {manifest_path}")

    return {
        "batch_id": batch_id,
        "manifest_path": str(manifest_path),
        "sources_summary": sources_summary
    }


if __name__ == "__main__":
    result = run_bronze_ingestion()
    print("=== Ingesta finalizada ===")

